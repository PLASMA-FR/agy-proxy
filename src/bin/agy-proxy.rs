use agy_proxy::{
    MISSING, integration,
    ipc::{self, Request},
    model::Report,
    storage,
};
use anyhow::{Context, Result, ensure};
use clap::{CommandFactory, Parser, Subcommand};
use clap_complete::Shell;
use jiff::Timestamp;
use serde_json::json;
use std::{
    io::{self, IsTerminal, Read},
    os::unix::process::CommandExt,
    process::Command,
};

#[derive(Parser)]
#[command(version, about = "Local companion for Google Antigravity")]
struct Cli {
    #[command(subcommand)]
    cmd: Cmd,
}
#[derive(Subcommand)]
enum Cmd {
    Status,
    Doctor,
    Version,
    Accounts {
        #[command(subcommand)]
        action: Accounts,
    },
    Models {
        #[command(subcommand)]
        action: Models,
    },
    Quota {
        email: Option<String>,
        #[arg(long)]
        native: bool,
    },
    Logs,
    Dashboard,
    Config {
        #[command(subcommand)]
        action: Option<Config>,
    },
    /// Run the official interactive terminal UI
    Session {
        #[arg(long)]
        resume: bool,
    },
    /// Render and submit Google's optional status-line report from stdin
    Statusline,
    /// Dashboard view. Explicitly permit private cached observations while offline
    Snapshot {
        #[arg(long)]
        cached: bool,
    },
    Completions {
        shell: Shell,
    },
}
#[derive(Subcommand)]
enum Accounts {
    List,
    Add {
        email: String,
        #[arg(long)]
        label: Option<String>,
    },
    Remove {
        email: String,
    },
    Info {
        email: String,
    },
    Signin,
    Reauthenticate,
}
#[derive(Subcommand)]
enum Models {
    List {
        #[arg(long)]
        json: bool,
    },
}
#[derive(Subcommand)]
enum Config {
    Set { key: String, value: String },
    ClearHistory,
}
fn print_json<T: serde::Serialize>(value: &T) -> Result<()> {
    println!("{}", serde_json::to_string_pretty(value)?);
    Ok(())
}
fn session(resume: bool) -> Result<()> {
    ensure!(
        io::stdin().is_terminal(),
        "open an interactive terminal to sign in or resume"
    );
    let path = integration::executable("agy").context("install the official Antigravity CLI")?;
    let mut cmd = Command::new(path);
    if resume {
        cmd.arg("--continue");
    }
    Err(cmd.exec().into())
}
async fn submit(req: Request) -> Result<()> {
    ipc::call(&req).await?;
    println!("OK");
    Ok(())
}
async fn run() -> Result<()> {
    let cli = Cli::parse();
    match cli.cmd {
        Cmd::Version => println!("agy-proxy {}", env!("CARGO_PKG_VERSION")),
        Cmd::Completions { shell } => {
            clap_complete::generate(shell, &mut Cli::command(), "agy-proxy", &mut io::stdout())
        }
        Cmd::Doctor => {
            let rt = integration::probe().await;
            print_json(
                &json!({"cli":rt,"daemon_reachable":ipc::snapshot().await.is_ok(),"private_runtime_directory":storage::runtime().is_ok(),"private_state_directory":storage::state_dir().is_ok(),"session_management":"Official Antigravity CLI","automatic_failover":false}),
            )?;
        }
        Cmd::Status => {
            let s = ipc::snapshot().await?;
            print_json(
                &json!({"daemon":"running","antigravity":s.runtime,"registrations":s.state.accounts.len(),"last_observed_identity":s.state.last_identity}),
            )?;
        }
        Cmd::Snapshot { cached } => {
            let s = match ipc::snapshot().await {
                Ok(s) => s,
                Err(_) if cached => ipc::Snapshot {
                    online: false,
                    runtime: Default::default(),
                    state: storage::read_state(&storage::state_dir()?)?,
                },
                Err(e) => return Err(e),
            };
            print_json(&s)?;
        }
        Cmd::Accounts { action } => match action {
            Accounts::List => {
                for (email, a) in ipc::snapshot().await?.state.accounts {
                    println!("{}\t{}", a.label, email);
                }
            }
            Accounts::Info { email } => {
                let s = ipc::snapshot().await?;
                let a = s
                    .state
                    .accounts
                    .get(&agy_proxy::model::email_key(&email)?)
                    .context("unknown account")?;
                print_json(a)?;
            }
            Accounts::Add { email, label } => {
                submit(Request::Add {
                    label: label.unwrap_or_else(|| {
                        email
                            .split('@')
                            .next()
                            .unwrap_or("Account")
                            .chars()
                            .take(96)
                            .collect()
                    }),
                    email,
                })
                .await?
            }
            Accounts::Remove { email } => submit(Request::Remove { email }).await?,
            Accounts::Signin | Accounts::Reauthenticate => {
                eprintln!(
                    "Use /logout inside agy to sign out, then restart agy for Google sign-in."
                );
                session(false)?;
            }
        },
        Cmd::Models {
            action: Models::List { json },
        } => {
            let rows = integration::catalog().await?;
            if json {
                print_json(&rows)?;
            } else {
                for row in rows {
                    println!("{}  {}", row.id, row.name);
                }
            }
        }
        Cmd::Quota {
            native: true,
            email,
        } => {
            ensure!(
                email.is_none(),
                "native usage is only available for the current runtime sign-in"
            );
            print!("{}", integration::usage().await?);
        }
        Cmd::Quota {
            email,
            native: false,
        } => {
            let s = ipc::snapshot().await?.state;
            let key = email
                .map(|e| agy_proxy::model::email_key(&e))
                .transpose()?
                .or(s.last_identity);
            let observation = key
                .as_ref()
                .and_then(|k| s.accounts.get(k))
                .and_then(|a| a.last.as_ref());
            if let Some(o) = observation {
                print_json(&json!({"observed_at":o.at,"quota":o.report.quota}))?;
            } else {
                println!("{MISSING}");
            }
        }
        Cmd::Logs => {
            for e in ipc::snapshot().await?.state.events {
                println!("{}  {}", e.at, e.kind);
            }
        }
        Cmd::Config { action: None } => print_json(&ipc::snapshot().await?.state.settings)?,
        Cmd::Config {
            action: Some(Config::Set { key, value }),
        } => submit(Request::Set { key, value }).await?,
        Cmd::Config {
            action: Some(Config::ClearHistory),
        } => submit(Request::ClearHistory).await?,
        Cmd::Session { resume } => session(resume)?,
        Cmd::Dashboard => {
            let path = std::env::current_exe()?.with_file_name("agy-proxy-dashboard");
            return Err(Command::new(path).exec().into());
        }
        Cmd::Statusline => {
            let mut raw = vec![];
            io::stdin().take(131073).read_to_end(&mut raw)?;
            ensure!(raw.len() <= 131072, "status-line input too large");
            let mut report: Report = serde_json::from_slice(&raw)
                .map_err(|_| anyhow::anyhow!("unsupported status-line schema"))?;
            report.validate(Timestamp::now())?;
            let model = report
                .model
                .as_ref()
                .map(|m| m.display_name.as_deref().unwrap_or(&m.id))
                .unwrap_or("Antigravity");
            println!("{model}");
            if ipc::call(&Request::Observe { report }).await.is_err() {
                eprintln!("AGY-Proxy observation unavailable");
            }
        }
    }
    Ok(())
}
#[tokio::main(flavor = "current_thread")]
async fn main() {
    if let Err(e) = run().await {
        eprintln!("agy-proxy: {e}");
        std::process::exit(1);
    }
}
