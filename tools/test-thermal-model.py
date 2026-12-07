#!/usr/bin/env python3
import unittest
from thermal_model import fit, predict
from calibrate_budget import CONTEXT_FIELDS

def fixture():
    ctx={k:"synthetic" for k in CONTEXT_FIELDS}
    ctx["device"]="ingres"
    runs=[]
    for i,(start,ambient) in enumerate([(30,22),(35,24),(32,23),(33,23),(34,22)]):
        samples=[]
        x=start-ambient
        for j in range(61):
            p=1+(j//10+i)%5
            samples.append(dict(t_s=j*5,skin_c=x+ambient,power_w=p))
            x=.98*x+.12*p
        runs.append(dict(run_id=str(i),role="train" if i<3 else "holdout",
                         evidence="synthetic",ambient_c=ambient,samples=samples))
    data=dict(context=ctx,kind="synthetic",interval_s=5,margin_c=.5,runs=runs)
    req=dict(context=ctx,age_ms=100,vendor_thermal_ok=True,horizon_s=180,
             ambient_c=23,skin_c=33,power_upper_w=2,target_c=40)
    return data,req

class Tests(unittest.TestCase):
    def test_fit(self):
        d,r=fixture(); m=fit(d)
        self.assertAlmostEqual(m["a"],.98)
        self.assertAlmostEqual(m["b"],.12)
        self.assertEqual(predict(m,r)["status"],"within_estimated_target")
    def test_heat(self):
        d,r=fixture(); r["power_upper_w"]=5
        self.assertEqual(predict(fit(d),r)["status"],"risk")
    def test_stale(self):
        d,r=fixture(); r["age_ms"]=2001
        self.assertEqual(predict(fit(d),r)["status"],"fallback")
    def test_vendor(self):
        d,r=fixture(); r["vendor_thermal_ok"]=False
        self.assertEqual(predict(fit(d),r)["status"],"fallback")
    def test_outside(self):
        d,r=fixture(); r["power_upper_w"]=6
        self.assertEqual(predict(fit(d),r)["status"],"fallback")
    def test_holdout(self):
        d,r=fixture(); d["runs"][4]["samples"][30]["skin_c"]+=3
        with self.assertRaises(ValueError): fit(d)
    def test_timing(self):
        d,r=fixture(); d["runs"][0]["samples"][1]["t_s"]=6
        with self.assertRaises(ValueError): fit(d)
    def test_context(self):
        d,r=fixture(); r["context"]=dict(r["context"],rom="different")
        with self.assertRaises(ValueError): predict(fit(d),r)
    def test_horizon(self):
        d,r=fixture(); r["horizon_s"]=305
        with self.assertRaises(ValueError): predict(fit(d),r)
    def test_missing_holdout(self):
        d,r=fixture(); d["runs"].pop()
        with self.assertRaises(ValueError): fit(d)
    def test_singular(self):
        d,r=fixture()
        for run in d["runs"]:
            for s in run["samples"]:
                s["skin_c"]=run["ambient_c"]+5; s["power_w"]=1
        with self.assertRaises(ValueError): fit(d)
if __name__=="__main__":
    unittest.main()
