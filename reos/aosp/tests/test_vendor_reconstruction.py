# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
spec=importlib.util.spec_from_file_location("vendor",Path(__file__).resolve().parents[1]/"vendor_reconstruction.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
class Tests(unittest.TestCase):
    def test_target_rename(self):
        self.assertEqual(m.expected("# comment\n-vendor/a.so:vendor/b.so;FIX_SONAME|abcd\nsystem/lib/a.so\n"),{"vendor/b.so"})
    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,"duplicate"): m.expected("vendor/a\nvendor/a")
    def test_traversal(self):
        with self.assertRaisesRegex(ValueError,"path"): m.expected("vendor/../bad")
    def test_tree(self):
        a=m.read_tree(("100644 blob "+"a"*40+"\tproprietary/vendor/lib/a.so\0").encode())
        self.assertTrue(m.compare({"vendor/lib/a.so"},a)["paths_match"])
        self.assertFalse(m.compare({"vendor/lib/b.so"},a)["paths_match"])
    def test_manifest(self):
        lock=json.loads(m.LOCK.read_text())
        self.assertEqual(len(ET.fromstring(m.manifest(lock)).findall("project")),2)
    def test_floating(self):
        lock=json.loads(m.LOCK.read_text())
        lock["donors"][0]["revision"]="main"
        with self.assertRaisesRegex(ValueError,"lock"): m.manifest(lock)
if __name__=="__main__": unittest.main()
