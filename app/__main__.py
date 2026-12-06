import argparse
import json
import os
import sqlite3
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import runtime
from runtime import Problem
from store import Registry

VERSION = "0.2.0"


def parser():
    cli = argparse.ArgumentParser(
        prog="agyp", description="Choose a local Antigravity account profile."
    )
    cli.add_argument("--version", action="version", version=f"agyp {VERSION}")
    cmd = cli.add_subparsers(dest="command", required=True)
    accounts = cmd.add_parser("accounts", help="Manage local profiles").add_subparsers(
        dest="action", required=True
    )
    add = accounts.add_parser("add", help="Create a profile and open Google's sign-in")
    add.add_argument("nick", metavar="NICK", nargs="?")
    add.add_argument("--no-login", action="store_true", help="Register now and sign in later")
    ls = accounts.add_parser("list", help="Show all profiles and quota reported by Antigravity")
    ls.add_argument(
        "--cached",
        action="store_true",
        help="Read the last observation without launching Antigravity",
    )
    ls.add_argument("--json", action="store_true", help="Print machine-readable output")
    accounts.add_parser("remove", help="Unregister a nickname and retain its files").add_argument(
        "nick", metavar="NICK"
    )
    cmd.add_parser("switch", help="Select a profile for both launchers").add_argument(
        "nick", metavar="NICK"
    )
    cmd.add_parser("current", help="Print the selected nickname")
    cmd.add_parser("login", help="Sign in or reauthenticate inside Antigravity").add_argument(
        "nick", nargs="?", metavar="NICK"
    )
    for surface in ("cli", "app"):
        launch = cmd.add_parser(
            surface, help=f"Start the official {surface} in the selected profile"
        )
        launch.add_argument(
            "--workspace", metavar="DIR", help="Share this project read/write at /work"
        )
        launch.add_argument("args", nargs=argparse.REMAINDER, help="Pass arguments after --")
    config = cmd.add_parser(
        "config", help="Remember native runtime paths for terminal and desktop launches"
    )
    config.add_argument("--app", metavar="EXECUTABLE")
    config.add_argument("--cli", metavar="EXECUTABLE")
    cmd.add_parser("doctor", help="Check namespace support and detect installed runtimes")
    return cli


def launch(store, surface, nick=None, args=(), workspace=None):
    with store.lock("selection"):
        row = store.get(nick)
        with store.lock(row["id"]):
            argv = runtime.command(store.home(row), surface, args, workspace)
            return subprocess.call(argv)


def account_list(store, cached, as_json):
    results = []
    for row in store.db.execute("SELECT * FROM accounts ORDER BY nick").fetchall():
        report = json.loads(row["report"]) if row["report"] else []
        checked = row["checked"]
        status = "cached" if report else "unavailable"
        error = None
        if not cached:
            try:
                with store.lock(row["id"]):
                    report = runtime.usage(store.home(row))
                    checked = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    with store.db:
                        store.db.execute(
                            "UPDATE accounts SET report=?, checked=? WHERE id=?",
                            (json.dumps(report), checked, row["id"]),
                        )
                    status = "live"
            except (Problem, OSError) as exc:
                error = str(exc)
        results.append(
            dict(
                nickname=row["nick"],
                selected=bool(row["active"]),
                status=status,
                observed_at=checked,
                buckets=report,
                error=error,
            )
        )
    if as_json:
        print(json.dumps(results, indent=2))
        return
    if not results:
        print("No profiles. Run agyp accounts add.")
    for result in results:
        marker = "*" if result["selected"] else " "
        print(
            f"{marker} {result['nickname']}  [{result['status']}]  {result['observed_at'] or ''}".rstrip()
        )
        for bucket in result["buckets"]:
            value = "unavailable"
            if bucket["percent"] is not None:
                value = f"{bucket['percent']:g}% remaining"
            elif bucket["amount"] is not None:
                value = f"{bucket['amount']:g} remaining"
            group = (bucket["group"] + " / ") if bucket["group"] else ""
            reset = ("  resets " + bucket["reset"]) if bucket["reset"] else ""
            print(f"    {group}{bucket['window']}  {value}{reset}")
        if result["error"]:
            print("    " + result["error"])


def doctor():
    ok = True
    for surface in ("cli", "app"):
        try:
            print(f"{surface}: {runtime.program(surface)}")
        except Problem as error:
            print(error)
            if surface == "cli":
                ok = False
    bwrap = runtime.system_tool("bwrap")
    runtime.system_tool("dbus-run-session")
    check = subprocess.run([bwrap, "--ro-bind", "/", "/", "--unshare-pid", "--", "/bin/true"])
    print("Linux namespaces available" if check.returncode == 0 else "Linux namespaces unavailable")
    return 0 if ok and check.returncode == 0 else 1


def main():
    os.umask(0o077)
    if Path(sys.argv[0]).name == "agy":
        cwd = Path.cwd()
        project = next(
            (directory for directory in (cwd, *cwd.parents) if (directory / ".git").exists()), None
        )
        options = ["--workspace", str(project)] if project else []
        args = parser().parse_args(["cli", *options, "--", *sys.argv[1:]])
    else:
        args = parser().parse_args()
    store = Registry()
    try:
        if args.command == "config":
            for surface in ("cli", "app"):
                path = getattr(args, surface)
                if path:
                    store.configure(surface, path)
            for row in store.db.execute("SELECT surface,path FROM programs ORDER BY surface"):
                print(f"{row['surface']}: {row['path']}")
            return 0
        store.apply_config()
        if args.command == "doctor":
            return doctor()
        if args.command == "accounts":
            if args.action == "add":
                nick = args.nick
                if not nick:
                    if not sys.stdin.isatty():
                        raise Problem("Supply a nickname, for example agyp accounts add personal.")
                    nick = input("Account nickname: ").strip()
                row = store.add(nick)
                print(f"Created {row['nick']}. Sign in inside Antigravity.", flush=True)
                if not args.no_login:
                    return launch(store, "cli", nick)
            elif args.action == "list":
                account_list(store, args.cached, args.json)
            else:
                path = store.remove(args.nick)
                print(f"Unregistered {args.nick}. Its private home is retained at {path}.")
        elif args.command == "switch":
            row = store.switch(args.nick)
            print(f"Selected {row['nick']} for agyp cli and agyp app.")
        elif args.command == "current":
            print(store.get()["nick"])
        elif args.command == "login":
            return launch(store, "cli", args.nick)
        else:
            forwarded = args.args[1:] if args.args[:1] == ["--"] else args.args
            return launch(store, args.command, args=forwarded, workspace=args.workspace)
    finally:
        store.db.close()
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (Problem, OSError, sqlite3.Error, EOFError) as exc:
        sys.exit(f"agyp: {exc}")
    except KeyboardInterrupt:
        sys.exit(130)
