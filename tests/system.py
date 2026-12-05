"""End-to-end checks using an isolated home, real processes and a synthetic agy."""
import concurrent.futures
import json
import os
from pathlib import Path
import selectors
import shutil
import signal
import socket
import stat
import subprocess
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
MOCK = """#!/bin/sh
case "$1" in
    --version) echo 1.5.25 ;;
    --help) echo '  models    List available models' >&2; echo '  usage    Show quota usage' >&2 ;;
    models) printf 'gemini-demo   Gemini Demo (High)\\nfuture-model  Future Model\\n' ;;
    usage) echo 'Test quota report' ;;
    *) echo unexpected-command >> "$HOME/rejected"; exit 2 ;;
esac
"""


class Companion(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.release = tempfile.TemporaryDirectory()
        cls.bundle = Path(cls.release.name)
        for f in ("install.sh", "uninstall.sh", "scripts", "systemd", "packaging", "assets"):
            src = ROOT / f
            if src.is_dir():
                shutil.copytree(src, cls.bundle / f)
            else:
                shutil.copy2(src, cls.bundle / f)
        bins = cls.bundle / "binaries"
        bins.mkdir()
        target = Path(os.environ.get("CARGO_TARGET_DIR", ROOT / "target")) / "release"
        for name, parent in (("agy-proxyd", target), ("agy-proxy", target), ("agy-proxy-dashboard", ROOT / "build")):
            shutil.copy2(parent / name, bins / name)

    @classmethod
    def tearDownClass(cls):
        cls.release.cleanup()

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        self.runtime = self.home / "run"
        self.runtime.mkdir(mode=0o700)
        self.env = dict(os.environ, HOME=str(self.home), XDG_RUNTIME_DIR=str(self.runtime),
                        XDG_CONFIG_HOME=str(self.home / "config"), XDG_DATA_HOME=str(self.home / "share"),
                        XDG_STATE_HOME=str(self.home / "state"), QT_QPA_PLATFORM=os.getenv("AGY_TEST_PLATFORM","offscreen"),
                        DBUS_SESSION_BUS_ADDRESS="unix:path=/nonexistent-agy-test-bus")
        self.bindir = self.home / ".local/bin"
        self.install()
        agy = self.bindir / "agy"
        agy.write_text(MOCK)
        agy.chmod(0o700)
        self.proc = None
        self.addCleanup(self.stop)
        self.sock = self.runtime / "agy-proxy/control.sock"
        self.state = self.home / "state/agy-proxy/state.json"

    def cmd(self, *args, ok=True, **kwargs):
        p = subprocess.run(args, env=self.env, text=True, capture_output=True, timeout=30, **kwargs)
        if ok:
            self.assertEqual(p.returncode, 0, p.stderr + p.stdout)
        return p

    def install(self):
        self.cmd(self.bundle / "install.sh", "--no-start")

    def cli(self, *args, **kwargs):
        return self.cmd(self.bindir / "agy-proxy", *args, **kwargs)

    def start(self):
        self.proc = subprocess.Popen([self.bindir / "agy-proxyd"], env=self.env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
        for _ in range(120):
            if self.proc.poll() is not None:
                self.fail(self.proc.stderr.read().decode())
            if self.sock.exists() and self.cli("status", ok=False).returncode == 0:
                return
            time.sleep(.025)
        self.fail("daemon readiness timed out")

    def stop(self):
        if self.proc is not None:
            self.proc.terminate()
            self.proc.wait(timeout=5)
            self.proc.stderr.close()
            self.proc = None

    def observe(self, fraction=.25, **extra):
        payload = dict(product="antigravity", email="demo@example.invalid", plan_tier="Example",
                       model={"id": "gemini-demo", "display_name": "Gemini Demo", "effort": "high"},
                       quota={"demo-weekly": {"remaining_fraction": fraction}},
                       transcript_path="/PRIVATE_FIXTURE", token="PRIVATE_FIXTURE")
        payload.update(extra)
        return self.cli("statusline", input=json.dumps(payload))

    def test_install_uninstall_and_desktop_entry(self):
        self.install()
        for s in ("bash", "zsh", "fish"):
            self.assertIn("agy-proxy", self.cli("completions", s).stdout)
        entry = self.home / "share/applications/io.github.PLASMA_FR.AgyProxy.desktop"
        if shutil.which("desktop-file-validate"):
            self.cmd("desktop-file-validate", entry)
        self.start()
        self.cli("accounts", "add", "demo@example.invalid")
        self.stop()
        keep = self.home / "project"
        keep.write_text("keep")
        self.cmd(self.bundle / "uninstall.sh")
        self.assertTrue(self.state.exists())
        self.assertFalse(entry.exists())
        self.assertFalse((self.bindir / "agy-proxy").exists())
        self.cmd(self.bundle / "uninstall.sh", "--purge")
        self.assertFalse(self.state.exists())
        self.assertEqual(keep.read_text(), "keep")
        self.assertTrue((self.bindir / "agy").exists())

    def test_lifecycle_ipc_and_recovery(self):
        self.start()
        self.assertEqual(stat.S_IMODE(self.sock.stat().st_mode), 0o600)
        other = self.cmd(self.bindir / "agy-proxyd", ok=False)
        self.assertNotEqual(other.returncode, 0)
        alternate = dict(self.env, XDG_STATE_HOME=str(self.home / "alternate-state"))
        p = subprocess.run([self.bindir / "agy-proxyd"], env=alternate, capture_output=True, timeout=3)
        self.assertNotEqual(p.returncode, 0)
        self.cli("status")
        with socket.socket(socket.AF_UNIX) as client:
            client.connect(str(self.sock))
            client.sendall(b'{"op":"rotate"}\n')
            self.assertFalse(json.loads(client.recv(1024))["ok"])
        self.cli("accounts", "add", "demo@example.invalid")
        self.observe(0)
        self.assertIn("Quota exhausted", self.cli("logs").stdout)
        self.assertNotIn("PRIVATE_FIXTURE", self.state.read_text())
        self.proc.kill()
        self.stop()
        self.start()
        self.assertIn("demo@example.invalid", self.cli("accounts", "list").stdout)
        self.observe(.25)
        self.assertIn("Quota replenished", self.cli("logs").stdout)
        self.proc.send_signal(signal.SIGHUP)
        self.cli("config", "set", "history", "false")
        self.assertEqual(self.cli("logs").stdout, "")
        self.assertNotEqual(self.cli("config", "set", "failover", "true", ok=False).returncode, 0)
        self.stop()
        self.assertFalse(self.sock.exists())
        self.assertFalse(json.loads(self.cli("snapshot", "--cached").stdout)["online"])
        self.assertFalse((self.home / "rejected").exists())

    def test_registration_concurrency_and_account_boundaries(self):
        self.start()
        with concurrent.futures.ThreadPoolExecutor(6) as pool:
            results = list(pool.map(lambda _: self.cli("accounts", "add", "demo@example.invalid", ok=False).returncode, range(8)))
        self.assertEqual(results.count(0), 1)
        self.observe()
        self.observe(email="other@example.invalid")
        s = json.loads(self.cli("snapshot").stdout)["state"]
        self.assertIsNone(s["last_identity"])
        self.assertEqual(list(s["accounts"]), ["demo@example.invalid"])
        self.assertNotIn("other@example.invalid", self.state.read_text())
        self.cli("accounts", "remove", "demo@example.invalid")
        self.assertNotIn("demo@example.invalid", self.state.read_text())

    def test_drift_and_unavailable_runtime(self):
        rows = json.loads(self.cli("models", "list", "--json").stdout)
        self.assertEqual(rows[1]["id"], "future-model")
        self.assertIn("Test quota report", self.cli("quota", "--native").stdout)
        self.assertNotEqual(self.cli("quota", "demo@example.invalid", "--native", ok=False).returncode, 0)
        agy = self.bindir / "agy"
        agy.write_text(MOCK.replace("  models    List available models", "  other    Different interface"))
        self.assertNotEqual(self.cli("models", "list", ok=False).returncode, 0)
        agy.chmod(0o777)
        self.assertFalse(json.loads(self.cli("doctor").stdout)["cli"]["installed"])
        self.assertFalse((self.home / "rejected").exists())

    def test_permissions_and_corrupt_state(self):
        self.start()
        self.sock.chmod(0o666)
        self.assertNotEqual(self.cli("status", ok=False).returncode, 0)
        self.sock.chmod(0o600)
        self.cli("accounts", "add", "demo@example.invalid")
        self.stop()
        self.state.write_text("damaged")
        p = self.cmd(self.bindir / "agy-proxyd", ok=False)
        self.assertNotEqual(p.returncode, 0)
        self.assertEqual(self.state.read_text(), "damaged")
        self.runtime.chmod(0o755)
        self.assertFalse(json.loads(self.cli("doctor").stdout)["private_runtime_directory"])

    def test_fast_forward_update_and_local_edits(self):
        source = self.home / "source"
        shutil.copytree(self.bundle, source)
        shutil.copy2(ROOT / "update.sh", source / "update.sh")
        def git(*args):
            return self.cmd("git", "-C", source, *args)
        git("init", "-b", "main")
        git("config", "user.name", "Fixture")
        git("config", "user.email", "fixture@example.invalid")
        git("add", ".")
        git("commit", "-m", "fixture")
        checkout = self.home / "checkout"
        self.cmd("git", "clone", source, checkout)
        (source / "revision").write_text("updated")
        git("add", "revision")
        git("commit", "-m", "update fixture")
        self.cmd(checkout / "update.sh", "--no-start")
        self.assertEqual((checkout / "revision").read_text(), "updated")
        (checkout / "revision").write_text("preserve edit")
        self.assertNotEqual(self.cmd(checkout / "update.sh", "--no-start", ok=False).returncode, 0)
        self.assertEqual((checkout / "revision").read_text(), "preserve edit")

    @unittest.skipUnless(shutil.which("dbus-daemon") and Path("/usr/bin/python3").is_file()
                         and subprocess.run(["/usr/bin/python3", "-c", "from gi.repository import Gio"],
                                            capture_output=True).returncode == 0, "requires a GLib D-Bus test host")
    def test_quota_notifications(self):
        bus = subprocess.Popen(["dbus-daemon", "--session", "--nofork", "--print-address=1"],
                               stdout=subprocess.PIPE, text=True)
        try:
            self.env["DBUS_SESSION_BUS_ADDRESS"] = bus.stdout.readline().strip()
            output = self.home / "notifications"
            host = subprocess.Popen(["/usr/bin/python3", ROOT / "tests/notification_host.py", output],
                                    env=self.env, stdout=subprocess.PIPE, text=True)
            try:
                with selectors.DefaultSelector() as sel:
                    sel.register(host.stdout, selectors.EVENT_READ)
                    self.assertTrue(sel.select(5))
                    self.assertEqual(host.stdout.readline().strip(), "ready")
                self.start()
                self.cli("accounts", "add", "demo@example.invalid")
                self.observe(0, quota={"test": {"remaining_fraction": 0, "reset_in_seconds": 0}})
                self.stop()
                self.start()
                self.observe(.25, quota={"test": {"remaining_fraction": .25}})
                for _ in range(100):
                    if output.exists() and len(output.read_text().splitlines()) >= 2:
                        break
                    time.sleep(.03)
                messages = output.read_text()
                self.assertIn("reset time has arrived", messages)
                self.assertIn("quota available again", messages)
            finally:
                self.stop()
                host.terminate()
                host.wait(timeout=3)
                host.stdout.close()
        finally:
            bus.terminate()
            bus.wait(timeout=3)
            bus.stdout.close()

    def test_dashboard(self):
        self.start()
        self.cli("accounts", "add", "demo@example.invalid", "--label", "Demo workspace")
        self.observe()
        helper = self.bindir / "dashboard-test"
        shutil.copy2(ROOT / "build/dashboard-test", helper)
        screenshot = os.getenv("AGY_TEST_SCREENSHOT")
        self.cmd(helper, *([screenshot] if screenshot else []))
        gui = subprocess.Popen([self.bindir / "agy-proxy", "dashboard"], env=self.env, stderr=subprocess.PIPE)
        try:
            time.sleep(.3)
            if gui.poll() is not None:
                self.fail(f"Dashboard exited {gui.returncode}: " + gui.stderr.read().decode())
        finally:
            gui.terminate()
            gui.wait(timeout=3)
            gui.stderr.close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
