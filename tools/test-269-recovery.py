# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("recovery", Path(__file__).with_name("build-269-recovery.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def test_canonical_order(self):
        self.assertEqual(m.canonical(b"CONFIG_X=y\n# CONFIG_Y is not set\n"), m.canonical(b"CONFIG_Y=n\nCONFIG_X=y\n"))
    def test_mismatch(self):
        with self.assertRaises(ValueError):
            m.verify_config(b"CONFIG_X=y\n")
    def test_duplicate(self):
        with self.assertRaises(ValueError):
            m.canonical(b"CONFIG_X=y\nCONFIG_X=n\n")
    def test_single_patch(self):
        self.assertEqual(m.modify("before\n"+m.OLD+"\nafter"), "before\n"+m.NEW+"\nafter")
    def test_bad_context(self):
        for s in ("", m.OLD+m.OLD):
            with self.assertRaises(ValueError):
                m.modify(s)

if __name__ == "__main__":
    unittest.main()
