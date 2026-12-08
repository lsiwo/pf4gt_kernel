#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline Re:Adapt sequence replay; never an actuator or live request."""
import argparse
import ctypes as C
import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from replay_budget import Profile, Request, Decision, V, number

HERE = Path(__file__).resolve().parent
E = runpy.run_path(str(HERE / "adapt-calibration-evidence.py"))
O = E["OPP"]
DOMAINS = O["DOMAINS"]
BRIDGE = r"""
#include "coordinator.h"
void rk_sequence(const struct rk_profile *p, size_t count,
                 const struct rk_request *r, const uint64_t *now,
                 const uint64_t *sample, size_t n, struct rk_decision *out)
{
    struct rk_coord s = {0};
    for (size_t i = 0; i < n; ++i)
        out[i] = rk_coord_step(&s, &r[i], p, count, now[i], sample[i], i+1, 1);
}
"""

def require(ok, message):
    if not ok:
        raise ValueError(message)

def replay(mapping, manifest, root, report, scenario, library=None):
    evidence = E["build"](mapping, manifest, root)
    bound = O["bind"](mapping, report, manifest["context"])
    kind = evidence["bundle"]["kind"]
    require(report.get("provenance", "unclassified") ==
            ("synthetic" if kind == "synthetic" else "unclassified"),
            "observation provenance mismatch")
    rows = bound["samples"]
    output = dict(schema=1, mode="offline_sequence_only", kind=kind,
                  context_sha256=evidence["context_sha256"],
                  map_revision=evidence["map_revision"], release_ready=False,
                  hardware_control=False, samples=[])
    if kind != "synthetic":
        require(scenario is None, "synthetic channels forbidden for reviewed evidence")
        output["samples"] = [dict(sequence=x["sequence"], profile_id=0,
                                  status="fallback", telemetry_valid=0,
                                  reason="physical channel binding unavailable") for x in rows]
        return output
    require(isinstance(scenario, list) and len(scenario) == len(rows),
            "one explicit synthetic channel row per observation required")
    require(library is not None, "trusted local bridge library required")
    bundle = evidence["bundle"]
    ident = bundle["context_id"]
    profiles = []
    for p in bundle["profiles"]:
        profiles.append(Profile(p["id"], ident, V(*p["opp"]), p["repeats"],
                        p["horizon_ms"], p["p99_us_upper"], p["energy_uj_upper"],
                        p["skin_mc_upper"], p["skin_start_min_mc"], p["skin_start_max_mc"]))
    reqs, now, sample = [], [], []
    for row, raw, sim in zip(rows, report["samples"], scenario):
        require(isinstance(sim, dict) and set(sim) ==
                {"sequence", "skin_mc", "deadline_us", "vendor_thermal_ok"},
                "synthetic channel fields")
        require(number(sim["sequence"],1) == row["sequence"], "synthetic sequence mismatch")
        skin = number(sim["skin_mc"], -20000, 150000)
        deadline = number(sim["deadline_us"], 1, 1000000)
        thermal = number(sim["vendor_thermal_ok"], 0, 1)
        valid = int(row["mapping_complete"])
        lo = [row["domains"][d]["min_index"] for d in DOMAINS] if valid else [0]*5
        hi = [row["domains"][d]["max_index"] for d in DOMAINS] if valid else [0]*5
        # These validity flags exist only in the hypothetical replay.
        # Never copy them into the observation or a physical request.
        reqs.append(Request(ident, min(raw["collection_ms"], 2**32-1), deadline,
                            skin, 40000, V(*lo), V(*hi), 0, 0, valid, thermal))
        now.append(raw["end_ms"])
        sample.append(raw["start_ms"])
    lib = C.CDLL(str(Path(library).resolve()))
    fn = lib.rk_sequence
    fn.argtypes = [C.POINTER(Profile), C.c_size_t, C.POINTER(Request),
                   C.POINTER(C.c_uint64), C.POINTER(C.c_uint64), C.c_size_t,
                   C.POINTER(Decision)]
    fn.restype = None
    n = len(rows)
    decisions = (Decision*n)()
    fn((Profile*len(profiles))(*profiles), len(profiles), (Request*n)(*reqs),
       (C.c_uint64*n)(*now), (C.c_uint64*n)(*sample), n, decisions)
    for row, d in zip(rows, decisions):
        require((d.status == 0 and d.profile_id == 0) or
                (d.status == 1 and d.profile_id in {p.id for p in profiles}),
                "unexpected coordinator output")
        output["samples"].append(dict(sequence=row["sequence"], profile_id=d.profile_id,
                                      status="synthetic_estimate" if d.profile_id else "fallback",
                                      telemetry_valid=0))
    return output

