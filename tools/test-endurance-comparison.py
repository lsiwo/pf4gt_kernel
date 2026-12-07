# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("trial", Path(__file__).with_name("compare-endurance.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def samples(self, surface=38, energy=10000):
        return [(t, 22, surface, energy*t/m.DURATION) for t in range(0,m.DURATION+1,10)]
    def frames(self):
        return [(t,) for t in range(1,m.DURATION+1)]
    def test_summary(self):
        x=m.summarize(self.samples(),self.frames(),.5)
        self.assertEqual(x["fps"],1)
        self.assertEqual(x["surface_upper_c"],38.5)
        self.assertEqual(x["p99_ms"],1000)
    def test_exact_last_hour_boundary(self):
        x=m.summarize(self.samples(),[(7200,),(7201,),(10800,)],0)
        self.assertEqual(x["last_hour_fps"],2/3600)
    def test_rare_freeze_hidden_by_p99(self):
        # A long pause remains visible even when the 99th percentile is unchanged.
        original=self.frames()
        delayed=[(t,) for (t,) in original if not 100<t<110]
        a=m.summarize(self.samples(),original,0)
        b=m.summarize(self.samples(),delayed,0)
        self.assertEqual(a["p99_ms"],b["p99_ms"])
        self.assertEqual(b["max_frame_gap_ms"],10000)
        self.assertEqual(b["stall_diagnostics"]["1000"]["count"],1)
        self.assertEqual(b["stall_diagnostics"]["1000"]["excess_ms"],9000)
    def test_initial_terminal_pause(self):
        x=m.summarize(self.samples(),[(2,),(m.DURATION-3,)],0)
        self.assertEqual(x["stall_diagnostics"]["1000"]["count"],3)
    def test_energy_total_and_power(self):
        x=m.summarize(self.samples(38,21600),self.frames(),0)
        self.assertEqual(x["total_energy_j"],21600)
        self.assertEqual(x["mean_power_w"],2)
    def test_ambient_time_weighting(self):
        s=self.samples()
        s.insert(1,(1,24,38,10000/m.DURATION))
        x=m.summarize(s,self.frames(),0)
        self.assertAlmostEqual(x["ambient_mean_c"],22+10/m.DURATION)
    def test_short(self):
        with self.assertRaises(ValueError): m.summarize(self.samples()[:-1],self.frames(),0)
    def test_gap(self):
        s=self.samples()
        del s[1]
        with self.assertRaises(ValueError): m.summarize(s,self.frames(),0)
    def test_ambient(self):
        s=self.samples()
        s[2]=(20,25,38,10)
        with self.assertRaises(ValueError): m.summarize(s,self.frames(),0)
    def test_energy_reset(self):
        s=self.samples()
        s[2]=(20,22,38,0)
        with self.assertRaises(ValueError): m.summarize(s,self.frames(),0)
    def test_frame_order(self):
        with self.assertRaises(ValueError): m.summarize(self.samples(),[(1,),(1,)],0)
    def test_nonfinite(self):
        with self.assertRaises(ValueError): m.number("nan")
    def test_hash(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"x.csv").write_text("presented_s\n1\n")
            with self.assertRaises(ValueError):
                m.csv_rows(root,{"path":"x.csv","sha256":"0"*64},("presented_s",))
    def test_bundle(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            def write(name, header, rows):
                raw=(header+"\n"+"\n".join(",".join(map(str,r)) for r in rows)+"\n").encode()
                (root/name).write_bytes(raw)
                return {"path":name,"sha256":hashlib.sha256(raw).hexdigest()}
            kernels={"baseline":"a"*40,"candidate":"b"*40}
            context={k:"synthetic" for k in m.CONTEXT}
            context["device"]="ingres"
            data={"schema":1,"kind":"synthetic","context":context,"external_cooling":False,
                  "charging":False,"surface_measurement":"external_interval_max",
                  "calibration_reference":"synthetic only","surface_uncertainty_c":.2,
                  "kernels":kernels,"pairs":[]}
            for i in range(3):
                pair={}
                for role in kernels:
                    e=10000+i+(100 if role=="baseline" else 0)
                    prefix=str(i)+role
                    pair[role]={"kernel":kernels[role],"completed_without_failure":True,
                                "samples":write(prefix+"s.csv","elapsed_s,ambient_c,surface_max_c,energy_j",self.samples(38,e)),
                                "frames":write(prefix+"f.csv","presented_s",self.frames())}
                data["pairs"].append(pair)
            path=root/"bundle.json"
            path.write_text(json.dumps(data))
            result=m.evaluate(path)
            self.assertTrue(all(result["all_pairs_numerical_checks"].values()))
            self.assertEqual(result["release_gates_passed"],[])
            self.assertTrue(result["pairs"][0]["supplementary_diagnostics"]["total_energy_no_worse"])
            self.assertTrue(result["pairs"][0]["supplementary_diagnostics"]["max_frame_gap_no_worse"])
            data["kind"]="physical"
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,"reused physical frame trace"):
                m.evaluate(path)
            for i,pair in enumerate(data["pairs"]):
                for j,role in enumerate(kernels):
                    shift=(i*2+j+1)/100
                    pair[role]["frames"]=write(f"distinct-{i}-{role}.csv","presented_s",
                                               [(t-shift,) for t in range(1,m.DURATION+1)])
            data["pairs"][1]["baseline"]["samples"]=data["pairs"][0]["baseline"]["samples"]
            path.write_text(json.dumps(data))
            with self.assertRaisesRegex(ValueError,"reused physical sample trace"):
                m.evaluate(path)
            data["kind"]="synthetic"
            data["surface_uncertainty_c"]=2
            data["pairs"][1]=data["pairs"][0]
            path.write_text(json.dumps(data))
            with self.assertRaises(ValueError): m.evaluate(path)

if __name__=="__main__":
    unittest.main()
