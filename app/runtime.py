"""Launch native Antigravity with its own home, temporary files and session bus."""

import os
import pwd
import selectors
import shutil
import subprocess
import time
from pathlib import Path

# These are fixed Linux mount destinations and the standard X server socket.
# None is opened as a temporary file.
PRIVATE_TMP = "/tmp"  # nosec B108
X11_SOCKETS = "/tmp/.X11-unix"  # nosec B108


class Problem(Exception):
    pass


def system_tool(name):
    path = shutil.which(name, path=os.defpath)
    if not path:
        raise Problem(f"Install {name} before starting Antigravity.")
    return path


def program(surface):
    override = os.getenv("AGYP_CLI" if surface == "cli" else "AGYP_APP")
    if override and not Path(override).is_absolute():
        raise Problem("Set the runtime override to an absolute executable path.")
    names = ["agy"] if surface == "cli" else ["antigravity-app", "antigravity"]
    candidates = (
        [Path(override)]
        if override
        else [
            Path(folder) / name
            for name in names
            for folder in [
                *os.get_exec_path(),
                Path.home() / ".gemini/bin",
                Path.home() / ".local/bin",
            ]
            if Path(folder).is_absolute()
        ]
    )
    for path in candidates:
        if path.is_file() and os.access(path, os.X_OK):
            exe = path.resolve()
            # The optional 'agy' shortcut is a symlink to our installed zipapp.
            if exe.name != "agyp" and (surface == "cli" or exe.name != "agy"):
                return exe
    key = "AGYP_CLI" if surface == "cli" else "AGYP_APP"
    raise Problem(f"Install the official Antigravity {surface}, or set {key} to its executable.")


