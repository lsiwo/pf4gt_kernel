# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("audit",Path(__file__).with_name("audit-rom-modules.py"))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
fixture=m.load("test-612-imports").fixture

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.remote="/vendor/lib/modules/foo.ko"
        self.path=self.root/self.remote.lstrip("/")
        self.path.parent.mkdir(parents=True)
        self.raw=fixture([("foo",1,0)],{"module_layout":1,"foo":2})
        self.path.write_bytes(self.raw)
        self.table=b"0x00000001\tmodule_layout\tvmlinux\tEXPORT_SYMBOL\t\n0x00000002\tfoo\tvmlinux\tEXPORT_SYMBOL\t\n"
        self.payload={"identity":{"device":"ingres","abi":"arm64-v8a","rom_fingerprint":"test","kernel_release":"5.10-test"},
                      "module_inventory":{"status":"observed","roots":{p:"visible" for p in m.probe.ROOTS},
                                          "files":[{"path":self.remote,"sha256":m.digest(self.raw)}]}}
        self.report={"schema":1,"device":"ingres","release_ready":False,"evidence":self.payload}
        self.seal()
    def seal(self):
        self.report["evidence_sha256"]=m.digest(json.dumps(self.payload,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode())
    def evaluate(self):
        return m.evaluate(self.report,self.root,self.table)
    def test_pass(self):
        r=self.evaluate()
        self.assertTrue(r["all_observed_files_screened"])
        self.assertEqual(r["hash_matched_files"],1)
        self.assertFalse(r["release_ready"])
    def test_modified_probe(self):
        self.payload["identity"]["kernel_release"]="other"
        with self.assertRaises(ValueError): self.evaluate()
    def test_changed_binary(self):
        self.path.write_bytes(b"other")
        self.assertFalse(self.evaluate()["modules"][0]["hash_matched"])
    def test_missing_binary(self):
        self.path.unlink()
        self.assertFalse(self.evaluate()["all_observed_files_screened"])
    def test_crc_difference(self):
        self.table=self.table.replace(b"0x00000002",b"0x00000003")
        r=self.evaluate()
        self.assertTrue(r["modules"][0]["hash_matched"])
        self.assertFalse(r["all_observed_files_screened"])
        self.assertEqual(r["modules"][0]["errors"][0]["reason"],"crc_mismatch")
    def test_unsafe_path(self):
        self.payload["module_inventory"]["files"][0]["path"]="/data/foo.ko"
        self.seal()
        with self.assertRaises(ValueError): self.evaluate()
    def test_symlink(self):
        self.path.unlink()
        target=self.root/"other"
        target.write_bytes(self.raw)
        self.path.symlink_to(target)
        self.assertFalse(self.evaluate()["all_observed_files_screened"])
    def test_compressed_rejected(self):
        compressed=self.path.with_suffix(".ko.zst")
        compressed.write_bytes(self.raw)
        self.payload["module_inventory"]["files"][0]["path"]=self.remote+".zst"
        self.seal()
        r=self.evaluate()
        self.assertTrue(r["modules"][0]["hash_matched"])
        self.assertFalse(r["all_observed_files_screened"])
    def test_unknown_hash(self):
        self.payload["module_inventory"]["files"][0]["sha256"]=None
        self.seal()
        self.assertFalse(self.evaluate()["all_observed_files_screened"])
    def test_legacy_export(self):
        self.table=self.table.replace(b"\tfoo\tvmlinux\tEXPORT_SYMBOL\t",b"\tfoo\tvmlinux\tEXPORT_SYMBOL_GPL_FUTURE\t")
        self.assertTrue(self.evaluate()["all_observed_files_screened"])

if __name__=="__main__":
    unittest.main()
