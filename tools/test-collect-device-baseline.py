# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location(
    "baseline", Path(__file__).with_name("collect-device-baseline.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

IDENTITY = {
    "device": "ingres", "vendor_device": "ingres", "abi": "arm64-v8a",
    "android": "14", "sdk": "34", "rom_fingerprint": "test/ingres/ingres:14/build/test:user/release-keys",
    "vendor_fingerprint": "vendor/ingres:14/build/test:user/release-keys",
    "kernel_release": "5.10-test",
}
OUTPUT = b"device=ingres vendor=ingres\n5.10-test\n/sys/devices/system/cpu/cpufreq/policy0/scaling_governor: schedutil\n"


class Tests(unittest.TestCase):
    def setUp(self):
        self.seen = []
        self.runner = self.fake_runner
        self.reader = lambda: IDENTITY.copy()

    def fake_runner(self, args, **kwargs):
        self.seen.append((args, kwargs))
        return subprocess.CompletedProcess(args, 0, OUTPUT, b"")

    def test_pinned_transport_and_read_only_stdin(self):
        r = m.collect("17", self.reader, self.runner, "read-only script")
        args, kwargs = self.seen[0]
        self.assertEqual(args, ["adb", "-t", "17", "shell", "sh", "-s"])
        self.assertEqual(kwargs["input"], b"read-only script")
        self.assertTrue(kwargs["capture_output"])
        self.assertEqual(r["baseline_text"], OUTPUT.decode())
        self.assertFalse(r["release_ready"])
        self.assertEqual(r["baseline_sha256"], m.hashlib.sha256(OUTPUT).hexdigest())

    def test_wrong_device_rejected_before_command(self):
        with self.assertRaises(ValueError):
            m.collect("17", lambda: {"device": "other", "vendor_device": "other"},
                      self.runner, "script")
        self.assertEqual(self.seen, [])

    def test_script_identity_must_confirm_ingres(self):
        bad = b"device=other vendor=other\n5.10-test\n"
        self.runner = lambda *a, **k: subprocess.CompletedProcess([], 0, bad, b"")
        with self.assertRaises(ValueError):
            m.collect("17", self.reader, self.runner, "script")

    def test_failed_remote_command(self):
        self.runner = lambda *a, **k: subprocess.CompletedProcess([], 1, b"", b"denied")
        with self.assertRaises(ValueError):
            m.collect("17", self.reader, self.runner, "script")

    def test_empty_or_oversized_output(self):
        self.runner = lambda *a, **k: subprocess.CompletedProcess([], 0, b"", b"")
        with self.assertRaises(ValueError):
            m.collect("17", self.reader, self.runner, "script")
        with patch.object(m, "MAX_OUTPUT", 4):
            self.runner = lambda *a, **k: subprocess.CompletedProcess([], 0, OUTPUT, b"")
            with self.assertRaises(ValueError):
                m.collect("17", self.reader, self.runner, "script")

    def test_identity_change_rejected(self):
        states = iter([IDENTITY.copy(), {**IDENTITY, "kernel_release": "5.10-changed"}])
        with self.assertRaises(ValueError):
            m.collect("17", lambda: next(states), self.runner, "script")

    def test_fingerprint_warning_is_preserved(self):
        changed = {**IDENTITY, "android": "17"}
        r = m.collect("17", lambda: changed.copy(), self.runner, "script")
        self.assertEqual(r["identity_warnings"][0]["reason"], "system_release_mismatch")


if __name__ == "__main__":
    unittest.main()
