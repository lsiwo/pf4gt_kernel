#!/usr/bin/env python3
"""Synthetic end-to-end calibration/replay tests."""
import copy
import sys
import unittest
from calibrate_budget import calibrate, CONTEXT_FIELDS
from replay_budget import replay

LIB = sys.argv.pop(1)
def fixture():
    context = {k: "synthetic" for k in CONTEXT_FIELDS}
    context["device"] = "ingres"
    trials = []
    for pid, energy, p99 in ((1, 200, 15000), (2, 100, 16000), (3, 60, 20000)):
        for i in range(4):
            trials.append(dict(run_id=f"{pid}-{i}", profile_id=pid,
                role="train" if i < 3 else "holdout", evidence="synthetic fixture",
                opp=[pid]*5, duration_ms=180000, skin_start_mc=35000,
                skin_peak_mc=38000, p99_us=p99, energy_uj_per_frame=energy, valid=True))
    data = dict(context=context, kind="synthetic",
                margins=dict(p99_us=100, energy_uj=10, skin_mc=500), trials=trials)
    req = dict(context=context, age_ms=100, deadline_us=16667, skin_mc=35000,
               skin_target_mc=40000, opp_min=[0]*5, opp_max=[4]*5,
               current_id=0, switch_margin_uj=0, telemetry_valid=1, vendor_thermal_ok=1)
    return data, req

class Tests(unittest.TestCase):
    def test_select(self):
        d, r = fixture()
        b = calibrate(d)
        self.assertEqual(len(b["profiles"]), 3)
        self.assertEqual(replay(LIB,b,r)["profile_id"], 2)
    def test_holdout(self):
        d,r = fixture()
        d["trials"][7]["skin_peak_mc"] = 39500
        b = calibrate(d)
        self.assertEqual(len(b["rejected"]),1)
        self.assertEqual(replay(LIB,b,r)["profile_id"],1)
    def test_stale(self):
        d,r = fixture()
        r["age_ms"] = 2001
        self.assertEqual(replay(LIB,calibrate(d),r)["status"],"fallback")
    def test_limit(self):
        d,r = fixture()
        r["opp_max"][3]=1
        self.assertEqual(replay(LIB,calibrate(d),r)["profile_id"],1)
    def test_context(self):
        d,r = fixture()
        b = calibrate(d)
        r["context"] = dict(r["context"],rom="different")
        with self.assertRaises(ValueError): replay(LIB,b,r)
    def test_duplicate(self):
        d,r = fixture()
        d["trials"].append(copy.deepcopy(d["trials"][0]))
        with self.assertRaises(ValueError): calibrate(d)
    def test_no_holdout(self):
        d,r = fixture()
        d["trials"] = [t for t in d["trials"] if t["role"]=="train"]
        b=calibrate(d)
        self.assertEqual(len(b["profiles"]),0)
        self.assertEqual(replay(LIB,b,r)["status"],"fallback")
    def test_bad_values(self):
        d,r = fixture()
        r["opp_max"][0] = 2**32
        with self.assertRaises(ValueError): replay(LIB,calibrate(d),r)
    def test_thermal(self):
        d,r = fixture()
        r["vendor_thermal_ok"]=0
        self.assertEqual(replay(LIB,calibrate(d),r)["status"],"fallback")
    def test_horizon(self):
        d,r = fixture()
        d["trials"][0]["duration_ms"] = 179999
        with self.assertRaises(ValueError): calibrate(d)

if __name__ == "__main__":
    unittest.main()
