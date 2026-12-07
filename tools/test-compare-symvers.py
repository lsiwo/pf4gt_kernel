# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location("diff",Path(__file__).with_name("compare-symvers.py"))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

BASE=b"0x12345678\tmodule_layout\tvmlinux\tEXPORT_SYMBOL\t\n"
FOO=b"0xabcdef01\tfoo\tdrivers/test\tEXPORT_SYMBOL_GPL\tTEST\n"
BAR=b"0x12345678\tbar\tvmlinux\tEXPORT_SYMBOL\t\n"

class Tests(unittest.TestCase):
    def test_equal_reordered(self):
        r=m.compare(BASE+FOO,FOO+BASE)
        self.assertTrue(r["baseline_exports_preserved"])
        self.assertEqual(r["unchanged_count"],2)
        self.assertNotEqual(r["baseline_sha256"],r["candidate_sha256"])
        self.assertFalse(r["release_ready"])
    def test_added(self):
        r=m.compare(BASE,BASE+BAR)
        self.assertTrue(r["baseline_exports_preserved"])
        self.assertEqual(r["added"],["bar"])
    def test_removed(self):
        r=m.compare(BASE+FOO,BASE)
        self.assertEqual(r["removed"],["foo"])
        self.assertFalse(r["baseline_exports_preserved"])
    def test_all_fields_changed(self):
        r=m.compare(BASE+FOO,BASE+b"0x11111111\tfoo\tvmlinux\tEXPORT_SYMBOL\tOTHER\n")
        self.assertEqual(r["changed_field_counts"],dict.fromkeys(m.FIELDS,1))
        self.assertEqual(r["changed"][0]["symbol"],"foo")
        self.assertFalse(r["baseline_exports_preserved"])
    def test_case_crc(self):
        self.assertTrue(m.compare(BASE+FOO,BASE+FOO.replace(b"abcdef",b"ABCDEF"))["baseline_exports_preserved"])
    def test_duplicate(self):
        with self.assertRaises(ValueError): m.parse(BASE+FOO+FOO)
    def test_missing_layout(self):
        with self.assertRaises(ValueError): m.parse(FOO)
    def test_invalid_export(self):
        for bad in (b"bad\n",FOO.replace(b"0xabcdef01",b"0x1"),FOO.replace(b"EXPORT_SYMBOL_GPL",b"(unknown)")):
            with self.assertRaises(ValueError): m.parse(BASE+bad)
    def test_legacy_export_types(self):
        for kind in (b"EXPORT_UNUSED_SYMBOL",b"EXPORT_UNUSED_SYMBOL_GPL",b"EXPORT_SYMBOL_GPL_FUTURE"):
            self.assertIn("foo",m.parse(BASE+FOO.replace(b"EXPORT_SYMBOL_GPL",kind)))

if __name__=="__main__":
    unittest.main()
