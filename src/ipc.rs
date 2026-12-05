use crate::{
    integration::Runtime,
    model::{Report, State},
    storage,
};
use anyhow::{Context, Result, ensure};
use nix::unistd::Uid;
use serde::{Deserialize, Serialize, de::DeserializeOwned};
use std::time::Duration;
use tokio::{
    io::{AsyncBufReadExt, AsyncRead, AsyncReadExt, AsyncWriteExt, BufReader},
    net::UnixStream,
    time::timeout,
};

pub const LIMIT: usize = 8 * 1024 * 1024;
pub const REQUEST_LIMIT: usize = 64 * 1024;
#[derive(Debug, Serialize, Deserialize)]
#[serde(tag = "op", rename_all = "snake_case", deny_unknown_fields)]
pub enum Request {
    Snapshot,
    Add { email: String, label: String },
    Remove { email: String },
    Observe { report: Report },
    Set { key: String, value: String },
    ClearHistory,
}
#[derive(Clone, Debug, Serialize, Deserialize)]
pub struct Snapshot {
    pub online: bool,
    pub runtime: Runtime,
    pub state: State,
}
#[derive(Debug, Serialize, Deserialize)]
pub struct Reply {
    pub ok: bool,
    pub message: String,
    #[serde(skip_serializing_if = "Option::is_none")]
    pub snapshot: Option<Snapshot>,
}
impl Reply {
    pub fn ok() -> Self {
        Self {
            ok: true,
            message: "OK".into(),
            snapshot: None,
        }
    }
    pub fn error(msg: &str) -> Self {
        Self {
            ok: false,
            message: msg.into(),
            snapshot: None,
        }
    }
}
pub async fn frame<T: DeserializeOwned>(r: impl AsyncRead + Unpin, max: usize) -> Result<T> {
    let mut bytes = vec![];
    BufReader::new(r.take((max + 1) as u64))
        .read_until(b'\n', &mut bytes)
        .await?;
    ensure!(
        bytes.len() <= max && bytes.last() == Some(&b'\n'),
        "invalid frame"
    );
    serde_json::from_slice(&bytes).map_err(|_| anyhow::anyhow!("invalid message"))
}
pub fn peer(s: &UnixStream) -> Result<()> {
    ensure!(
        s.peer_cred()?.uid() == Uid::effective().as_raw(),
        "peer identity mismatch"
    );
    Ok(())
}
pub async fn call(req: &Request) -> Result<Reply> {
    let path = storage::runtime()?.join("control.sock");
    storage::check_socket(&path).context("daemon socket unavailable")?;
    timeout(Duration::from_secs(3), async {
        let mut s = UnixStream::connect(path).await?;
        peer(&s)?;
        let mut bytes = serde_json::to_vec(req)?;
        bytes.push(b'\n');
        ensure!(bytes.len() <= REQUEST_LIMIT, "request too large");
        s.write_all(&bytes).await?;
        let reply: Reply = frame(&mut s, LIMIT).await?;
        ensure!(reply.ok, "{}", reply.message);
        Ok(reply)
    })
    .await
    .context("daemon timed out")?
}
pub async fn snapshot() -> Result<Snapshot> {
    call(&Request::Snapshot)
        .await?
        .snapshot
        .context("missing snapshot")
}
