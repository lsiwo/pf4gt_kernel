#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Reconstruct donor module load declarations, preserving order and conflicts."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import subprocess

ROOT=Path(__file__).resolve().parent
LOCK=ROOT/"load-layout.lock.json"
MAX=1024*1024
STAGES=("first","second","common_dlkm","device_dlkm")
MODULE=re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*\.ko")
def require(ok,msg):
    if not ok: raise ValueError(msg)
def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def lines(raw):
    require(0<len(raw)<=MAX,"invalid input size")
    return [s for l in raw.decode("utf-8").splitlines() if (s:=l.split("#",1)[0].strip())]
def modules(raw):
    result=lines(raw)
    require(bool(result) and all(MODULE.fullmatch(x) for x in result),"invalid module list")
    return result
def blocklist(raw):
    result=[]
    for l in lines(raw):
        p=l.split()
        require(len(p)==2 and p[0]=="blocklist" and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*",p[1]),"unsupported blocklist entry")
        result.append(p[1])
    return result
def normalize(name):
    return name.removesuffix(".ko").replace("-","_")
def duplicates(seq):
    return {k:v for k,v in Counter(seq).items() if v>1}
def plan_names(plan):
    result={}
    for s in plan["modules"]:
        for path in s.get("required_outputs",[s.get("output")]):
            require(isinstance(path,str) and not path.startswith("/") and ".." not in path.split("/"),"invalid output path")
            name=PurePosixPath(path).name
            require(MODULE.fullmatch(name) and name not in result,"invalid or duplicate planned output")
            result[name]=s["id"]
    for s in plan["wlan_profiles_research"]:
        name=s["output"]
        require(MODULE.fullmatch(name) and name not in result,"invalid or duplicate planned WLAN output")
        result[name]="wlan_"+s["profile"]
    return result
def board_contract(files):
    common=files["common_board"].decode()
    device=files["device_board"].decode()
    expected=[
        "first_stage_modules := $(strip $(shell cat $(TARGET_KERNEL_SOURCE)/modules.list.msm.waipio))",
        "second_stage_modules := $(strip $(shell cat $(COMMON_PATH)/modules.list.second_stage))",
        "vendor_dlkm_exclusive_modules := $(strip $(shell cat $(COMMON_PATH)/modules.list.vendor_dlkm))",
        "BOARD_VENDOR_RAMDISK_KERNEL_MODULES_LOAD += $(first_stage_modules)",
        "BOARD_VENDOR_RAMDISK_RECOVERY_KERNEL_MODULES_LOAD += $(first_stage_modules) $(second_stage_modules)",
        "BOARD_VENDOR_KERNEL_MODULES_LOAD += $(second_stage_modules) $(vendor_dlkm_exclusive_modules)",
        "BOARD_VENDOR_KERNEL_MODULES_BLOCKLIST_FILE := $(TARGET_KERNEL_SOURCE)/modules.vendor_blocklist.msm.waipio",
        "BOARD_VENDOR_RAMDISK_KERNEL_MODULES_BLOCKLIST_FILE := $(BOARD_VENDOR_KERNEL_MODULES_BLOCKLIST_FILE)",
    ]
    require(all(x in common.splitlines() for x in expected),"common BoardConfig load contract changed")
    require("vendor_dlkm_exclusive_modules_ingres := $(strip $(shell cat $(DEVICE_PATH)/modules.list.vendor_dlkm))" in device.splitlines()
            and "BOARD_VENDOR_KERNEL_MODULES_LOAD += $(vendor_dlkm_exclusive_modules_ingres)" in device.splitlines(),"device BoardConfig load contract changed")
def audit(files,lock,plan):
    require(lock["schema"]==1 and lock["device"]=="ingres" and plan["device"]=="ingres","wrong target")
    require(set(files)==set(STAGES)|{"blocklist","common_board","device_board"},"incomplete load evidence")
    board_contract(files)
    stages={s:modules(files[s]) for s in STAGES}
    blocked=blocklist(files["blocklist"])
    require({**{s:len(a) for s,a in stages.items()},"blocklist":len(blocked)}==lock["expected_counts"],"pinned list count drift")
    declared=stages["first"]+stages["second"]+stages["common_dlkm"]+stages["device_dlkm"]
    requested=set(declared)
    external=plan_names(plan)
    in_tree={}
    for s in plan.get("in_tree_modules",[]):
        name=PurePosixPath(s["output"]).name
        require(MODULE.fullmatch(name) and name not in external and name not in in_tree,"duplicate or invalid in-tree output")
        in_tree[name]=s["id"]
    planned={**external,**in_tree}
    by_stage={s:{"entries":len(a),"unique":len(set(a)),"duplicates":duplicates(a),
                 "planned_exact_matches":sorted(set(a)&planned.keys())} for s,a in stages.items()}
    norm_block={normalize(x) for x in blocked}
    collision=sorted(x for x in requested if normalize(x) in norm_block)
    not_planned=sorted(requested-planned.keys())
    extra=sorted(planned.keys()-requested)
    return {"schema":1,"device":"ingres","stages":by_stage,
            "declared_load_lists":{"vendor_ramdisk":stages["first"],
                "recovery_vendor_ramdisk":stages["first"]+stages["second"],
                "vendor_kernel":stages["second"]+stages["common_dlkm"]+stages["device_dlkm"]},
            "blocklist":blocked,"blocklist_duplicates":duplicates(blocked),"explicit_load_blocklist_overlap":collision,
            "declared_unique":len(requested),"declared_entries":len(declared),
            "normalized_identity_collisions":{n:sorted(x for x in requested if normalize(x)==n)
                for n in {normalize(x) for x in requested} if sum(normalize(x)==n for x in requested)>1},
            "cross_stage_overlap":{a+":"+b:sorted(set(stages[a])&set(stages[b]))
                for i,a in enumerate(STAGES) for b in STAGES[i+1:] if set(stages[a])&set(stages[b])},
            "planned_external_outputs":len(external),"planned_in_tree_outputs":len(in_tree),
            "planned_total_outputs":len(planned),"planned_exact_matches":len(requested&planned.keys()),
            "planned_outputs_not_declared":extra,"declared_not_in_selected_plan":not_planned,
            "gamekeys_name_conflict":"xm_gamekey.ko" in requested and "xm_gamekeys.ko" in planned,
            "module_dependency_graph_verified":False,"build_ready":False,"release_ready":False,
            "scope":lock["scope"]}
def git(path,*args):
    return subprocess.check_output(["git","-C",str(path),*args],stderr=subprocess.STDOUT,timeout=60)
def read_sources(root,lock):
    result={}
    for s in lock["sources"]:
        require(s["id"] in {"kernel","common","device"},"invalid source id")
        p=root/s["id"]
        require(p.is_dir() and not p.is_symlink() and Path(git(p,"rev-parse","--show-toplevel").decode().strip()).resolve()==p.resolve(),"invalid checkout")
        require(git(p,"rev-parse","HEAD").decode().strip()==s["revision"],"wrong pinned revision")
        require(not git(p,"status","--porcelain").strip(),"dirty source")
        for role,f in s["files"].items():
            path=f["path"]
            require(role not in result and re.fullmatch(r"[A-Za-z0-9_.-]+",path),"invalid source file")
            require(int(git(p,"cat-file","-s","HEAD:"+path))<=MAX,"oversized source")
            raw=git(p,"show","HEAD:"+path)
            require(blob(raw)==f["blob"],"source identity mismatch: "+role)
            result[role]=raw
    return result
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("checkout_root",type=Path)
    a=p.parse_args()
    try:
        lock=json.loads(LOCK.read_text())
        plan=json.loads((ROOT/"modules.lock.json").read_text())
        print(json.dumps(audit(read_sources(a.checkout_root.resolve(),lock),lock,plan),indent=2))
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as e:
        p.exit(2,"Load layout refused: "+str(e)+"\n")
if __name__=="__main__": main()
