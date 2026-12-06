# agyp

A service-free Linux CLI for switching between your own Google Antigravity profiles. Sign in once per nickname using Google's runtime. Select a nickname before starting work, then open the official App or CLI with that profile. This is an unofficial community project, unaffiliated with Google.

```sh
agyp accounts add personal
agyp accounts add work
agyp accounts list
agyp switch work
agyp cli --workspace "$PWD"
# Or launch the desktop App
agyp app
```

**The selection applies to the managed launchers.** Use **Antigravity (agyp profile)** in your application menu, `agyp app`, or `agyp cli`. The standalone Google launcher uses your ordinary Linux home. To use the familiar `agy` command with managed profiles, enable the shortcut described below.

## Install

Requires Python 3.9+, Bubblewrap with `--perms` support, `dbus-run-session`, working unprivileged mount/PID namespaces, and the official Linux Antigravity CLI. Install Google's App to use the desktop launcher. Install a system browser for Google sign-in. A compatible Linux Secret Service provider may also be needed by your Antigravity build.

| Distribution | Packages |
| --- | --- |
| Arch / Omarchy | `sudo pacman -S python bubblewrap dbus` |
| Debian / Ubuntu | `sudo apt install python3 bubblewrap dbus-daemon` |
| Fedora | `sudo dnf install python3 bubblewrap dbus-daemon` |

```sh
git clone https://github.com/PLASMA-FR/agy-proxy.git
cd agy-proxy
./install.sh
export PATH="$HOME/.local/bin:$PATH"
agyp doctor
```

