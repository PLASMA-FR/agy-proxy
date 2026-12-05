use agy_proxy::{
    integration::{self, Runtime},
    ipc::{self, Reply, Request, Snapshot},
    model::State,
    storage,
};
use anyhow::{Context, Result};
use jiff::Timestamp;
use serde_json::json;
use std::{cell::RefCell, fs, os::unix::fs::PermissionsExt, path::PathBuf, rc::Rc, time::Duration};
use tokio::{
    io::AsyncWriteExt,
    net::{UnixListener, UnixStream},
    signal::unix::{SignalKind, signal},
    sync::Semaphore,
    time::{interval, timeout},
};

fn log(event: &str) {
    eprintln!("{}", json!({"service":"agy-proxyd","event":event}));
}
struct Service {
    state: State,
    runtime: Runtime,
    dir: PathBuf,
}
impl Service {
    fn handle(&mut self, req: Request) -> Result<Reply> {
        if matches!(req, Request::Snapshot) {
            return Ok(Reply {
                snapshot: Some(Snapshot {
                    online: true,
                    runtime: self.runtime.clone(),
                    state: self.state.clone(),
                }),
                ..Reply::ok()
            });
        }
        let mut next = self.state.clone();
        let mut replenished = false;
        match req {
            Request::Add { email, label } => next.add(&email, &label)?,
            Request::Remove { email } => next.remove(&email)?,
            Request::Observe { report } => {
                let update = next.observe(report, Timestamp::now())?;
                replenished = update.replenished;
                if !update.changed {
                    return Ok(Reply::ok());
                }
            }
            Request::Set { key, value } => {
                next.settings.set(&key, &value)?;
                if !next.settings.history {
                    next.events.clear();
                }
            }
            Request::ClearHistory => next.events.clear(),
            Request::Snapshot => unreachable!(),
        }
        storage::save(&self.dir, &next).context("could not save state")?;
        self.state = next;
        if replenished && self.state.settings.notifications {
            tokio::task::spawn_local(notify("Antigravity reported quota available again."));
        }
        Ok(Reply::ok())
    }
    fn deadlines(&mut self) -> Result<bool> {
        let mut next = self.state.clone();
        if !next.due(Timestamp::now()) {
            return Ok(false);
        }
        storage::save(&self.dir, &next)?;
        self.state = next;
        Ok(self.state.settings.notifications)
    }
}

async fn client(mut socket: UnixStream, service: Rc<RefCell<Service>>) -> Result<()> {
    ipc::peer(&socket)?;
    let reply = match ipc::frame(&mut socket, ipc::REQUEST_LIMIT).await {
        Ok(request) => service
            .borrow_mut()
            .handle(request)
            .unwrap_or_else(|e| Reply::error(&e.to_string())),
        Err(_) => Reply::error("invalid request"),
    };
    let mut wire = serde_json::to_vec(&reply)?;
    wire.push(b'\n');
    socket.write_all(&wire).await?;
    Ok(())
}
async fn notify(message: &'static str) {
    let mut cmd = tokio::process::Command::new("/usr/bin/gdbus");
    cmd.args([
        "call",
        "--session",
        "--dest",
        "org.freedesktop.Notifications",
        "--object-path",
        "/org/freedesktop/Notifications",
        "--method",
        "org.freedesktop.Notifications.Notify",
        "AGY-Proxy",
        "0",
        "agy-proxy",
        "Antigravity quota",
        message,
        "[]",
        "{}",
        "8000",
    ]);
    cmd.kill_on_drop(true);
    if !matches!(timeout(Duration::from_secs(4),cmd.output()).await,Ok(Ok(o)) if o.status.success())
    {
        log("notification_unavailable");
    }
}
async fn serve() -> Result<()> {
    let runtime = storage::runtime()?;
    let dir = storage::state_dir()?;
    let _state_lock = storage::lock(&dir)?;
    let _socket_lock = if dir != runtime {
        Some(storage::lock(&runtime)?)
    } else {
        None
    };
    let state = storage::read_state(&dir)?;
    let path = runtime.join("control.sock");
    if fs::symlink_metadata(&path).is_ok() {
        storage::check_socket(&path)?;
        fs::remove_file(&path)?;
    }
    let listener = UnixListener::bind(&path)?;
    fs::set_permissions(&path, fs::Permissions::from_mode(0o600))?;
    let service = Rc::new(RefCell::new(Service {
        state,
        runtime: Runtime::default(),
        dir,
    }));
    let limit = std::sync::Arc::new(Semaphore::new(16));
    let mut term = signal(SignalKind::terminate())?;
    let mut interrupt = signal(SignalKind::interrupt())?;
    let mut reload = signal(SignalKind::hangup())?;
    let mut tick = interval(Duration::from_secs(15));
    let probe_service = service.clone();
    tokio::task::spawn_local(async move {
        loop {
            let found = integration::probe().await;
            {
                let mut s = probe_service.borrow_mut();
                if s.runtime != found {
                    log("runtime_capabilities_changed");
                    s.runtime = found;
                }
            }
            tokio::time::sleep(Duration::from_secs(60)).await;
        }
    });
    log("ready");
    loop {
        tokio::select! {
            _=term.recv()=>break,
            _=interrupt.recv()=>break,
            _=reload.recv()=>{let mut s=service.borrow_mut();match storage::read_state(&s.dir){Ok(state)=>{s.state=state;log("reloaded");},Err(_)=>log("reload_rejected")}},
            _=tick.tick()=>match service.borrow_mut().deadlines(){Ok(true)=>{tokio::task::spawn_local(notify("A reported reset time has arrived. Check current availability in Antigravity."));},Err(_)=>log("state_write_failed"),_=>{}},
            conn=listener.accept()=>{
                let (socket,_)=conn?;
                if let Ok(permit)=limit.clone().try_acquire_owned(){
                    let s=service.clone();
                    tokio::task::spawn_local(async move{let _permit=permit;let _=timeout(Duration::from_secs(3),client(socket,s)).await;});
                }
            }
        }
    }
    drop(listener);
    fs::remove_file(path)?;
    log("stopped");
    Ok(())
}
#[tokio::main(flavor = "current_thread")]
async fn main() -> Result<()> {
    tokio::task::LocalSet::new().run_until(serve()).await
}
