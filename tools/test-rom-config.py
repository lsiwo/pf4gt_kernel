# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
import json
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("audit", Path(__file__).with_name("audit-rom-config.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def setUp(self):
        self.ref = json.loads(m.LOCK.read_text())
        self.cfg = self.ref["selected_config"].copy()

    def test_exact(self):
        r = m.compare(self.cfg, self.ref)
        self.assertTrue(r["selected_config_matches"])
        self.assertFalse(r["release_ready"])

    def test_missing(self):
        del self.cfg["CONFIG_MODVERSIONS"]
        r = m.compare(self.cfg, self.ref)
        self.assertFalse(r["selected_config_matches"])
        self.assertEqual(r["differences"][0]["status"], "unobserved")

    def test_builtin_module_difference(self):
        self.cfg["CONFIG_QCOM_KGSL"] = "y"
        self.assertEqual(m.compare(self.cfg, self.ref)["differences"][0]["status"], "different")

    def test_page_size(self):
        self.cfg["CONFIG_ARM64_4K_PAGES"] = "n"
        self.assertFalse(m.compare(self.cfg, self.ref)["selected_config_matches"])

    def test_review_only(self):
        self.cfg["CONFIG_MODULE_SIG"] = "y"
        r = m.compare(self.cfg, self.ref)
        self.assertTrue(r["selected_config_matches"])
        self.assertTrue(any(x["key"] == "CONFIG_MODULE_SIG" and x["status"] == "different" for x in r["review_only"]))

    def test_parse_unset(self):
        self.assertEqual(m.parse_config('CONFIG_ARM64=y\n# CONFIG_MODULE_SIG is not set\n'), {"CONFIG_ARM64":"y","CONFIG_MODULE_SIG":"n"})

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            m.parse_config("CONFIG_ARM64=y\n# CONFIG_ARM64 is not set\n")

    def test_empty(self):
        with self.assertRaises(ValueError):
            m.parse_config("# no configuration")

if __name__ == "__main__":
    unittest.main()
