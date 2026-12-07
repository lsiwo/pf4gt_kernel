import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("layout", Path(__file__).with_name("prepare-612-layout.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        (self.root/"build").mkdir()
        for name in m.MARKERS:
            p = self.root/m.BSP/name
            p.parent.mkdir(parents=True, exist_ok=True)
            p.touch()
    def test_plan_and_apply(self):
        self.assertEqual([x["status"] for x in m.plan(self.root)], ["create"]*3)
        with patch.object(m, "verify_bsp"):
            self.assertEqual([x["status"] for x in m.apply(self.root)], ["match"]*3)
            self.assertEqual([x["status"] for x in m.apply(self.root)], ["match"]*3)
        self.assertTrue((self.root/"soc-repo").is_symlink())
    def test_conflict(self):
        (self.root/"build/qcom_build_extensions").mkdir()
        with patch.object(m, "verify_bsp"), self.assertRaises(ValueError):
            m.apply(self.root)
        self.assertFalse((self.root/"soc-repo").exists())
    def test_wrong_link(self):
        (self.root/"soc-repo").symlink_to(self.root/"missing")
        self.assertEqual(m.plan(self.root)[0]["status"],"conflict")
    def test_missing_source(self):
        (self.root/m.BSP/"kleaf-scripts/msm_kernel_extensions.bzl").unlink()
        self.assertEqual(m.plan(self.root)[2]["status"],"source_missing")
    def test_outside_parent(self):
        (self.root/"build").rmdir()
        with tempfile.TemporaryDirectory() as external:
            (self.root/"build").symlink_to(external, target_is_directory=True)
            with self.assertRaises(ValueError): m.plan(self.root)

if __name__ == "__main__":
    unittest.main()
