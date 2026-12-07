# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("preflight", Path(__file__).with_name("preflight-r1.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Tests(unittest.TestCase):
    def setUp(self):
        self.package = {"paired_package_verified": True, "release_ready": False}
        self.boot = {"header_version": 4, "release_ready": False}
        self.modules = {"all_observed_files_screened": True, "release_ready": False,
                        "loaded_name_coverage": {"all_loaded_names_screened": True}}

    def result(self):
        return m.summarize(self.package, self.boot, self.modules)

    def test_pass_is_not_release(self):
        r = self.result()
        self.assertTrue(r["local_screen_passed"])
        self.assertFalse(r["release_ready"])

    def test_package_failure(self):
        self.package["paired_package_verified"] = False
        self.assertFalse(self.result()["local_screen_passed"])

    def test_module_failure(self):
        self.modules["all_observed_files_screened"] = False
        self.assertFalse(self.result()["local_screen_passed"])

    def test_unavailable_loaded_names(self):
        self.modules["loaded_name_coverage"] = {}
        self.assertFalse(self.result()["local_screen_passed"])

    def test_unsupported_boot(self):
        self.boot["header_version"] = 2
        self.assertFalse(self.result()["local_screen_passed"])

    def test_false_release_claim(self):
        self.boot["release_ready"] = True
        with self.assertRaises(ValueError):
            self.result()

    def test_json_shape(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "report.json"
            path.write_text("[]")
            with self.assertRaises(ValueError):
                m.read_json(path)


if __name__ == "__main__":
    unittest.main()
