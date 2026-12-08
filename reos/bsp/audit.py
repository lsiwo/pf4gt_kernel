#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read-only audit of pinned donor Makefile dependencies, not a port or build."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT=Path(__file__).resolve().parent
LOCK=ROOT/"dependencies.json"
PATTERNS={
    "lineage":re.compile(r"(?<![\w.-])(?:vendor\.lineage\.[\w.-]+|android\.hardware\.[\w.-]+\.lineage|vendor/lineage/[\w./-]+|lineage_[\w]+)"),
    "vendor":re.compile(r"vendor/xiaomi/[\w./-]+"),
    "hardware":re.compile(r"hardware/(?:qcom-caf|xiaomi)[\w./-]*"),
    "kernel":re.compile(r"\b(?:TARGET_KERNEL_[A-Z_]+|BOARD_VENDOR_KERNEL_MODULES[A-Z_]*)\b")
}

def require(ok,msg):
    if not ok: raise ValueError(msg)

def git(path,*args):
    return subprocess.check_output(["git","-C",str(path),*args],stderr=subprocess.STDOUT,text=True).strip()

def read_checkout(root,source):
    path=root/source["id"]
    require(path.is_dir() and not path.is_symlink(),"missing donor "+source["id"])
    require(Path(git(path,"rev-parse","--show-toplevel")).resolve()==path.resolve(),"unexpected checkout root")
    require(git(path,"rev-parse","HEAD")==source["revision"],"wrong pinned revision")
    require(not git(path,"status","--porcelain"),"donor checkout is dirty")
    result={}
    for f in source["files"]:
        p=path/f
        require(p.is_file() and not p.is_symlink() and p.stat().st_size<1_000_000,"invalid source file "+f)
        result[(source["id"],f)]=p.read_bytes()
    return result

def audit(lock,files):
    require(lock["schema"]==1 and lock["platform"]=="ingres","unexpected lock schema")
    report=[]
    for (source,name),raw in sorted(files.items()):
        text=raw.decode("utf-8")
        hits=[]
        for i,line in enumerate(text.splitlines(),1):
            # Static screen only; Make evaluation and conditional expansion are not performed.
            code=line.split("#",1)[0]
            for group,pattern in PATTERNS.items():
                for match in pattern.finditer(code):
                    hits.append({"line":i,"kind":group,"token":match.group()})
        report.append({"source":source,"file":name,"sha256":hashlib.sha256(raw).hexdigest(),"references":hits})
    requirements=[]
    for req in lock["requirements"]:
        raw=files.get((req["source"],req["file"]))
        require(raw is not None,"missing required source")
        code="\n".join(l.split("#",1)[0] for l in raw.decode("utf-8").splitlines())
        missing=[x for x in req["tokens"] if x not in code]
        requirements.append({"id":req["id"],"observed":not missing,"missing_tokens":missing,
                             "action":req["action"],"ported":False})
    return {"schema":1,"platform":"ingres","files":report,"requirements":requirements,
            "all_expected_references_observed":all(r["observed"] for r in requirements),
            "build_ready":False,"release_ready":False,
            "scope":"Static pinned donor Makefile screen only; no evaluated module graph, HAL implementation, source port, build or hardware qualification."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("checkout_root",type=Path)
    a=p.parse_args()
    try:
        lock=json.loads(LOCK.read_text())
        files={}
        for source in lock["sources"]: files.update(read_checkout(a.checkout_root.resolve(),source))
        r=audit(lock,files)
    except (OSError,ValueError,KeyError,subprocess.CalledProcessError) as e:
        p.exit(2,"BSP audit failed: "+str(e)+"\n")
    print(json.dumps(r,indent=2))
    return 0 if r["all_expected_references_observed"] else 1

if __name__=="__main__":
    raise SystemExit(main())