Run the installer as your desktop user. It installs a Python executable archive, a desktop entry and a shell shortcut. It checks for file conflicts, supports `--dry-run`, and can be rerun. It installs no user service. The Python code is architecture-independent. Use the matching official Linux runtimes for your machine. [Google downloads](https://antigravity.google/download/)

If Antigravity is unpacked outside your PATH, point to the executable **inside its extracted App directory**. The saved path also works when the App starts from the desktop menu.

```sh
agyp config --app "$HOME/Applications/Antigravity-x64/antigravity"
# Optional, if agy isn't already found automatically
agyp config --cli "$HOME/.gemini/bin/agy"
```

To use the managed `agy` shortcut, add this line to your shell configuration. The installer prints the equivalent command for a custom XDG data directory. Within a Git checkout the shortcut shares that checkout and starts in the current subdirectory. Elsewhere it starts in the selected profile's private home. Existing aliases or shell functions called `agy` take precedence over PATH.

```sh
export PATH="${XDG_DATA_HOME:-$HOME/.local/share}/agyp-launchers/bin:$HOME/.local/bin:$PATH"
```

## Add, switch and check quota

1. Run `agyp accounts add` and enter a nickname, or use `agyp accounts add personal`. Complete sign-in inside the official CLI. Exit the CLI once enrollment finishes. A nickname identifies the local profile. Check the Google identity in Antigravity itself.
2. Repeat for your other account. Close the managed App or CLI and run `agyp switch work`. The next launch of either opens the selected profile. There is one interactive managed surface at a time. A switch while it is open fails cleanly and leaves your previous selection in place.
3. Run `agyp accounts list`. For each idle profile, agyp invokes the official `agy usage --json`, once, under that profile's own home. It prints all recognized model groups and windows with the remaining fraction or amount and reset time where reported. This command neither sends a model prompt nor changes the selected nickname.
4. A running profile, expired sign-in, locked keyring, unsupported runtime, or offline connection can prevent a refresh. A previous successful observation gets a **cached** label and UTC timestamp. Otherwise the row says **unavailable**. `--cached` skips all runtime calls.

### Command reference

| Command | Behavior |
| --- | --- |
| `agyp accounts add [NICK] [--no-login]` | Create a private profile. The first is selected automatically. `--no-login` defers enrollment. |
| `agyp accounts list [--cached] [--json]` | Show selected nickname, quota buckets, observation time and refresh errors. |
| `agyp accounts remove NICK` | Unregister the nickname and print the retained home path. Removing the selected profile clears the selection. |
| `agyp switch NICK` / `agyp current` | Select by case-insensitive nickname or print the current nickname. |
| `agyp login [NICK]` | Open the official CLI to finish sign-in or use its `/logout` and sign in again. |
| `agyp cli` / `agyp app` | Run Google's executable in the selected profile. Use `--workspace DIR` to mount a project read/write at `/work`. Pass runtime flags after `--`. |
| `agyp config [--cli PATH] [--app PATH]` | Remember or print executable paths. `AGYP_CLI` and `AGYP_APP` override them for a single invocation. |
| `agyp doctor` / `agyp --version` | Check executable discovery and namespace support, or print the version. |

## How switching works

Each nickname has its own persistent Linux home under `${XDG_DATA_HOME:-~/.local/share}/agyp/profiles/`. Bubblewrap mounts that directory at your usual home path for the child process. It supplies a private temporary directory, process namespace and D-Bus session. Google's original executable handles authentication, quota queries, model access and its own stored sessions. agyp stores nicknames, selection and displayed quota observations in a private SQLite registry.

```text
agyp switch work                → select a nickname in the registry
agyp cli / managed App launcher → work's private home → official Antigravity
agyp accounts list              → each idle home → official agy usage --json
```

Choose a project directory with `--workspace` to share it with that profile. Other files in your normal home, host developer credentials, plugins and host session bus are outside the managed environment. Install profile-specific tools/configuration inside the profile if necessary. Desktop display sockets, the system software directories and the network are available to the runtime. Treat a shared workspace and any code you execute there with the same care you would in Antigravity directly.

## Update, migrate and uninstall

Run `./update.sh` for a fast-forward update, or pull the changes and rerun `./install.sh`. If you installed the previous AGY-Proxy 0.1 dashboard and service, use `./install.sh --remove-legacy` from a running user session to stop and remove that installation. It preserves the old application's data. Existing sessions in the stock Antigravity installation or the upstream token vault are not imported. Sign in once in each new profile.

Run `./uninstall.sh` to remove the agyp command and launchers. Profiles are retained because a profile can contain projects and conversations. Before disposing of one, sign out in its official runtime, keep any projects you need, and review the exact directory printed by `agyp accounts remove NICK`.

## Troubleshooting

- **Another identity appears in the App.** Open **Antigravity (agyp profile)** and check `agyp current`. A stock desktop shortcut opens the ordinary Google session. If multiple builds are installed, select the correct executable with `agyp config --app`.
- **Ubuntu reports `bwrap: setting up uid map: Permission denied`.** On Ubuntu 24.04 the distribution ships a scoped `bwrap-userns-restrict` policy in `apparmor-profiles`. Ask your administrator to enable the packaged policy if compatible with your local security configuration. The installer changes no host security policy. [Ubuntu package contents](https://packages.ubuntu.com/noble-updates/all/apparmor-profiles/filelist)
- **The nickname exists after a cancelled sign-in.** Resume with `agyp login NICK`. The registry records the nickname when the local home is created, before Google authenticates it.
- **Quota is unavailable.** Select the affected profile and run `agyp cli -- usage --json` to see Google's own diagnostic. A runtime with the `usage` subcommand is required. An encrypted keyring that needs an interactive unlock can prevent headless quota reads.
- **Bubblewrap or a browser fails to start.** Run `agyp doctor`, check your distribution's namespace support and installed system browser. There is no automatic fallback to the host sign-in. Hardened systems, Snap/Flatpak browser handoff, remote desktops, and enterprise SSO that requires host desktop services can require a different setup.
- **Can't find a host project.** Use `agyp app --workspace /path/to/project` or `agyp cli --workspace /path/to/project`. Inside Antigravity open `/work`. Terminal-launched sessions show runtime errors directly.

## Development and verification

Run `python3 -m unittest discover -s tests -v` as a normal Linux user with the dependencies above. Integration tests install and invoke the packaged command and use actual Bubblewrap and D-Bus with two synthetic identities. They cover both launchers, zero and stale quotas, selection, conflicting files, uninstall, and failure recovery. The workflow also runs Ruff, Bandit and packages the installable source archive.

The Linux x86-64 release check used Google's CLI 1.5.25 and opened an Antigravity App 2.38.0 window on both X11 and Wayland. These were signed-out smoke tests. Authenticated quota and account-switch assertions use synthetic data. Desktop keyring behavior, Google sign-in and live subscription data require verification on your device.

agyp adapts the upstream switcher's quota-report parser under the MIT license. See [upstream](https://github.com/ismaelsoilet/antigravity-account-switcher/tree/3737165d5ab888382ef852c9e2c194bb4fc2bbaf), [LICENSE.upstream](LICENSE.upstream), [COMPLIANCE.md](COMPLIANCE.md) and [SECURITY.md](SECURITY.md).
