use crate::storage::home;
use anyhow::{Context, Result, ensure};
use nix::unistd::Uid;
use serde::{Deserialize, Serialize};
use std::{
    env, fs,
    os::unix::fs::MetadataExt,
    path::{Path, PathBuf},
    process::Stdio,
    time::Duration,
};
use tokio::{io::AsyncReadExt, process::Command, time::timeout};

pub fn executable(name: &str) -> Option<PathBuf> {
    let path = env::var_os("PATH").unwrap_or_default();
    let dirs = home()
        .ok()
        .map(|p| p.join(".local/bin"))
        .into_iter()
        .chain(env::split_paths(&path));
    dirs.filter(|p| p.is_absolute()).find_map(|dir| {
        let candidate = dir.join(name);
        let path = candidate.canonicalize().ok()?;
        let uid = Uid::effective().as_raw();
        let trusted = |m: &fs::Metadata| (m.uid() == 0 || m.uid() == uid) && m.mode() & 0o022 == 0;
        let trusted_ancestors = |p: &Path| {
            p.ancestors().skip(1).all(|ancestor| {
                fs::metadata(ancestor)
                    .is_ok_and(|m| trusted(&m) || (m.uid() == 0 && m.mode() & 0o1000 != 0))
            })
        };
        let m = fs::metadata(&path).ok()?;
        let entry = fs::symlink_metadata(&candidate).ok()?;
        if !m.is_file()
            || m.mode() & 0o111 == 0
            || !trusted(&m)
            || !(entry.uid() == 0 || entry.uid() == uid)
            || !trusted_ancestors(&candidate)
            || !trusted_ancestors(&path)
        {
            return None;
        }
        Some(path)
    })
}
async fn output(path: &Path, args: &[&str], limit: usize) -> Result<String> {
    let help = args.contains(&"--help");
    let mut child = Command::new(path)
        .args(args)
        .current_dir(home()?)
        .env("NO_COLOR", "1")
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(if help { Stdio::piped() } else { Stdio::null() })
        .kill_on_drop(true)
        .spawn()?;
    let stdout = child.stdout.take().context("missing pipe")?;
    let stderr = child.stderr.take();
    let bytes = timeout(Duration::from_secs(8), async {
        let (mut out, err) = tokio::try_join!(bounded(stdout, limit), async {
            match stderr {
                Some(r) => bounded(r, limit).await,
                None => Ok(vec![]),
            }
        })?;
        ensure!(
            child.wait().await?.success(),
            "runtime command failed; check sign-in inside agy"
        );
        if help {
            out.extend(err);
        }
        anyhow::Ok(out)
    })
    .await
    .context("runtime command timed out")??;
    String::from_utf8(bytes).context("unsupported runtime encoding")
}
async fn bounded(reader: impl tokio::io::AsyncRead + Unpin, limit: usize) -> Result<Vec<u8>> {
    let mut buf = Vec::new();
    reader.take(limit as u64 + 1).read_to_end(&mut buf).await?;
    ensure!(buf.len() <= limit, "runtime report too large");
    Ok(buf)
}
async fn supports_usage() -> bool {
    let Some(path) = executable("agy") else {
        return false;
    };
    output(&path, &["--help"], 32768).await.is_ok_and(|s| {
        s.lines()
            .any(|l| l.split_whitespace().next() == Some("usage"))
    })
}
#[derive(Default, Clone, Debug, Serialize, Deserialize, PartialEq)]
pub struct Runtime {
    pub installed: bool,
    pub version: Option<String>,
    pub models_command: bool,
}
pub async fn probe() -> Runtime {
    let Some(path) = executable("agy") else {
        return Runtime::default();
    };
    let version = output(&path, &["--version"], 1024)
        .await
        .ok()
        .and_then(|s| {
            s.split_whitespace()
                .map(|v| v.trim_start_matches('v'))
                .find(|v| {
                    v.len() < 64
                        && v.split('.').count() >= 3
                        && v.chars().next().is_some_and(|c| c.is_ascii_digit())
                        && v.bytes()
                            .all(|b| b.is_ascii_alphanumeric() || b".-+".contains(&b))
                })
                .map(str::to_owned)
        });
    let models_command = output(&path, &["--help"], 32768).await.is_ok_and(|s| {
        s.lines()
            .any(|l| l.split_whitespace().next() == Some("models"))
    });
    Runtime {
        installed: true,
        version,
        models_command,
    }
}
#[derive(Debug, Serialize)]
pub struct ModelRow {
    pub id: String,
    pub name: String,
    pub provider: Option<&'static str>,
}
pub fn parse_catalog(s: &str) -> Result<Vec<ModelRow>> {
    let mut rows = vec![];
    for line in s.lines().map(str::trim).filter(|l| !l.is_empty()) {
        if matches!(line, "Available models:" | "Fetching available models...") {
            continue;
        }
        let (id, name) = line
            .split_once(char::is_whitespace)
            .context("unsupported catalog format; use agy models")?;
        let name = name.trim();
        ensure!(
            id.len() <= 128
                && id
                    .bytes()
                    .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit() || b"-_.".contains(&b))
                && !id.is_empty(),
            "unsupported model identifier"
        );
        crate::model::label(name, 160).context("unsupported model label")?;
        let provider = match id.split('-').next() {
            Some("gemini") => Some("Google"),
            Some("claude") => Some("Anthropic"),
            Some("gpt") => Some("OpenAI"),
            _ => None,
        };
        rows.push(ModelRow {
            id: id.into(),
            name: name.into(),
            provider,
        });
    }
    ensure!(
        !rows.is_empty() && rows.len() <= 256,
        "no supported model listing"
    );
    Ok(rows)
}
pub async fn catalog() -> Result<Vec<ModelRow>> {
    let path = executable("agy").context("install the official Antigravity CLI")?;
    ensure!(
        probe().await.models_command,
        "runtime does not advertise models; use /model inside agy"
    );
    parse_catalog(&output(&path, &["models"], 32768).await?)
}

pub async fn usage() -> Result<String> {
    let path = executable("agy").context("install the official Antigravity CLI")?;
    ensure!(supports_usage().await, "use /usage inside the official CLI");
    let report = output(&path, &["usage"], 65536).await?;
    ensure!(
        report
            .chars()
            .all(|c| !c.is_control() || matches!(c, '\n' | '\r' | '\t')),
        "unsupported usage report; view it in agy"
    );
    Ok(report)
}
