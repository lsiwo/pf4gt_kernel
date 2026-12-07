# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("audit", Path(__file__).with_name("audit-rom-modules.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def row(name="foo", path="/vendor/lib/modules/foo.ko", digest="a"*64, errors=None):
    return {"path": path, "modinfo": {"name": name}, "hash_matched": True,
            "decoded_sha256": digest, "errors": [] if errors is None else errors}


class Tests(unittest.TestCase):
    def cover(self, rows, names=None):
        return m.loaded_coverage({"status": "observed", "names": ["foo"] if names is None else names}, rows)

    def test_exact(self):
        r = self.cover([row()])
        self.assertTrue(r["all_loaded_names_screened"])
        self.assertEqual(r["counts"]["screened_file_match"], 1)

    def test_filename_not_metadata(self):
        r = self.cover([row(name="bar")])
        self.assertEqual(r["counts"]["unmatched"], 1)

    def test_alias(self):
        r = self.cover([row(), row(path="/vendor_dlkm/lib/modules/foo.ko")])
        self.assertTrue(r["all_loaded_names_screened"])
        self.assertEqual(len(r["modules"][0]["paths"]), 2)

    def test_distinct_bytes(self):
        r = self.cover([row(), row(path="/vendor_dlkm/lib/modules/foo.ko", digest="b"*64)])
        self.assertEqual(r["counts"]["ambiguous"], 1)
        self.assertFalse(r["all_loaded_names_screened"])

    def test_failed(self):
        r = self.cover([row(errors=[{"reason":"crc"}])])
        self.assertEqual(r["counts"]["screen_failed"], 1)

    def test_unbound(self):
        r = self.cover([{**row(), "hash_matched": False}])
        self.assertEqual(r["counts"]["unmatched"], 1)

    def test_empty(self):
        self.assertFalse(self.cover([], [])["all_loaded_names_screened"])

    def test_unavailable(self):
        r = m.loaded_coverage({"status":"unavailable","names":[]}, [row()])
        self.assertFalse(r["all_loaded_names_screened"])
        self.assertEqual(r["observation_status"], "unavailable")

    def test_invalid(self):
        for names in (["foo","foo"], ["foo 123"], [None]):
            with self.subTest(names=names), self.assertRaises(ValueError):
                self.cover([], names)


if __name__ == "__main__":
    unittest.main()
