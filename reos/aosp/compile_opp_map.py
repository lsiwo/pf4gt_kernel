#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Derive a stable, identity-bound CPU/GPU frequency map from Re:Probe observations."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location("audit_power",ROOT/"audit_power_domains.py")
audit=importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)
GROUPS={(0,1,2,3):"little",(4,5,6):"mid",(7,):"prime"}
DDR_LOCK=json.loads((ROOT/"ddr-reference.json").read_text())
def require(ok,msg):
    if not ok: raise ValueError(msg)
def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()).hexdigest()
def scalar(values,maximum):
    require(isinstance(values,list) and len(values)==1 and type(values[0]) is int and 0<values[0]<=maximum,"missing or invalid limit")
    return values[0]
def frequencies(values,maximum):
    require(isinstance(values,list) and 0<len(values)<=128 and all(type(x) is int and 0<x<=maximum for x in values),"invalid frequency map")
    require(len(set(values))==len(values),"duplicate frequency")
    return sorted(values)
def domain(values,lower,upper,maximum):
    freq=frequencies(values,maximum)
    lo,hi=scalar(lower,maximum),scalar(upper,maximum)
    require(lo<=hi,"inverted observed frequency limits")
    allowed=[i for i,f in enumerate(freq) if lo<=f<=hi]
    require(bool(allowed),"no reported OPP within observed limits")
    return freq,allowed
def ddr_map(samples):
    observed=[s["observations"].get("ddr") for s in samples]
    if all(not x or all(v is None for v in x.values()) for x in observed):
        return {"status":"unobserved","reason":"DDR provider inaccessible or absent"}
    stable=None
    common=None
    for v in observed:
        require(isinstance(v,dict) and set(v)=={"available_frequencies","hw_min_freq","hw_max_freq","cur_freq"},"incomplete DDR provider observation")
        require(all(x is not None for x in v.values()),"unavailable DDR provider value")
        f,a=domain(v["available_frequencies"],v["hw_min_freq"],v["hw_max_freq"],10_000_000)
        require(set(f).issubset(DDR_LOCK["donor_ddr_table"]),"DDR vote table differs from pinned donor")
        # Zero is possible when there is no active vote. The maximum vote need not be an OPP.
        cur=v["cur_freq"]
        require(isinstance(cur,list) and len(cur)==1 and type(cur[0]) is int and 0<=cur[0]<=10_000_000,"invalid DDR current vote")
        if stable is None: stable=f; common=set(a)
        else:
            require(stable==f,"DDR vote table changed")
            common.intersection_update(a)
    require(bool(common),"no common DDR hardware bounds")
    return {"status":"observed_donor_subset","provider":DDR_LOCK["provider"],"unit":DDR_LOCK["unit"],
            "vote_levels":stable,"common_hardware_indices":sorted(common),
            "dynamic_thermal_bounds_verified":False,"physical_dram_clock_verified":False}

def compile_map(report,reference):
    require(report.get("schema")==1 and report.get("device")=="ingres","wrong report/device")
    payload=report["evidence"]
    require(report["evidence_sha256"]==digest(payload),"report digest mismatch")
    identity=payload["identity"]
    require(identity.get("device")=="ingres" and identity.get("abi")=="arm64-v8a","target identity unconfirmed")
    for field in ("rom_fingerprint","kernel_release","vendor_fingerprint"):
        require(isinstance(identity.get(field),str) and 0<len(identity[field])<=512,"missing ROM identity: "+field)
    samples=payload["samples"]
    require(isinstance(samples,list) and 3<=len(samples)<=120,"at least three observations required")
    require(all(type(s["elapsed_ms"]) is int and s["elapsed_ms"]>=0 for s in samples),"invalid sample times")
    times=[s["elapsed_ms"] for s in samples]
    require(all(b-a>=1000 for a,b in zip(times,times[1:])),"samples too close or unordered")
    stable=None
    common=None
    for sample in samples:
        obs=sample["observations"]
        cpu=obs["cpu"]
        gpu=obs["gpu"]
        require(isinstance(cpu,dict) and len(cpu)==3,"three CPU groups required")
        snap={"device":"ingres","cpu_policies":[{"related_cpus":v["related_cpus"],"available_khz":v["scaling_available_frequencies"]} for v in cpu.values()],"gpu_available_hz":gpu["gpu_available_frequencies"]}
        check=audit.compare(snap,reference)
        require(check["gpu_status"] in ("exact_base_set","subset_of_base_set"),"GPU frequencies differ from original base tables")
        maps={}
        allowed={}
        for v in cpu.values():
            group=GROUPS.get(tuple(sorted(v["related_cpus"])))
            require(group is not None and group not in maps,"unexpected CPU cluster membership")
            f,a=domain(v["scaling_available_frequencies"],v["scaling_min_freq"],v["scaling_max_freq"],5_000_000)
            maps[group]=[x*1000 for x in f]
            allowed[group]=set(a)
        maps["gpu"],a=domain(gpu["gpu_available_frequencies"],gpu["min_gpuclk"],gpu["max_gpuclk"],2_000_000_000)
        allowed["gpu"]=set(a)
        if stable is None:
            stable=maps
            common=allowed
        else:
            require(stable==maps,"available frequency map changed between samples")
            for key in common: common[key]&=allowed[key]
    require(all(common.values()),"no common observed frequency bounds")
    # Use full SHA-256 identity. No mapping to voltage, and no write authority.
    ddr=ddr_map(samples)
    revision=digest({"identity":identity,"frequency_hz":stable,"ddr_provider":ddr.get("provider"),"ddr_vote_levels":ddr.get("vote_levels")})
    return {"schema":1,"device":"ingres","opp_map_revision":revision,"identity":identity,
            "source_evidence_sha256":report["evidence_sha256"],"frequency_hz":stable,
            "common_observed_indices":{k:sorted(v) for k,v in common.items()},
            "ddr":ddr,
            "five_domain_map_observed":ddr["status"]=="observed_donor_subset",
            "five_domain_ready":False,"hardware_write_allowed":False,"release_ready":False,
            "scope":"Offline CPU/GPU and optional DDR vote mapping; past bounds are not safe current constraints or qualified voltages. DDR hardware bounds do not establish thermal limits."}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("report",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    try:
        require(a.report.is_file() and a.report.stat().st_size<=32*1024*1024,"invalid report size")
        result=compile_map(json.loads(a.report.read_text()),json.loads(audit.LOCK.read_text()))
        with a.output.open("x",encoding="utf-8") as f:
            json.dump(result,f,indent=2)
            f.write("\n")
    except (ValueError,TypeError,KeyError,OSError) as e:
        p.exit(2,"OPP map refused: "+str(e)+"\n")
    return 0
if __name__=="__main__": sys.exit(main())
