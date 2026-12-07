# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import unittest

spec=importlib.util.spec_from_file_location("battery",Path(__file__).with_name("analyze-battery-telemetry.py"))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def raw(rows):
    return (",".join(m.FIELDS)+"\n"+"\n".join(",".join(map(str,row)) for row in rows)+"\n").encode()

class Tests(unittest.TestCase):
    def setUp(self):
        self.rows=[(0,"skin",37,33,-1000000,4000000,"Discharging"),
                   (10,"skin",38,34,-500000,4000000,"Discharging"),
                   (15,"skin",39,35,-500000,4000000,"Discharging")]
    def test_trapezoid(self):
        r=m.analyze(raw(self.rows),-1)
        self.assertAlmostEqual(r["estimated_energy_j"],40)
        self.assertAlmostEqual(r["estimated_mean_power_w"],40/15)
        self.assertAlmostEqual(r["estimated_energy_wh"],40/3600)
        self.assertEqual(r["internal_skin_peak_c"],39)
        self.assertFalse(r["release_ready"])
    def test_positive_convention(self):
        rows=[(*r[:4],-r[4],*r[5:]) for r in self.rows]
        self.assertAlmostEqual(m.analyze(raw(rows),1)["estimated_energy_j"],40)
    def test_wrong_sign(self):
        with self.assertRaises(ValueError): m.analyze(raw(self.rows),1)
    def test_charging(self):
        self.rows[1]=(*self.rows[1][:-1],"Charging")
        with self.assertRaises(ValueError): m.analyze(raw(self.rows),-1)
    def test_gap(self):
        with self.assertRaises(ValueError): m.analyze(raw(self.rows),-1,9)
    def test_order(self):
        with self.assertRaises(ValueError): m.analyze(raw(list(reversed(self.rows))),-1)
    def test_zone_changed(self):
        self.rows[1]=(10,"battery",*self.rows[1][2:])
        with self.assertRaises(ValueError): m.analyze(raw(self.rows),-1)
    def test_nonfinite(self):
        self.rows[0]=(*self.rows[0][:4],"nan",*self.rows[0][5:])
        with self.assertRaises(ValueError): m.analyze(raw(self.rows),-1)
    def test_partial_duration(self):
        rows=[(r[0]+30,*r[1:]) for r in self.rows]
        x=m.analyze(raw(rows),-1)
        self.assertEqual(x["observed_start_s"],30)
        self.assertEqual(x["observed_duration_s"],15)
    def test_bad_units(self):
        self.rows[0]=(*self.rows[0][:5],400000000,*self.rows[0][6:])
        with self.assertRaises(ValueError): m.analyze(raw(self.rows),-1)

if __name__=="__main__":
    unittest.main()
