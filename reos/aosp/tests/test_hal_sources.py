# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
spec=importlib.util.spec_from_file_location("hal",Path(__file__).resolve().parents[1]/"hal_sources.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
class Tests(unittest.TestCase):
    def setUp(self): self.lock=json.loads(m.LOCK.read_text())
    def test_manifest(self):
        r=ET.fromstring(m.manifest(self.lock))
        self.assertEqual(len(r.findall("project")),19)
        self.assertEqual(len(r.findall("project/linkfile")),1)
    def test_floating(self):
        self.lock["projects"][0]["revision"]="main"
        with self.assertRaisesRegex(ValueError,"unpinned"): m.manifest(self.lock)
    def test_duplicate(self):
        self.lock["projects"][0]["path"]=self.lock["projects"][1]["path"]
        with self.assertRaisesRegex(ValueError,"path"): m.manifest(self.lock)
    def test_traversal(self):
        self.lock["projects"][0]["path"]="hardware/../vendor"
        with self.assertRaisesRegex(ValueError,"path"): m.manifest(self.lock)
    def test_link(self):
        self.lock["link"]["dest"]="hardware/other/Android.bp"
        with self.assertRaisesRegex(ValueError,"link"): m.manifest(self.lock)
    def test_overlap(self):
        self.lock["projects"][0]["path"]="hardware/qcom-caf/sm8450"
        with self.assertRaisesRegex(ValueError,"overlapping"): m.manifest(self.lock)
if __name__=="__main__": unittest.main()
