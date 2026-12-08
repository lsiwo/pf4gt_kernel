# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("power",Path(__file__).resolve().parents[1]/"audit_power_domains.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
class Tests(unittest.TestCase):
    def setUp(self):
        self.lock=json.loads(m.LOCK.read_text())
        self.snapshot={"device":"ingres","cpu_policies":[{"related_cpus":c,"available_khz":[300000,1000000]} for c in ([0,1,2,3],[4,5,6],[7])],"gpu_available_hz":self.lock["gpu_frequency_sets_hz"][0][:]}
    def test_exact(self):
        r=m.compare(self.snapshot,self.lock)
        self.assertEqual(r["gpu_status"],"exact_base_set")
        self.assertFalse(r["hardware_write_allowed"])
    def test_nine_levels(self):
        self.snapshot["gpu_available_hz"]=self.lock["gpu_frequency_sets_hz"][1]
        self.assertEqual(m.compare(self.snapshot,self.lock)["matching_base_level_counts"],[9])
    def test_subset(self):
        self.snapshot["gpu_available_hz"]=[350000000,640000000]
        self.assertEqual(m.compare(self.snapshot,self.lock)["gpu_status"],"subset_of_base_set")
    def test_other(self):
        self.snapshot["gpu_available_hz"]=[999000000]
        self.assertEqual(m.compare(self.snapshot,self.lock)["gpu_status"],"different_from_base_sets")
    def test_overlap(self):
        self.snapshot["cpu_policies"][2]["related_cpus"]=[0]
        with self.assertRaisesRegex(ValueError,"membership"): m.compare(self.snapshot,self.lock)
    def test_wrong_device(self):
        self.snapshot["device"]="other"
        with self.assertRaisesRegex(ValueError,"device"): m.compare(self.snapshot,self.lock)
    def test_bad_units(self):
        self.snapshot["cpu_policies"][0]["available_khz"]=[300000000]
        with self.assertRaisesRegex(ValueError,"unit"): m.compare(self.snapshot,self.lock)
if __name__=="__main__": unittest.main()
