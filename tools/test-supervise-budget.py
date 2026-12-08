#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
import copy
import sys
import unittest
from pathlib import Path
from calibrate_budget import context_id
import supervise_budget as m
LIB=Path(sys.argv.pop(1))
CTX=dict(device="ingres",rom="synthetic",kernel="synthetic",workload="fixture",
         graphics="fixed",refresh="60",ambient="22",cooling="none",charging="off",opp_map_revision="fixture")
ident,digest=context_id(CTX)
def profile(pid,energy,opp):
    return dict(id=pid,context=ident,opp=[opp]*5,repeats=3,horizon_ms=180000,
        p99_us_upper=14000,energy_uj_upper=energy,skin_mc_upper=39000,
        skin_start_min_mc=25000,skin_start_max_mc=38000)
BUNDLE=dict(schema=1,mode="shadow_only",kind="synthetic",context_id=ident,context_sha256=digest,
            profiles=[profile(1,100,1),profile(2,200,2)])
def trace(n=10):
    req=dict(context=CTX,age_ms=0,deadline_us=16666,skin_mc=32000,skin_target_mc=40000,
         opp_min=[0]*5,opp_max=[3]*5,current_id=0,switch_margin_uj=0,telemetry_valid=1,vendor_thermal_ok=1)
    return dict(schema=1,mode="shadow_only",context=CTX,bundle_sha256=m.fingerprint(BUNDLE),
        samples=[dict(elapsed_ms=i*1000,observed_p99_us=15000,request=copy.deepcopy(req)) for i in range(n)])
class Tests(unittest.TestCase):
    def run_trace(self,t): return m.supervise(LIB,BUNDLE,t)["observations"]
    def test_confirm(self):
        r=self.run_trace(trace())
        self.assertEqual([x["recommended_profile_id"] for x in r[:6]],[0,0,0,0,0,1])
    def test_hot(self):
        t=trace()
        t["samples"][6]["request"]["vendor_thermal_ok"]=0
        r=self.run_trace(t)
        self.assertEqual(r[5]["recommended_profile_id"],1)
        self.assertEqual(r[6]["recommended_profile_id"],0)
        self.assertEqual(r[7]["recommended_profile_id"],0)
    def test_bounds(self):
        t=trace()
        for x in t["samples"][6:]: x["request"]["opp_min"]=[2]*5
        r=self.run_trace(t)
        self.assertEqual(r[6]["recommended_profile_id"],0)
        self.assertEqual(r[6]["reason"],"previous_profile_no_longer_feasible")
    def test_gap(self):
        t=trace()
        for x in t["samples"][6:]: x["elapsed_ms"]+=5000
        self.assertEqual(self.run_trace(t)[6]["reason"],"observation_gap")
    def test_stale(self):
        t=trace()
        t["samples"][6]["request"]["age_ms"]=2001
        self.assertEqual(self.run_trace(t)[6]["recommended_profile_id"],0)
    def test_missed_deadline(self):
        t=trace()
        t["samples"][6]["request"]["deadline_us"]=10000
        self.assertEqual(self.run_trace(t)[6]["reason"],"no_deadline_feasible_profile")
    def test_digest(self):
        t=trace()
        t["bundle_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"bundle mismatch"): self.run_trace(t)
    def test_order(self):
        t=trace()
        t["samples"][1]["elapsed_ms"]=0
        with self.assertRaisesRegex(ValueError,"nonmonotonic"): self.run_trace(t)
    def test_no_authority(self):
        r=m.supervise(LIB,BUNDLE,trace())
        self.assertFalse(r["hardware_write_allowed"])
        self.assertFalse(r["release_ready"])
if __name__=="__main__": unittest.main()