def compile_bridge(root):
    source = HERE.parent / "research" / "budget"
    c = root / "bridge.c"
    c.write_text(BRIDGE, encoding="utf-8")
    lib = root / "bridge.so"
    subprocess.run(["cc", "-std=c11", "-O2", "-Wall", "-Wextra", "-Werror",
                    "-pedantic", "-shared", "-fPIC", "-I", str(source),
                    str(c), str(source/"budget.c"), "-o", str(lib)], check=True)
    return lib

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.m, self.d = E["fixture"](self.root)
        for i, run in enumerate(self.d["runs"]):
            raw = ("presented_s\n" + "".join(f"{t/2-i/100}\n" for t in range(1,21601))).encode()
            (self.root/run["frames"]["path"]).write_bytes(raw)
            run["frames"]["sha256"] = hashlib.sha256(raw).hexdigest()
        _, self.r, _ = O["fixture"]()
        self.r["provenance"] = "synthetic"
        row = self.r["samples"][0]
        self.r["samples"] = [dict(row, sequence=i+1, start_ms=100*i+1,
                                  nodes_end_ms=100*i+2, end_ms=100*i+3,
                                  age_at_capture_end_ms=402-100*i) for i in range(5)]
        self.s = [dict(sequence=i+1, skin_mc=35000, deadline_us=700000,
                       vendor_thermal_ok=1) for i in range(5)]
        self.lib = compile_bridge(self.root)
    def run_replay(self):
        return replay(self.m,self.d,self.root,self.r,self.s,self.lib)
    def test_confirm(self):
        out=self.run_replay()
        self.assertEqual([x["profile_id"] for x in out["samples"]],[0,0,1,1,1])
        self.assertFalse(out["hardware_control"])
    def test_veto(self):
        self.s[3]["vendor_thermal_ok"]=0
        self.assertEqual([x["profile_id"] for x in self.run_replay()["samples"]],[0,0,1,0,0])
    def test_mapping(self):
        self.r["samples"][3]["nodes"]=None
        self.assertEqual([x["profile_id"] for x in self.run_replay()["samples"]],[0,0,1,0,0])
    def test_provenance(self):
        del self.r["provenance"]
        with self.assertRaisesRegex(ValueError,"provenance"): self.run_replay()
    def test_reviewed(self):
        self.m["kind"]="reviewed_measurements"
        self.m["revision"]=O["revision"](self.m)
        self.d["kind"]="reviewed_measurements"
        self.d["context"]["opp_map_revision"]=self.m["revision"]
        _, digest=E["CAL"]["context_id"](self.d["context"])
        for run in self.d["runs"]:
            run.update(context_sha256=digest,map_revision=self.m["revision"])
        del self.r["provenance"]
        with self.assertRaisesRegex(ValueError,"forbidden"): self.run_replay()
        out=replay(self.m,self.d,self.root,self.r,None)
        self.assertEqual([x["profile_id"] for x in out["samples"]],[0]*5)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mapping",nargs="?",type=Path)
    p.add_argument("manifest",nargs="?",type=Path)
    p.add_argument("observations",nargs="?",type=Path)
    p.add_argument("output",nargs="?",type=Path)
    p.add_argument("--synthetic-channels",type=Path)
    p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    if a.self_test:
        unittest.main(argv=["adapt-sequence-replay"])
        return
    if None in (a.mapping,a.manifest,a.observations,a.output):
        p.error("mapping, manifest, observations and new output required")
    try:
        load=O["load"]
        mapping,manifest,report=map(load,(a.mapping,a.manifest,a.observations))
        scenario=load(a.synthetic_channels) if a.synthetic_channels else None
        with tempfile.TemporaryDirectory() as d:
            lib=compile_bridge(Path(d)) if mapping["kind"]=="synthetic" else None
            result=replay(mapping,manifest,a.manifest.resolve().parent,report,scenario,lib)
        with a.output.open("x",encoding="utf-8") as f:
            json.dump(result,f,indent=2,allow_nan=False)
            f.write("\n")
    except (OSError,ValueError,TypeError,KeyError,subprocess.CalledProcessError) as exc:
        p.exit(2,"Replay rejected: "+str(exc)+"\n")

if __name__=="__main__":
    main()
