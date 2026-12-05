use crate::model::State;
use anyhow::{Context, Result, ensure};
use nix::unistd::Uid;
use std::{
    env,
    fs::{self, DirBuilder, File, OpenOptions},
    io::{Read, Write},
    os::unix::fs::{DirBuilderExt, FileTypeExt, MetadataExt, OpenOptionsExt},
    path::{Path, PathBuf},
};
use tempfile::NamedTempFile;

pub fn home() -> Result<PathBuf> {
    env::var_os("HOME")
        .map(PathBuf::from)
        .filter(|p| p.is_absolute())
        .context("absolute HOME required")
}
fn private_dir(p: &Path) -> Result<()> {
    let m = fs::symlink_metadata(p)?;
    ensure!(
        m.is_dir() && m.uid() == Uid::effective().as_raw() && m.mode() & 0o077 == 0,
        "directory must be private, user-owned and mode 0700"
    );
    Ok(())
}
fn subdir(base: &Path) -> Result<PathBuf> {
    ensure!(base.is_absolute(), "absolute XDG directory required");
    let p = base.join("agy-proxy");
    DirBuilder::new().mode(0o700).recursive(true).create(&p)?;
    private_dir(&p)?;
    Ok(p)
}
pub fn runtime() -> Result<PathBuf> {
    let base = env::var_os("XDG_RUNTIME_DIR")
        .map(PathBuf::from)
        .unwrap_or_else(|| PathBuf::from(format!("/run/user/{}", Uid::effective())));
    private_dir(&base).context("a private XDG_RUNTIME_DIR is required")?;
    subdir(&base)
}
pub fn state_dir() -> Result<PathBuf> {
    subdir(
        &env::var_os("XDG_STATE_HOME")
            .map(PathBuf::from)
            .unwrap_or(home()?.join(".local/state")),
    )
}
pub fn secure_file(p: &Path) -> Result<File> {
    let f = OpenOptions::new()
        .read(true)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(p)?;
    let m = f.metadata()?;
    ensure!(
        m.is_file() && m.uid() == Uid::effective().as_raw() && m.mode() & 0o077 == 0,
        "unsafe file ownership or permissions"
    );
    Ok(f)
}
pub fn read_state(dir: &Path) -> Result<State> {
    let path = dir.join("state.json");
    let f = match secure_file(&path) {
        Ok(f) => f,
        Err(e)
            if e.downcast_ref::<std::io::Error>()
                .is_some_and(|io| io.kind() == std::io::ErrorKind::NotFound) =>
        {
            return Ok(State::default());
        }
        Err(e) => return Err(e),
    };
    ensure!(
        f.metadata()?.len() <= 8 * 1024 * 1024,
        "state exceeds size limit"
    );
    let s: State = serde_json::from_reader(f.take(8 * 1024 * 1024))
        .map_err(|_| anyhow::anyhow!("invalid state file; restore a backup"))?;
    ensure!(s.schema == 1, "unsupported state schema; upgrade AGY-Proxy");
    ensure!(
        ["system", "light", "dark"].contains(&s.settings.theme.as_str()),
        "invalid saved theme"
    );
    Ok(s)
}
pub fn save(dir: &Path, state: &State) -> Result<()> {
    let mut tmp = NamedTempFile::new_in(dir)?;
    serde_json::to_writer(&mut tmp, state)?;
    tmp.flush()?;
    tmp.as_file().sync_all()?;
    tmp.persist(dir.join("state.json"))?;
    File::open(dir)?.sync_all()?;
    Ok(())
}
pub fn lock(dir: &Path) -> Result<File> {
    let f = OpenOptions::new()
        .read(true)
        .write(true)
        .create(true)
        .truncate(false)
        .mode(0o600)
        .custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .open(dir.join("daemon.lock"))?;
    ensure!(f.metadata()?.is_file(), "invalid lock file");
    f.try_lock()
        .context("daemon is already running or lock unavailable")?;
    Ok(f)
}
pub fn check_socket(p: &Path) -> Result<()> {
    let m = fs::symlink_metadata(p)?;
    ensure!(
        m.file_type().is_socket() && m.uid() == Uid::effective().as_raw() && m.mode() & 0o077 == 0,
        "unsafe socket"
    );
    Ok(())
}
