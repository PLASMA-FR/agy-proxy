"""Private local registry. Antigravity alone owns the contents of each home."""

import fcntl
import os
import re
import secrets
import sqlite3
import stat
from contextlib import contextmanager
from pathlib import Path

from runtime import Problem


def private_dir(path):
    path.mkdir(mode=0o700, exist_ok=True, parents=True)
    entry = path.lstat()
    if not stat.S_ISDIR(entry.st_mode) or entry.st_uid != os.getuid() or entry.st_mode & 0o077:
        raise Problem(f"Expected a private, user-owned directory at {path}.")
    return path


def nickname(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,39}", value):
        raise Problem("Use 1–40 letters, digits, dots, underscores or hyphens for a nickname.")
    return value


class Registry:
    def __init__(self):
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")
        if not base.is_absolute():
            raise Problem("XDG_DATA_HOME must be absolute.")
        self.root = private_dir(base / "agyp")
        self.profiles = private_dir(self.root / "profiles")
        path = self.root / "registry.sqlite3"
        if path.is_symlink():
            raise Problem("Unexpected registry symlink.")
        self.db = sqlite3.connect(path, timeout=5)
        self.db.row_factory = sqlite3.Row
        version = self.db.execute("PRAGMA user_version").fetchone()[0]
        if version not in (0, 1):
            raise Problem("This registry requires a newer agyp version.")
        with self.db:
            self.db.execute("""CREATE TABLE IF NOT EXISTS accounts (
                nick TEXT PRIMARY KEY COLLATE NOCASE, id TEXT UNIQUE NOT NULL,
                active INTEGER NOT NULL DEFAULT 0, report TEXT, checked TEXT)""")
            self.db.execute(
                "CREATE UNIQUE INDEX IF NOT EXISTS selected ON accounts(active) WHERE active=1"
            )
            self.db.execute(
                "CREATE TABLE IF NOT EXISTS programs (surface TEXT PRIMARY KEY, path TEXT NOT NULL)"
            )
            self.db.execute("PRAGMA user_version=1")

    def apply_config(self):
        for row in self.db.execute("SELECT surface, path FROM programs"):
            if row["surface"] in ("cli", "app"):
                os.environ.setdefault("AGYP_" + row["surface"].upper(), row["path"])

    def configure(self, surface, value):
        path = Path(value).expanduser().resolve(strict=True)
        if not path.is_file() or not os.access(path, os.X_OK) or path.name == "agyp":
            raise Problem("Choose the executable from the official Antigravity distribution.")
        with self.db:
            self.db.execute("INSERT OR REPLACE INTO programs VALUES (?,?)", (surface, str(path)))

    @contextmanager
    def lock(self, name):
        fd = os.open(self.root / (name + ".lock"), os.O_CREAT | os.O_RDWR | os.O_NOFOLLOW, 0o600)
        try:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError as error:
                message = (
                    "Close the running agyp App or CLI first."
                    if name == "selection"
                    else "profile in use"
                )
                raise Problem(message) from error
            yield
        finally:
            os.close(fd)

    def get(self, nick=None):
        if nick is None:
            row = self.db.execute("SELECT * FROM accounts WHERE active=1").fetchone()
            if not row:
                raise Problem("Add a profile with agyp accounts add.")
        else:
            row = self.db.execute(
                "SELECT * FROM accounts WHERE nick=?", (nickname(nick),)
            ).fetchone()
            if not row:
                raise Problem(f"Unknown profile '{nick}'. Run agyp accounts list.")
        return row

    def home(self, row):
        if not re.fullmatch(r"[0-9a-f]{32}", row["id"]):
            raise Problem("Invalid profile identifier in registry.")
        path = self.profiles / row["id"]
        if not path.exists():
            raise Problem("The profile directory is missing.")
        return private_dir(path)

    def add(self, nick):
        nick = nickname(nick)
        with self.lock("selection"), self.db:
            if self.db.execute("SELECT 1 FROM accounts WHERE nick=?", (nick,)).fetchone():
                raise Problem(
                    f"Nickname '{nick}' already exists. Use agyp login {nick} to sign in again."
                )
            key = secrets.token_hex(16)
            path = self.profiles / key
            path.mkdir(mode=0o700)
            try:
                self.db.execute(
                    """INSERT INTO accounts (nick,id,active)
                    VALUES (?,?,NOT EXISTS (SELECT 1 FROM accounts WHERE active=1))""",
                    (nick, key),
                )
                self.db.commit()
            except sqlite3.Error:
                path.rmdir()
                raise
        return self.get(nick)

    def switch(self, nick):
        with self.lock("selection"), self.db:
            row = self.get(nick)
            self.home(row)
            self.db.execute("UPDATE accounts SET active=0 WHERE active=1")
            self.db.execute("UPDATE accounts SET active=1 WHERE id=?", (row["id"],))
        return row

    def remove(self, nick):
        with self.lock("selection"), self.db:
            row = self.get(nick)
            with self.lock(row["id"]):
                path = self.home(row)
                self.db.execute("DELETE FROM accounts WHERE id=?", (row["id"],))
                self.db.commit()
        return path
