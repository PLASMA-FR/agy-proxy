# AGY-Proxy

AGY-Proxy is a native Linux desktop companion for Google Antigravity. It shows the installed CLI, a local account register, the current runtime's model catalog, and quota observations that Antigravity chooses to publish. The Rust daemon runs under your Linux account. A Qt 6 dashboard and CLI share its private Unix socket.

**Unofficial community project.** AGY-Proxy has no affiliation with Google. Google controls authentication, entitlements, billing, agent execution and enforcement. [Integration and compliance review](COMPLIANCE.md)

![AGY-Proxy overview with a synthetic account and a simulated CLI report](docs/overview.png)

*The screenshot uses a synthetic registration and quota observation from the automated GUI test.*

## Install

Install a current stable Rust toolchain (Rust 1.89 or newer), Cargo, a C++17 compiler, GNU Make, pkg-config, Python 3, Qt 6 Widgets development headers, util-linux and a working systemd user session. Qt needs its platform plugin for your display server. The notification helper uses `gdbus`.

| Distribution | Native packages in addition to Rust and Cargo |
| --- | --- |
| Arch Linux, Omarchy | `base-devel qt6-base qt6-wayland python glib2` |
| Debian, Ubuntu | `build-essential pkg-config qt6-base-dev qt6-wayland python3 libglib2.0-bin` |
| Fedora | `gcc-c++ make pkgconf-pkg-config qt6-qtbase-devel qt6-qtwayland python3 glib2` |
| Other systemd desktops | Equivalent Qt 6 Widgets, build tools and user D-Bus session |

Build on the destination machine for its architecture and C library. The scripts recognize x86-64 and ARM64. Desktop support depends on the distribution's Qt platform plugins. The CI matrix targets Ubuntu x86-64 and ARM64. A GNOME session needs a tray host such as an AppIndicator extension to display a tray icon. The dashboard works independently of a tray.

```sh
git clone https://github.com/PLASMA-FR/agy-proxy.git
cd agy-proxy
chmod +x install.sh
./install.sh
~/.local/bin/agy-proxy dashboard
```

The installer builds all three executables, installs the desktop entry, icon and completions, registers the user unit, starts it and checks its socket. Run it as the desktop user. Use `./install.sh --enable` for automatic startup at login, or `./install.sh --no-start` to stage the installation in an environment without a running user manager. Reinstalling replaces the app components and preserves state. Add `~/.local/bin` to your shell's PATH if necessary.

Install the official Antigravity CLI separately using Google's instructions. AGY-Proxy checks `~/.local/bin/agy` and absolute PATH entries. It can start before Antigravity is installed. [Google installation guide](https://antigravity.google/docs/getting-started/)

## Account setup

1. Open Antigravity in a terminal using `agy-proxy accounts signin`. Complete Google's browser sign-in. To reauthenticate or choose another Google account for legitimate work, use `/logout` in Antigravity and restart it. Google documents that logout can purge saved authentication profiles.
2. Register an email you own using **Accounts → Add account**, or `agy-proxy accounts add you@example.com --label Personal`. A registration gives the dashboard a local nickname and a place for that email's observations. It cannot log in, select the active Google account, access a profile or establish a subscription.
3. To populate account observations, opt into Google's CLI status-line extension. Merge the following entry into your Antigravity CLI **user** settings at `~/.gemini/antigravity-cli/settings.json`. Preserve your other settings. If you already use a custom status line, review your configuration first. This installer never edits Google's settings.

   ```json
   {
     "statusLine": {
       "type": "command",
       "command": "\"$HOME/.local/bin/agy-proxy\" statusline",
       "stack_with_default": true
     }
   }
   ```

