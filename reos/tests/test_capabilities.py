import copy
import importlib.util
import json
from pathlib import Path
import unittest

root = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("registry", root / "reos/capabilities.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def setUp(self):
        self.data = json.loads((root / "reos/platforms/ingres.json").read_text())
    def test_initial(self):
        r = m.readiness(self.data, "preview")
        self.assertFalse(r["ready"])
        self.assertIn("kernel.boot", r["blocked"])
        self.assertNotIn("compute.npu", r["blocked"])
    def test_verified_without_evidence(self):
        self.data["capabilities"][0]["state"] = "verified"
        with self.assertRaises(ValueError): m.readiness(self.data, "foundation")
    def test_dependency(self):
        n = self.data["capabilities"][1]
        n.update(state="verified", evidence=["synthetic"])
        with self.assertRaises(ValueError): m.readiness(self.data, "foundation")
    def test_duplicate(self):
        self.data["capabilities"].append(copy.deepcopy(self.data["capabilities"][0]))
        with self.assertRaises(ValueError): m.readiness(self.data, "foundation")
    def test_cycle(self):
        self.data["capabilities"][0]["requires"] = ["hardware.vendor"]
        with self.assertRaises(ValueError): m.readiness(self.data, "foundation")
    def test_forward(self):
        self.data["capabilities"][0]["requires"] = ["os.shell"]
        with self.assertRaises(ValueError): m.readiness(self.data, "foundation")
    def test_unknown(self):
        self.data["capabilities"][0]["requires"] = ["unknown"]
        with self.assertRaises(ValueError): m.readiness(self.data, "foundation")
    def test_synthetic_complete_foundation(self):
        for n in self.data["capabilities"]:
            if n["stage"] == "foundation":
                n.update(state="verified", evidence=["synthetic fixture only"])
        self.assertTrue(m.readiness(self.data, "foundation")["ready"])
        self.assertFalse(m.readiness(self.data, "preview")["ready"])

if __name__ == "__main__":
    unittest.main()
