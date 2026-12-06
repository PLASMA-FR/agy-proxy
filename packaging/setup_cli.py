"""User-only installation of the CLI zipapp and its two launchers."""

import argparse
import hashlib
import os
import platform
import shlex
import shutil
import subprocess
import sys
import tempfile
import zipapp
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MARK = b"PLASMA-FR/agy-proxy managed launcher v2"


def owned(path, kind, binary):
    if kind == "shortcut":
        return path.is_symlink() and os.readlink(path) == str(binary)
    if path.is_symlink() or not path.is_file():
        return False
    if kind == "desktop":
        with path.open("rb") as handle:
            return handle.readline(256).rstrip() == b"# " + MARK
    try:
        with zipfile.ZipFile(path) as archive:
            return archive.comment == MARK
    except zipfile.BadZipFile:
        return False


def desktop_command(path):
    text = str(path)
    if any(ord(c) < 32 for c in text):
        raise ValueError("Unsupported control character in installation path")
    # The key-file reader unescapes once before Desktop Entry Exec parsing.
    text = text.replace("%", "%%")
    for char in ("\\", '"', "`", "$"):
        if char == "\\":
            text = text.replace(char, char * 4)
        else:
            text = text.replace(char, "\\\\" + char)
    return '"' + text + '" app'


def remove_legacy(data, bindir, config):
    unit = config / "systemd/user/agy-proxy.service"
    if not unit.exists():
        return
    digest = "5cf40bf2cc9054bbb1c5326cb44e3c9227b2b20d012d5a708059ea331e7cdba2"
    if unit.is_symlink() or hashlib.sha256(unit.read_bytes()).hexdigest() != digest:
        raise ValueError(
            "The legacy unit has local changes. Review it before removing the old installation."
        )
    ctl = shutil.which("systemctl")
    if not ctl:
        raise ValueError("systemctl is needed to retire the installed 0.1 service.")
    subprocess.run([ctl, "--user", "disable", "--now", unit.name], check=True)
    for path in (
        unit,
        *(bindir / name for name in ("agy-proxy", "agy-proxy-dashboard", "agy-proxyd")),
        data / "applications/io.github.PLASMA_FR.AgyProxy.desktop",
        data / "icons/hicolor/scalable/apps/agy-proxy.svg",
        data / "bash-completion/completions/agy-proxy",
        data / "zsh/site-functions/_agy-proxy",
        config / "fish/completions/agy-proxy.fish",
    ):
        path.unlink(missing_ok=True)
    subprocess.run([ctl, "--user", "daemon-reload"], check=True)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["install", "uninstall"])
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--remove-legacy", action="store_true", help="Also retire the old 0.1 user service"
    )
    args = parser.parse_args()
    if platform.system() != "Linux" or os.getuid() == 0:
        raise ValueError("Run this as your ordinary Linux desktop user.")
    if sys.version_info < (3, 9):
        raise ValueError("Python 3.9 or later is required.")
    bindir = Path.home() / ".local/bin"
    data = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    if not data.is_absolute() or not config.is_absolute():
        raise ValueError("Use absolute XDG directories.")
    binary = bindir / "agyp"
    shortcut = data / "agyp-launchers/bin/agy"
    desktop = data / "applications/io.github.PLASMA_FR.agyp.desktop"
    files = [(binary, "binary"), (shortcut, "shortcut"), (desktop, "desktop")]
    for path, kind in files:
        if os.path.lexists(path) and not owned(path, kind, binary):
            raise ValueError(f"An unrelated file occupies {path}.")
    if args.dry_run:
        for path, _ in files:
            print(f"Would {args.action} {path}")
        if args.remove_legacy:
            print("Would retire the previous agy-proxy.service installation if present.")
        return
    if args.action == "uninstall":
        for path, _ in files:
            path.unlink(missing_ok=True)
        print("Removed agyp and its launchers. Your profiles are retained.")
    else:
        for name in ("bwrap", "dbus-run-session"):
            if not shutil.which(name, path=os.defpath):
                raise ValueError(f"Missing {name}. See the dependencies in README.md.")
        for path, kind in files:
            path.parent.mkdir(mode=0o755, exist_ok=True, parents=True)
            with tempfile.TemporaryDirectory(dir=path.parent) as stage:
                tmp = Path(stage) / path.name
                if kind == "binary":
                    zipapp.create_archive(
                        ROOT / "app",
                        tmp,
                        interpreter="/usr/bin/env python3",
                        filter=lambda p: len(p.parts) == 1 and p.suffix == ".py",
                    )
                    with zipfile.ZipFile(tmp, "a") as archive:
                        archive.comment = MARK
                        for name in ("LICENSE", "LICENSE.upstream"):
                            archive.write(ROOT / name, name)
                    tmp.chmod(0o755)
                    subprocess.run([str(tmp), "--version"], check=True)
                elif kind == "shortcut":
                    tmp.symlink_to(binary)
                else:
                    tmp.write_text(
                        f"""# {MARK.decode()}
[Desktop Entry]
Type=Application
Name=Antigravity (agyp profile)
Comment=Open Antigravity App with the selected account profile
Exec={desktop_command(binary)}
Icon=applications-development
Terminal=false
Categories=Development;
""",
                        encoding="utf-8",
                    )
                    tmp.chmod(0o644)
                os.replace(tmp, path)
        print(f"Installed {binary}. Run agyp accounts add personal.")
        print(
            "Optional managed agy shortcut: export PATH="
            + shlex.quote(str(shortcut.parent))
            + ':"$PATH"'
        )
    if args.remove_legacy:
        remove_legacy(data, bindir, config)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"agyp setup: {error}")
