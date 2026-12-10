# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("mirror",Path(__file__).with_name("mirror-rom-modules.py"))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)/"mirror"
        self.path="/vendor/lib/modules/foo.ko"
        self.raw=b"example module bytes"
        self.ident={"device":"ingres","abi":"arm64-v8a","rom_fingerprint":"test","kernel_release":"5.10-test"}
        self.payload={"identity":self.ident,"module_inventory":{"status":"observed",
            "roots":{p:"visible" for p in m.audit.probe.ROOTS},
            "files":[{"path":self.path,"sha256":m.audit.digest(self.raw)}]}}
        self.report={"schema":1,"device":"ingres","release_ready":False,"evidence":self.payload}
        self.seal()
    def seal(self):
        self.report["evidence_sha256"]=m.audit.digest(json.dumps(self.payload,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode())
    def pull(self,remote,dest):
        self.assertEqual(remote,self.path)
        dest.write_bytes(self.raw)
    def run_mirror(self,fetch=None,identity=None):
        return m.mirror(self.report,self.root,fetch or self.pull,identity or (lambda:self.ident))
    def test_match(self):
        r=self.run_mirror()
        self.assertTrue(r["all_observed_copied"])
        self.assertEqual((self.root/self.path.lstrip("/")).read_bytes(),self.raw)
        self.assertFalse(r["release_ready"])
    def test_nested_module_path(self):
        self.path = "/vendor/lib/modules/subdir/foo.ko"
        self.payload["module_inventory"]["files"][0]["path"] = self.path
        self.seal()
        r = self.run_mirror()
        self.assertTrue(r["all_observed_copied"])
        self.assertEqual((self.root/self.path.lstrip("/")).read_bytes(), self.raw)

    def test_wrong_rom(self):
        with self.assertRaises(ValueError):
            self.run_mirror(identity=lambda:{"device":"other"})
        self.assertFalse(self.root.exists())
    def test_existing_directory(self):
        self.root.mkdir()
        with self.assertRaises(ValueError): self.run_mirror()
    def test_hash_mismatch(self):
        r=self.run_mirror(fetch=lambda remote,dest:dest.write_bytes(b"wrong"))
        self.assertFalse(r["all_observed_copied"])
        self.assertFalse((self.root/self.path.lstrip("/")).exists())
    def test_no_hash(self):
        self.payload["module_inventory"]["files"][0]["sha256"]=None
        self.seal()
        r=self.run_mirror(fetch=lambda *a:self.fail("must not pull unknown digest"))
        self.assertFalse(r["all_observed_copied"])
    def test_invalid_path(self):
        self.payload["module_inventory"]["files"][0]["path"]="/data/foo.ko"
        self.seal()
        with self.assertRaises(ValueError): self.run_mirror()
    def test_failed_pull(self):
        def fail(*args): raise OSError("read denied")
        self.assertFalse(self.run_mirror(fetch=fail)["all_observed_copied"])
    def test_identity_change(self):
        states=iter([self.ident,{"device":"other"}])
        r=self.run_mirror(identity=lambda:next(states))
        self.assertFalse(r["all_observed_copied"])
        self.assertEqual(r["copied_files"],1)
    def test_symlink(self):
        target=Path(self.tmp.name)/"other"
        target.write_bytes(self.raw)
        r=self.run_mirror(fetch=lambda remote,dest:dest.symlink_to(target))
        self.assertFalse(r["all_observed_copied"])

if __name__=="__main__":
    unittest.main()
