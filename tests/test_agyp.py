import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "app"))
from quota import parse_usage_output  # noqa: E402

# Nothing in this simulated runtime authenticates or contacts a network.
FAKE = """#!/usr/bin/python3
import json,os,sys,time
from pathlib import Path
p=Path.home()/'fixture.json'
args=sys.argv[1:]
if args == ['usage','--json']:
    if (Path.home()/'noise').exists():
        print('x'*300000)
        sys.exit(0)
    if not p.exists(): sys.exit(4)
    x=json.loads(p.read_text())
    print(json.dumps({'command':{'data':{'groups':[{'name':'Group','buckets':[
        {'window':'weekly','remaining_fraction':x['quota']}]}]}}}))
elif args and args[0]=='enroll':
    p.write_text(json.dumps({'name':args[1],'quota':float(args[2])}))
elif args and args[0]=='hold':
    Path('/work/ready').touch()
    while not Path('/work/release').exists(): time.sleep(0.04)
elif args and args[0]=='noise':
    (Path.home()/'noise').touch()
elif args and args[0]=='fail':
    p.unlink()
elif args and args[0]=='env':
    print(json.dumps({'name':json.loads(p.read_text())['name'],'env':os.getenv('AGYP_TEST_MARK'),
          'cwd':os.getcwd(),'bus':os.getenv('DBUS_SESSION_BUS_ADDRESS'),
          'external':Path(args[1]).exists(),'input':args[2:]}))
else:
    print(json.loads(p.read_text())['name'] if p.exists() else 'signed out')
"""


class Parsing(unittest.TestCase):
    def bucket(self, **fields):
        report = {"groups": [{"name": "Group", "buckets": [{"window": "5h", **fields}]}]}
        return parse_usage_output(json.dumps(report))[0]

    def test_explicit_percentage_one_is_one_percent(self):
        self.assertEqual(self.bucket(remainingPercentage=1)["percent"], 1)
        self.assertEqual(self.bucket(remainingFraction=1)["percent"], 100)

    def test_exhaustion_missing_and_amount(self):
        self.assertEqual(self.bucket(remaining_fraction=0)["percent"], 0)
        self.assertIsNone(self.bucket()["percent"])
        self.assertIsNone(self.bucket(remainingFraction=True)["percent"])
        self.assertIsNone(self.bucket(remainingFraction=-1)["percent"])
        self.assertIsNone(self.bucket(remainingFraction=7)["percent"])
        self.assertEqual(self.bucket(remaining_amount=12.5)["amount"], 12.5)

    def test_reset_requires_real_time_with_timezone(self):
        for invalid in ("unknown", "1970-01-01T00:00:00Z", "2026-12-07", "20\x1b"):
            self.assertIsNone(self.bucket(reset_time=invalid)["reset"])
        self.assertEqual(
            self.bucket(reset_time="2027-01-02T03:00:00Z")["reset"], "2027-01-02T03:00:00Z"
        )

    def test_future_and_malformed_schema(self):
        for value in ("[]", "null", "bad", '{"groups":[]}', '{"command":1}'):
            with self.assertRaises(ValueError):
                parse_usage_output(value)


