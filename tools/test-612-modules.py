#!/usr/bin/env python3
import importlib.util
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("audit", Path(__file__).with_name("audit-612-modules.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def row(file, deps=(), release="6.12.81-test", sha="a"):
    return dict(file=file, depends=list(deps), vermagic=release+" SMP preempt mod_unload", sha256=sha)

class Tests(unittest.TestCase):
    def setUp(self):
        self.expected = {"first_stage":["a.ko"],"second_stage":["b.ko"],"vendor_dlkm":["c.ko"],"boot_deps":["d.ko"]}
        self.early = {"a":row("a.ko", ["d"]),"d":row("d.ko")}
        self.full = {**self.early,"b":row("b.ko", ["a"]),"c":row("c.ko",["base"])}
    def run_audit(self):
        return m.audit(self.expected,self.early,self.full,{"base"},"6.12.81-test")
    def test_pass(self):
        self.assertTrue(self.run_audit()["ok"])
    def test_missing_early_dep(self):
        del self.early["d"]
        self.assertIn("early:a: dependency d absent",self.run_audit()["errors"])
    def test_wrong_release(self):
        self.full["c"]=row("c.ko",release="5.10")
        self.assertIn("full:c: kernel release mismatch",self.run_audit()["errors"])
    def test_differing_copy(self):
        self.full["a"]=row("a.ko",sha="b")
        self.assertIn("a: early/full copies differ",self.run_audit()["errors"])
    def test_missing_vendor(self):
        del self.full["c"]
        self.assertIn("vendor_dlkm: missing packaged c.ko",self.run_audit()["errors"])
    def test_packaged_builtin(self):
        self.full["base"]=row("base.ko")
        self.assertIn("full:base: packaged and built-in",self.run_audit()["errors"])
    def test_duplicate_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for name in ("a.ko","b.ko"): (root/name).touch()
            def query(path,key): return "same" if key=="name" else ""
            with self.assertRaises(ValueError): m.inventory(root,query)
    def test_list_overlap_allowed(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for stage in m.STAGES: (root/f"modules.list.{stage}.612").write_text("# comment\na.ko\n")
            self.assertEqual(m.lists(root)["first_stage"],["a.ko"])

if __name__=="__main__":
    unittest.main()
