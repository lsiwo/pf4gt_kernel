import importlib.util
from pathlib import Path
import unittest

root = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("probe", root / "reos/probe_ingres.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def fake(device="ingres", abi="arm64-v8a"):
    values = {"device":device, "vendor_device":"", "abi":abi,
              "memory":"MemTotal:       11000000 kB\nMemFree: 5 kB",
              "ntsync":"present", "selinux":"Enforcing"}
    reverse = {tuple(v):k for k,v in m.PROBES.items()}
    def probe(args):
        val = values.get(reverse[tuple(args)])
        return {"status":"observed","value":val} if val else {"status":"unavailable"}
    return probe

class Tests(unittest.TestCase):
    def test_baseline(self):
        r=m.collect(fake())
        self.assertEqual(r["memory"]["value"],11000000)
        self.assertEqual(r["ntsync"]["value"],"present")
        self.assertEqual(m.report(r)["verified_capabilities"],[])
    def test_wrong_device(self):
        with self.assertRaises(ValueError): m.collect(fake(device="other"))
    def test_wrong_abi(self):
        with self.assertRaises(ValueError): m.collect(fake(abi="x86_64"))
    def test_unavailable_not_false(self):
        self.assertEqual(m.collect(fake())["gpu_driver"],{"status":"unavailable"})
    def test_digest(self):
        r=m.collect(fake())
        self.assertEqual(m.report(r)["observations_sha256"],m.report(r)["observations_sha256"])
        r["ntsync"]["value"]="not_observed"
        self.assertNotEqual(m.report(r)["observations_sha256"],m.report(m.collect(fake()))["observations_sha256"])

if __name__=="__main__":
    unittest.main()