class Installed(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name) / "Linux Home"
        self.home.mkdir()
        self.data = self.home / ".local/share"
        self.folder = Path(self.temp.name) / "native"
        self.folder.mkdir()
        self.exe = self.folder / "fake"
        self.exe.write_text(FAKE)
        self.exe.chmod(0o755)
        self.env = dict(
            os.environ,
            HOME=str(self.home),
            XDG_DATA_HOME=str(self.data),
            XDG_CONFIG_HOME=str(self.home / ".config"),
            AGYP_CLI=str(self.exe),
            AGYP_APP=str(self.exe),
            AGYP_TEST_MARK="host",
            DBUS_SESSION_BUS_ADDRESS="invalid:host",
        )
        self.agyp = self.home / ".local/bin/agyp"
        self.run_program(ROOT / "install.sh")

    def run_program(self, *args, ok=True):
        proc = subprocess.run(args, env=self.env, capture_output=True, text=True, timeout=25)
        if ok:
            self.assertEqual(proc.returncode, 0, proc.stderr)
        else:
            self.assertNotEqual(proc.returncode, 0, proc.stdout)
        return proc

    def cli(self, *args, **kwargs):
        return self.run_program(self.agyp, *args, **kwargs)

    def rows(self, *args):
        return json.loads(self.cli("accounts", "list", "--json", *args).stdout)

    def add(self, nickname):
        self.cli("accounts", "add", nickname, "--no-login")

    def test_two_accounts_share_selection_across_surfaces_and_shortcut(self):
        self.add("Home")
        self.cli("cli", "--", "enroll", "first", "0.51")
        self.add("Work")
        self.cli("switch", "wOrK")
        self.assertEqual(self.cli("app").stdout.strip(), "signed out")
        self.cli("cli", "--", "enroll", "second", "0")
        self.assertEqual(self.cli("app").stdout.strip(), "second")
        rows = self.rows()
        self.assertEqual([r["buckets"][0]["percent"] for r in rows], [51, 0])
        self.assertEqual([r["status"] for r in rows], ["live", "live"])
        self.assertEqual([r["selected"] for r in rows], [False, True])
        self.assertEqual(self.cli("current").stdout.strip(), "Work")
        self.cli("switch", "home")
        self.assertEqual(
            self.run_program(self.data / "agyp-launchers/bin/agy").stdout.strip(), "first"
        )
        self.assertEqual(self.cli("app").stdout.strip(), "first")

    def test_offline_preserves_last_observation(self):
        self.add("sample")
        self.assertEqual(self.rows()[0]["status"], "unavailable")
        self.cli("cli", "--", "enroll", "sample", "0.25")
        live = self.rows()[0]
        self.cli("cli", "--", "fail")
        cached = self.rows()[0]
        self.assertEqual(cached["status"], "cached")
        self.assertTrue(cached["error"])
        self.assertEqual(cached["observed_at"], live["observed_at"])
        self.assertEqual(cached["buckets"], live["buckets"])
        self.assertIsNone(self.rows("--cached")[0]["error"])

    def test_workspace_home_environment_and_arguments(self):
        self.add("one")
        self.cli("cli", "--", "enroll", "personal", "1")
        project = Path(self.temp.name) / "project"
        project.mkdir()
        host_file = self.home / "host-private"
        host_file.touch()
        result = self.cli(
            "cli", "--workspace", project, "--", "env", str(host_file), "$(false)", "a b"
        )
        value = json.loads(result.stdout)
        self.assertFalse(value["external"])
        self.assertIsNone(value["env"])
        self.assertNotEqual(value["bus"], self.env["DBUS_SESSION_BUS_ADDRESS"])
        self.assertEqual(value["cwd"], "/work")
        self.assertEqual(value["input"], ["$(false)", "a b"])
        self.cli("app", "--workspace", self.home, ok=False)

    def test_running_surface_prevents_switch_and_recovers(self):
        self.add("first")
        self.add("second")
        project = Path(self.temp.name) / "project"
        project.mkdir()
        proc = subprocess.Popen(
            [self.agyp, "app", "--workspace", project, "--", "hold"], env=self.env
        )
        try:
            for _ in range(100):
                if (project / "ready").is_file() or proc.poll() is not None:
                    break
                time.sleep(0.05)
            self.assertTrue((project / "ready").is_file())
            self.assertIn("Close", self.cli("switch", "second", ok=False).stderr)
            self.assertEqual(self.rows()[0]["error"], "profile in use")
            self.assertEqual(self.cli("current").stdout.strip(), "first")
        finally:
            (project / "release").touch()
            proc.wait(timeout=5)
        self.cli("switch", "second")

    def test_registry_and_removal(self):
        self.add("work")
        self.cli("accounts", "add", "WoRk", "--no-login", ok=False)
        self.cli("accounts", "add", "../bad", "--no-login", ok=False)
        self.cli("switch", "missing", ok=False)
        self.assertEqual(self.cli("current").stdout.strip(), "work")
        root = self.data / "agyp"
        self.assertEqual(root.stat().st_mode & 0o777, 0o700)
        homes = list((root / "profiles").iterdir())
        self.cli("accounts", "remove", "work")
        self.assertTrue(homes[0].is_dir())
        self.assertEqual(self.rows("--cached"), [])
        self.cli("current", ok=False)
        with sqlite3.connect(root / "registry.sqlite3") as db:
            db.execute("PRAGMA user_version=9")
        self.cli("accounts", "list", "--cached", ok=False)

    def test_installer_idempotency_uninstall_and_conflicts(self):
        self.add("preserved")
        self.run_program(ROOT / "install.sh", "--dry-run")
        self.run_program(ROOT / "install.sh")
        desktop = self.data / "applications/io.github.PLASMA_FR.agyp.desktop"
        self.assertIn(str(self.agyp), desktop.read_text())
        self.run_program(ROOT / "uninstall.sh")
        self.assertFalse(self.agyp.exists())
        self.assertFalse(desktop.exists())
        self.run_program(ROOT / "uninstall.sh")
        self.run_program(ROOT / "install.sh")
        self.assertEqual(self.cli("current").stdout.strip(), "preserved")
        desktop.write_text("")
        self.run_program(ROOT / "install.sh", ok=False)
        self.run_program(ROOT / "uninstall.sh", ok=False)
        self.assertEqual(desktop.read_text(), "")

    def test_oversized_output_and_recovery_after_interruption(self):
        self.add("one")
        self.cli("cli", "--", "noise")
        self.assertEqual(self.rows()[0]["error"], "usage report too large")
        self.add("two")
        project = Path(self.temp.name) / "project"
        project.mkdir()
        proc = subprocess.Popen(
            [self.agyp, "app", "--workspace", project, "--", "hold"], env=self.env
        )
        try:
            for _ in range(100):
                if (project / "ready").exists():
                    break
                time.sleep(0.05)
            self.assertTrue((project / "ready").exists())
        finally:
            proc.kill()
            proc.wait(timeout=5)
            (project / "release").touch()
        self.cli("switch", "two")
        self.assertEqual(self.cli("app").stdout.strip(), "signed out")

    def test_shell_shortcut_keeps_git_checkout_subdirectory(self):
        self.add("one")
        self.cli("cli", "--", "enroll", "first", "1")
        project = self.home / "project"
        nested = project / "src"
        nested.mkdir(parents=True)
        (project / ".git").mkdir()
        result = subprocess.run(
            [self.data / "agyp-launchers/bin/agy", "env", str(self.home / "private")],
            env=self.env,
            cwd=nested,
            capture_output=True,
            text=True,
            check=True,
        )
        self.assertEqual(json.loads(result.stdout)["cwd"], "/work/src")

    def test_legacy_migration_only_removes_recognized_installation(self):
        unit = self.home / ".config/systemd/user/agy-proxy.service"
        unit.parent.mkdir(parents=True)
        unit.write_text("custom local unit")
        self.run_program(ROOT / "install.sh", "--remove-legacy", ok=False)
        self.assertEqual(unit.read_text(), "custom local unit")

    def test_config_persistent_and_retry_login(self):
        self.add("a")
        self.cli("config", "--cli", self.exe, "--app", self.exe)
        del self.env["AGYP_APP"], self.env["AGYP_CLI"]
        self.assertEqual(self.cli("app").stdout.strip(), "signed out")
        self.assertEqual(self.cli("login", "a").stdout.strip(), "signed out")
        self.cli("config", "--app", self.home / "missing", ok=False)
        self.cli("doctor")


if __name__ == "__main__":
    unittest.main()
