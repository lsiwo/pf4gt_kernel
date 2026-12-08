# SPDX-License-Identifier: Apache-2.0
import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("stage",ROOT/"stage.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def setUp(self):
        self.lock=json.loads(m.LOCK.read_text())
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root=Path(t.name)
        for f in ("build/envsetup.sh",".repo/manifest.xml"):
            path=self.root/f
            path.parent.mkdir(parents=True,exist_ok=True)
            path.touch()

    def test_pinned_donors(self):
        projects=ET.fromstring(m.manifest(self.lock)).findall("project")
        self.assertEqual(len(projects),3)
        self.assertTrue(all(len(p.attrib["revision"])==40 for p in projects))
        self.assertEqual(projects[-1].attrib["path"],"kernel/xiaomi/sm8450")

    def test_floating_revision(self):
        self.lock["donors"][0]["revision"]="main"
        with self.assertRaisesRegex(ValueError,"unpinned"): m.manifest(self.lock)

    def test_duplicate_path(self):
        self.lock["donors"].append(copy.deepcopy(self.lock["donors"][0]))
        with self.assertRaisesRegex(ValueError,"duplicate"): m.manifest(self.lock)

    def test_patch_hash(self):
        self.assertEqual(m.sha(m.PATCH.read_bytes()),self.lock["kernel"]["patch_sha256"])

    def test_copy_and_refuse_overwrite(self):
        inv=m.write_overlay(self.root,ROOT/"overlay")
        self.assertEqual(inv,m.inventory(self.root/"vendor/lsiwo/reos"))
        with self.assertRaisesRegex(ValueError,"overwrite"): m.write_overlay(self.root,ROOT/"overlay")

    def test_refuse_symlink(self):
        (self.root/"vendor").symlink_to(self.root/"elsewhere")
        with self.assertRaisesRegex(ValueError,"symlink"): m.write_overlay(self.root,ROOT/"overlay")

    def test_wrong_root(self):
        (self.root/"build/envsetup.sh").unlink()
        with self.assertRaisesRegex(ValueError,"initialized"): m.write_overlay(self.root,ROOT/"overlay")

if __name__=="__main__": unittest.main()
