#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Replay a temporal Re:Power supervisor over recorded observations; no actuators."""
import argparse
import hashlib
import json
from pathlib import Path
from calibrate_budget import context_id, number
from replay_budget import replay

MIN_DWELL_MS=2000
RECOVERY_MS=3000
MAX_GAP_MS=2000
CONFIRMATIONS=3
MAX_SAMPLES=10000

def require(ok,msg):
    if not ok: raise ValueError(msg)
def fingerprint(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()

def supervise(library,bundle,trace):
    require(trace["schema"]==1 and trace["mode"]=="shadow_only","wrong trace schema")
    require(trace["bundle_sha256"]==fingerprint(bundle),"profile bundle mismatch")
    _,context_digest=context_id(trace["context"])
    require(context_digest==bundle["context_sha256"],"context mismatch")
    samples=trace["samples"]
    require(isinstance(samples,list) and 1<=len(samples)<=MAX_SAMPLES,"invalid trace length")
    active=0
    pending=0
    confirmations=0
    last=None
    changed=None
    recovery=None
    result=[]
    for item in samples:
        now=number(item["elapsed_ms"],0,86400000)
        require(last is None or now>last,"nonmonotonic trace time")
        gap=last is not None and now-last>MAX_GAP_MS
        last=now
        request=dict(item["request"])
        require(request["context"]==trace["context"],"sample context changed")
        measured=number(item["observed_p99_us"],1,10_000_000)
        deadline=number(request["deadline_us"],1,1_000_000)
        # This is a recommended profile, not a claim that hardware applied it.
        request["current_id"]=active
        if measured>deadline: request["switch_margin_uj"]=0
        decision=replay(library,bundle,request)
        target=decision["profile_id"]
        reason="unchanged"
        if gap or decision["status"]=="fallback":
            active=pending=confirmations=0
            changed=None
            recovery=None
            reason="observation_gap" if gap else "selector_fallback"
        else:
            if recovery is None: recovery=now
            # Revalidate the previous recommendation independently. Never hold an
            # infeasible profile merely because the dwell interval has not elapsed.
            if active:
                current=dict(bundle,profiles=[p for p in bundle["profiles"] if p["id"]==active])
                prior=replay(library,current,request)
                if prior["profile_id"]!=active or prior["status"]!="deadline_met_estimate":
                    active=pending=confirmations=0
                    changed=None
                    recovery=now
                    reason="previous_profile_no_longer_feasible"
            if decision["status"]!="deadline_met_estimate":
                active=pending=confirmations=0
                changed=None
                recovery=now
                reason="no_deadline_feasible_profile"
            elif now-recovery<RECOVERY_MS:
                pending=confirmations=0
                if reason=="unchanged": reason="recovery"
            elif target==active:
                pending=confirmations=0
                reason="unchanged"
            else:
                if target!=pending:
                    pending=target
                    confirmations=1
                else:
                    confirmations+=1
                # A measured miss bypasses dwell, not validation or confirmation.
                dwell=changed is None or now-changed>=MIN_DWELL_MS or measured>deadline
                if confirmations>=CONFIRMATIONS and dwell:
                    active=target
                    changed=now
                    pending=confirmations=0
                    reason="confirmed"
                else:
                    reason="awaiting_confirmation_or_dwell"
        result.append({"elapsed_ms":now,"recommended_profile_id":active,
                       "candidate_profile_id":target,"reason":reason,
                       "observed_deadline_miss":measured>deadline})
    return {"schema":1,"mode":"shadow_only","kind":bundle["kind"],
            "bundle_sha256":trace["bundle_sha256"],"observations":result,
            "hardware_write_allowed":False,"release_ready":False,
            "scope":"Recorded replay only. Observed frame time is not proof of any recommended profile being applied. All bounds and timing constants require device calibration."}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("library",type=Path)
    p.add_argument("bundle",type=Path)
    p.add_argument("trace",type=Path)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    try:
        for path in (a.bundle,a.trace):
            require(path.is_file() and path.stat().st_size<=32*1024*1024,"invalid input size")
        result=supervise(a.library,json.loads(a.bundle.read_text()),json.loads(a.trace.read_text()))
        with a.output.open("x",encoding="utf-8") as f:
            json.dump(result,f,indent=2,allow_nan=False)
            f.write("\n")
    except (OSError,ValueError,TypeError,KeyError,RuntimeError) as e:
        p.exit(2,"Supervisor refused trace: "+str(e)+"\n")
if __name__=="__main__": main()
