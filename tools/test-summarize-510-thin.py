# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("summary", Path(__file__).with_name("summarize-510-thin.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Tests(unittest.TestCase):
    def setUp(self):
        self.r = {"lane": "thinlto_research", "release_ready": False, "screen_passed": True,
                  "exports": {"baseline_count": 2, "candidate_count": 3, "unchanged_count": 2,
                              "removed": [], "added": ["new"], "changed": [],
                              "changed_field_counts": {"crc": 0}}}

    def test_legacy(self):
        text = m.summarize(self.r)
        self.assertIn("reported hashes only", text)
        self.assertIn("Added: 1", text)
        self.assertIn("Not release or flash approval", text)

    def test_raw(self):
        self.r["config_bytes_verified"] = True
        self.assertIn("raw bytes verified", m.summarize(self.r))

    def test_failed(self):
        self.r["screen_passed"] = False
        self.assertIn("Screen: FAIL", m.summarize(self.r))

    def test_inconsistent(self):
        self.r["exports"]["candidate_count"] = 4
        with self.assertRaises(ValueError):
            m.summarize(self.r)

    def test_release_claim(self):
        self.r["release_ready"] = True
        with self.assertRaises(ValueError):
            m.summarize(self.r)

    def test_boolean_count(self):
        self.r["exports"]["baseline_count"] = True
        with self.assertRaises(ValueError):
            m.summarize(self.r)


if __name__ == "__main__":
    unittest.main()