4. Open an interactive Antigravity session. When it emits a status-line update, the dashboard associates the reported email with its local registration. Unregistered identities are discarded. Compare the observation time with your current session. Change the status-line setting back inside Antigravity to stop sending updates. [Official status-line contract](https://antigravity.google/docs/cli/statusline/)

**Last observed identity** means the identity in the most recently received report for a registered account. Reports are event-driven. Signing out elsewhere, closing the CLI or using multiple independently opened sessions can make this field stale. The app never treats a historical observation as proof of present authentication.

## Dashboard

| Page | What you can do |
| --- | --- |
| Overview | Check daemon health, CLI version, registered accounts, catalog size, quota observation time and recent activity. Open or resume the official TUI. |
| Accounts | Register and forget local accounts, inspect their last tier, selected model and effort, quota fractions, absolute remaining amounts and reset deadlines. **Current usage** asks the current CLI for its native report. |
| Models | Run an explicit catalog query, search by name or identifier and filter locally classified providers. A future provider can appear as unspecified. |
| Activity | Review bounded local management events, runtime error observations, exhausted buckets, elapsed reset deadlines and confirmed replenishment. Clear history or disable it in Settings. |
| Settings | Choose system, light or dark appearance. Control tray visibility, notifications, retention and user-service startup. Open the setup and Google plans guides. |

The daemon does not poll Google. On supported versions, **Discover models** reads the documented two-column output of `agy models` for the current CLI sign-in. Unknown formats fail closed. The catalog stays in the dashboard's memory until refreshed or the observed identity changes. An account's selected model and effort can also arrive through the status line. Model providers are inferred from recognizable identifier families, separately from the runtime's identifiers and labels. [Model discovery](https://antigravity.google/docs/models/) · [Documented catalog output](https://antigravity.google/docs/cli/headless/)

Quota observations preserve Google's bucket names and units. Remaining and consumed percentages require a reported fraction. An absolute amount alone cannot establish the original allowance. A countdown uses Google's absolute reset timestamp, or a relative duration anchored at receipt time. Passing a deadline prompts a refresh. A subsequent observation can confirm replenishment. For credit balances, overages and purchasing options use `/credits` and the official App settings. [Plans and overages](https://antigravity.google/docs/plans/)

Google profile photos, verified profile names, complete unavailable-model lists, current subscription payment status and per-request analytics have no verified export in the selected structured interface. Missing values display **Unavailable — not exposed by Google**. The local event history records management and status transitions. No conversation or request transcript is collected.

## Architecture

```mermaid
flowchart LR
    GUI[Qt 6 dashboard] --> CLI[Rust CLI]
    CLI <-->|Same-UID Unix socket| D[agy-proxyd]
    D --> S[Private atomic state file]
    D --> N[Desktop notifications]
    D -->|Version and help only| A[Official Antigravity CLI]
    CLI -->|User opens session or queries models or usage| A
    A -->|Optional status-line JSON on stdin| F[agy-proxy statusline]
    F -->|Validated projection over Unix socket| D
    A --> G[Google sign-in and model execution]
```

The Rust package shares validation, state and IPC code across both binaries. A single-threaded asynchronous runtime bounds client concurrency and keeps long-lived network transports out of the service. Every 60 seconds the daemon probes local CLI version and supported commands. It checks saved deadlines every 15 seconds. Scheduled CI flags changes to the reviewed public command list and status-line schema. Changes in Google terms or undocumented semantics require a new review. The daemon and dashboard use no project files or Antigravity credential stores.

Both GTK 4 and Qt 6 support Wayland and X11. Qt 6 Widgets offers a native system tray API, platform plugins and familiar KDE integration with a single GUI toolkit. GTK 4 would require another tray implementation. Qt links dynamically and loads only for the dashboard. Rust implements the long-running service, integration adapter and CLI.

## CLI reference

| Command | Purpose |
| --- | --- |
| `agy-proxy status` / `doctor` / `version` | Daemon status, local runtime and permissions diagnostics, or companion version |
| `agy-proxy accounts list` / `accounts info EMAIL` | Show registrations or a saved observation |
| `agy-proxy accounts add EMAIL --label NAME` / `accounts remove EMAIL` | Add or remove a local registration |
| `agy-proxy accounts signin` / `accounts reauthenticate` | Open the official interactive CLI in the current terminal |
| `agy-proxy session` / `session --resume` | Open the runtime or continue its most recent conversation |
| `agy-proxy models list [--json]` | Refresh the current sign-in's catalog |
| `agy-proxy quota [EMAIL]` | Read previously observed buckets for a registration |
| `agy-proxy quota --native` | Display the current official CLI usage report if its help advertises the command |
| `agy-proxy logs` | Read local activity history |
| `agy-proxy config` / `config set KEY VALUE` / `config clear-history` | Inspect settings, update one or erase events |
| `agy-proxy dashboard` / `snapshot --cached` | Launch the GUI or read its JSON view with an explicit offline fallback |
| `agy-proxy completions bash\|zsh\|fish` | Generate completion scripts |

The installer registers Bash and Fish completions in their user locations. For Zsh, include `$XDG_DATA_HOME/zsh/site-functions` (default `~/.local/share/zsh/site-functions`) in `fpath` before running `compinit`. Configuration keys are `theme` (`system`, `dark`, `light`), `history`, `tray` and `notifications` (booleans).

## Service, updates and removal

```sh
systemctl --user start agy-proxy
systemctl --user stop agy-proxy
systemctl --user restart agy-proxy
systemctl --user reload agy-proxy
systemctl --user status agy-proxy
systemctl --user enable agy-proxy
journalctl --user -u agy-proxy -f
```

`./update.sh` fast-forwards a clean Git checkout and reruns the installer. Use `./uninstall.sh` to stop and remove installed components. Use `./uninstall.sh --purge` to also remove AGY-Proxy's own state. Both leave official Antigravity credentials and projects alone. Remove the optional status-line entry yourself inside Antigravity.

## Security and troubleshooting

* **Socket unavailable.** Run `agy-proxy doctor` in the same user's graphical login, then check the unit and journal. The socket lives at `$XDG_RUNTIME_DIR/agy-proxy/control.sock`. The parent must be private and user-owned. Mode 0700 directories and a mode 0600 socket are enforced.
* **Offline dashboard.** Cached data is read from `$XDG_STATE_HOME/agy-proxy/state.json`, defaulting to `~/.local/state/agy-proxy/state.json`. This private cache contains user metadata. The offline banner and observation times identify stale data.
* **No quota or account details.** Confirm the official sign-in, email registration, daemon status and status-line setting. Different runtime versions, plans and surfaces may omit fields. Use native `/usage`, `/model` and `/credits` for the current session.
* **CLI unavailable or incompatible.** Run `agy --version` and `agy --help`. The daemon checks installed command availability and records changes in its journal. After upgrading Google Antigravity, refresh discovery. The desktop App alone cannot supply the CLI status-line feed.
* **Wayland or tray problems.** Install the Qt Wayland platform plugin and check your desktop's tray host. An enabled, available tray keeps the dashboard accessible after closing its window. Use the tray's Quit action to exit.
* **Damaged or newer state.** Stop the daemon, preserve the private state file, and restore a known good backup or use a compatible version. The daemon refuses to overwrite an unreadable or unknown schema.

AGY-Proxy has no account pool, automatic account rotation, public listener or inference endpoint. There is no retry queue for model requests. The native runtime keeps streaming, reasoning, tools, MCP, context, permission dialogs and quota enforcement. Google retains control of any supported paid overages. [Security design](SECURITY.md) · [Research, restrictions and sources](COMPLIANCE.md)

## Development and releases

```sh
make all
make lint
make test
cargo install cargo-audit --locked
cargo audit --deny warnings
scripts/release.sh
```

Formatting uses rustfmt and clang-format 19.1.7. Tests use isolated XDG directories, synthetic identities, a simulated CLI and the actual Qt dashboard on its offscreen platform. The notification test uses an isolated D-Bus session and a simulated freedesktop notification host when the system Python has GLib bindings. `scripts/test-service.sh` exercises a real systemd user manager in a disposable login after installation, including restart after a crash. It enables, restarts and disables that test user's unit. Live Google account access is outside the automated suite.

CI builds and tests both Linux architectures, audits the locked Rust dependencies, and generates installable archives and SHA-256 checksums on pushes to main, version tags or manual workflow dispatch. Install an archive by extracting it and running its `install.sh`. Binary compatibility depends on the runner's glibc and Qt versions. Building from source uses the distribution's own versions. [Verification record](docs/verification.md) · [Contributing](CONTRIBUTING.md) · [Changelog](CHANGELOG.md) · [MIT license](LICENSE)
