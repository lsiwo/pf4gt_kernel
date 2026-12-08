#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Screen actual compiled ingres overlay identities with fdtget, not boot authorization."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
LOCK=json.loads(Path(__file__).with_name("devicetrees.lock.json").read_text())
def require(ok,msg):
    if not ok: raise ValueError(msg)
def get(path,kind,prop):
    return subprocess.check_output(["fdtget","-t",kind,str(path),"/",prop],
                                   text=True,timeout=10).strip()
def observed(path):
    require(path.is_file() and 40<=path.stat().st_size<=24*1024*1024,"invalid DT blob")
    return {"model":get(path,"s","model"),"compatible":get(path,"s","compatible").split(),
            **{name:[int(x,16) for x in get(path,"x",prop).split()]
               for name,prop in (("msm_id","qcom,msm-id"),("board_id","qcom,board-id"),("miboard_id","xiaomi,miboard-id"))}}
def compare(values,lock=LOCK):
    fields=("model","compatible","msm_id","board_id","miboard_id")
    return [k for k in fields if values.get(k)!=lock[k]]
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("out",type=Path)
    a=p.parse_args()
    matches=list(a.out.rglob("ingres-sm8450-pm8008-overlay.dtbo"))
    require(len(matches)==1,"expected exactly one compiled ingres main overlay")
    blob=matches[0]
    values=observed(blob)
    mismatches=compare(values)
    result={"file":str(blob.relative_to(a.out)),"sha256":hashlib.sha256(blob.read_bytes()).hexdigest(),
            "observed":values,"mismatches":mismatches,"matches_donor_identity":not mismatches,
            "release_ready":False,"scope":LOCK["scope"]}
    print(json.dumps(result,indent=2))
    return 1 if mismatches else 0
if __name__=="__main__":
    try: sys.exit(main())
    except (OSError,ValueError,subprocess.SubprocessError) as e: sys.exit(str(e))
