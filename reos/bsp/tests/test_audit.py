# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
from pathlib import Path
import unittest

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("audit_bsp",ROOT/"audit.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def setUp(self):
        self.lock=json.loads(m.LOCK.read_text())
        self.files={(s["id"],f):b"" for s in self.lock["sources"] for f in s["files"]}
        for r in self.lock["requirements"]:
            k=(r["source"],r["file"])
            self.files[k]+=("\n".join(r["tokens"])+"\n").encode()
    def test_complete_references_are_not_a_port(self):
        r=m.audit(self.lock,self.files)
        self.assertTrue(r["all_expected_references_observed"])
        self.assertFalse(r["build_ready"])
        self.assertFalse(any(x["ported"] for x in r["requirements"]))
    def test_missing_reference(self):
        self.files[("device","device.mk")]=b""
        self.assertFalse(m.audit(self.lock,self.files)["all_expected_references_observed"])
    def test_comments_do_not_count(self):
        k=("device","device.mk")
        self.files[k]=b"# "+self.files[k].replace(b"\n",b"\n# ")
        self.assertFalse(m.audit(self.lock,self.files)["all_expected_references_observed"])
    def test_missing_file(self):
        del self.files[("device","device.mk")]
        with self.assertRaisesRegex(ValueError,"missing required"):
            m.audit(self.lock,self.files)
    def test_reference_lines(self):
        r=m.audit(self.lock,self.files)
        self.assertTrue(any(x["kind"]=="lineage" and x["line"]>0 for f in r["files"] for x in f["references"]))

if __name__=="__main__": unittest.main()