def command(profile, surface, args, workspace=None, graphical=True):
    exe = program(surface)
    bwrap = system_tool("bwrap")
    dbus = system_tool("dbus-run-session")
    login = pwd.getpwuid(os.getuid())
    home = Path(login.pw_dir)
    runtime = Path("/run/user") / str(os.getuid())
    env = {
        "HOME": str(home),
        "USER": login.pw_name,
        "LOGNAME": login.pw_name,
        "PATH": "/run/agyp-bin:/usr/local/bin:/usr/bin:/bin",
        "XDG_RUNTIME_DIR": str(runtime),
        "XDG_CONFIG_HOME": str(home / ".config"),
        "XDG_DATA_HOME": str(home / ".local/share"),
        "XDG_CACHE_HOME": str(home / ".cache"),
        "XDG_STATE_HOME": str(home / ".local/state"),
    }
    options = [
        bwrap,
        "--die-with-parent",
        "--unshare-pid",
        "--unshare-ipc",
        "--unshare-uts",
        "--clearenv",
        "--proc",
        "/proc",
        "--dev",
        "/dev",
        "--ro-bind",
        "/sys",
        "/sys",
        "--perms",
        "01777",
        "--dir",
        PRIVATE_TMP,
        "--perms",
        "0700",
        "--dir",
        str(runtime),
        "--bind",
        str(profile),
        str(home),
    ]
    for path in ("/usr", "/etc", "/opt", "/bin", "/lib", "/lib32", "/lib64", "/sbin"):
        src = Path(path)
        if src.is_symlink():
            options += ["--symlink", os.readlink(src), path]
        elif src.exists():
            options += ["--ro-bind", path, path]
    # systemd-resolved and NetworkManager commonly put the real resolver
    # configuration under /run, which is private to this invocation.
    resolv = Path("/etc/resolv.conf")
    if resolv.is_symlink() and resolv.is_file():
        target = resolv.resolve()
        if target.is_relative_to("/run"):
            options += ["--ro-bind", str(target), str(target)]
    for name in ("TERM", "COLORTERM", "LANG", "LC_ALL", "LC_CTYPE", "TZ"):
        if name in os.environ:
            env[name] = os.environ[name]
    cli = program("cli") if surface == "cli" else None
    if surface == "app":
        try:
            cli = program("cli")
        except Problem:
            pass
    if cli:
        options += ["--ro-bind", str(cli), "/run/agyp-bin/agy"]
    if surface == "cli":
        entry = "/run/agyp-bin/agy"
    elif any(exe.is_relative_to(root) for root in ("/usr", "/opt")):
        entry = str(exe)
    else:
        if exe.parent in (Path.home(), home, Path("/"), Path(PRIVATE_TMP)):
            raise Problem("Place Antigravity App in its own unpacked application directory.")
        options += ["--ro-bind", str(exe.parent), "/run/agyp-app"]
        entry = str(Path("/run/agyp-app") / exe.name)

    if graphical:
        display = os.getenv("DISPLAY", "")
        if display.startswith(":") or display.startswith("unix:"):
            options += ["--ro-bind-try", X11_SOCKETS, X11_SOCKETS]
            env["DISPLAY"] = display
            authority = Path(os.environ.get("XAUTHORITY") or Path.home() / ".Xauthority")
            if authority.is_file():
                options += ["--ro-bind", str(authority.resolve()), "/run/agyp-xauthority"]
                env["XAUTHORITY"] = "/run/agyp-xauthority"
        wayland = os.environ.get("WAYLAND_DISPLAY")
        if wayland:
            sock = Path(wayland)
            if not sock.is_absolute():
                sock = Path(os.environ.get("XDG_RUNTIME_DIR", str(runtime))) / sock
            if sock.is_socket():
                dest = runtime / "wayland-agyp"
                options += ["--ro-bind", str(sock), str(dest)]
                env["WAYLAND_DISPLAY"] = dest.name
        options += ["--dev-bind-try", "/dev/dri", "/dev/dri"]
    cwd = str(home)
    if workspace:
        work = Path(workspace).resolve(strict=True)
        if (
            not work.is_dir()
            or work in (home, Path.home(), Path(PRIVATE_TMP))
            or any(work.is_relative_to(root) for root in ("/sys", "/dev", "/proc", "/etc", "/run"))
            or any(
                work.is_relative_to(base / private)
                for base in (home, Path.home())
                for private in (".ssh", ".gnupg", ".local/share/keyrings", ".config", ".gemini")
            )
            or work in profile.parents
            or work.is_relative_to(profile.parent)
        ):
            raise Problem(
                "Choose a project directory outside the profile store, separate from your home."
            )
        options += ["--bind", str(work), "/work"]
        host_cwd = Path.cwd()
        cwd = (
            str(Path("/work") / host_cwd.relative_to(work))
            if host_cwd.is_relative_to(work)
            else "/work"
        )
    for key, value in env.items():
        options += ["--setenv", key, value]
    return [*options, "--chdir", cwd, "--", dbus, "--", entry, *args]


def usage(profile):
    from quota import parse_usage_output

    argv = command(profile, "cli", ["usage", "--json"], graphical=False)
    # Consume at most one bounded report, including on malformed or noisy releases.
    with subprocess.Popen(
        argv, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL
    ) as child:
        deadline = time.monotonic() + 12
        data = bytearray()
        try:
            with selectors.DefaultSelector() as selector:
                selector.register(child.stdout, selectors.EVENT_READ)
                while True:
                    if not selector.select(max(0, deadline - time.monotonic())):
                        raise Problem("usage timed out")
                    chunk = os.read(child.stdout.fileno(), 16384)
                    if not chunk:
                        break
                    data.extend(chunk)
                    if len(data) > 256 * 1024:
                        raise Problem("usage report too large")
            if child.wait(timeout=max(0, deadline - time.monotonic())):
                raise Problem(
                    "usage unavailable; check sign-in with agyp login or run agyp cli -- usage"
                )
            return parse_usage_output(data)
        except subprocess.TimeoutExpired as error:
            raise Problem("usage timed out") from error
        except (ValueError, RecursionError) as error:
            raise Problem("unrecognized usage report") from error
        finally:
            if child.poll() is None:
                child.kill()
            child.stdout.close()
