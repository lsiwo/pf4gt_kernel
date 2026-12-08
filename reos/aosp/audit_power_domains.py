#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Bounded read-only comparison of reported CPU/GPU domains with original DT evidence."""
import argparse
import json
from pathlib import Path
import sys
LOCK=Path(__file__).with_name("ingres-power-reference.json")
def require(ok,msg):
    if not ok: raise ValueError(msg)
def ints(values,limit):
    require(isinstance(values,list) and 0<len(values)<=limit,"invalid frequency or CPU list")
    require(all(type(v) is int and v>=0 for v in values),"invalid integer")
    require(len(set(values))==len(values),"duplicate value")
    return values
def compare(snapshot,lock):
    require(snapshot.get("device")=="ingres","wrong device")
    groups=snapshot.get("cpu_policies")
    require(isinstance(groups,list) and len(groups)==3,"three observed CPU policies required")
    seen=set()
    counts=[]
    for group in groups:
        cpus=ints(group["related_cpus"],8)
        require(all(c<8 for c in cpus) and not seen.intersection(cpus),"invalid CPU domain membership")
        seen.update(cpus)
        counts.append(len(cpus))
        freq=ints(group["available_khz"],128)
        require(all(0<f<=5_000_000 for f in freq),"invalid CPU frequency unit or value")
    require(seen==set(range(8)),"incomplete CPU membership")
    require(sorted(counts)==sorted(lock["cpu_domain_counts"]),"CPU domain topology differs")
    freq=ints(snapshot.get("gpu_available_hz"),128)
    require(all(0<f<=2_000_000_000 for f in freq),"invalid GPU frequency unit or value")
    observed=set(freq)
    matches=[len(s) for s in lock["gpu_frequency_sets_hz"] if observed==set(s)]
    subsets=[len(s) for s in lock["gpu_frequency_sets_hz"] if observed.issubset(set(s))]
    status="exact_base_set" if matches else ("subset_of_base_set" if subsets else "different_from_base_sets")
    return {"cpu_domain_counts":sorted(counts),"gpu_available_hz":sorted(observed),
            "gpu_status":status,"matching_base_level_counts":matches,"subset_base_level_counts":subsets,
            "hardware_write_allowed":False,"release_ready":False,
            "scope":"Reported values only; no active DT overlay, voltage, thermal, workload, or performance validation."}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot",type=Path)
    a=p.parse_args()
    try:
        require(a.snapshot.is_file() and a.snapshot.stat().st_size<=65536,"invalid snapshot")
        r=compare(json.loads(a.snapshot.read_text()),json.loads(LOCK.read_text()))
        print(json.dumps(r,indent=2))
    except (OSError,ValueError,TypeError,KeyError) as e:
        p.exit(2,"Power domain audit failed: "+str(e)+"\n")
    return 0
if __name__=="__main__": sys.exit(main())
