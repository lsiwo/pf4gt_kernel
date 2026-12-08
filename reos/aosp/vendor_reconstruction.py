#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Audit the pinned vendor source inventory; do not download, build or flash."""
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import xml.etree.ElementTree as ET

LOCK=Path(__file__).with_name("vendor-reconstruction.lock.json")
def require(ok,msg):
    if not ok: raise ValueError(msg)
def path_ok(value):
    p=PurePosixPath(value)
    return bool(value) and not p.is_absolute() and ".." not in p.parts and str(p)==value and not any(ord(c)<32 for c in value)
def expected(text):
    result=set()
    for line in text.splitlines():
        line=line.strip()
        if not line or line.startswith("#"): continue
        name=re.split(r"[;|]",line.removeprefix("-"),maxsplit=1)[0].split(":")[-1]
        require(path_ok(name),"unsupported proprietary-list path")
        if name.startswith("vendor/"):
            require(name not in result,"duplicate proprietary-list target")
            result.add(name)
    return result
def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],timeout=60,stderr=subprocess.STDOUT)
def read_tree(raw):
    result={}
    for record in raw.split(b"\0"):
        if not record: continue
        meta,path=record.split(b"\t",1)
        mode,kind,oid=meta.decode("ascii").split()
        name=path.decode("utf-8")
        require(path_ok(name),"invalid tree path")
        if kind=="blob" and name.startswith("proprietary/vendor/"):
            require(mode in ("100644","100755","120000") and re.fullmatch(r"[a-f0-9]{40}",oid),"invalid blob metadata")
            name=name.removeprefix("proprietary/")
            require(name not in result,"duplicate tree path")
            result[name]={"mode":mode,"git_blob":oid}
    return result
def compare(wanted,actual):
    return {"expected":len(wanted),"found":len(actual),"missing":sorted(wanted-set(actual)),
            "extra":sorted(set(actual)-wanted),"paths_match":wanted==set(actual)}
def checked(root,path,rev):
    require(path_ok(path) and re.fullmatch(r"[a-f0-9]{40}",rev),"invalid locked path or revision")
    p=root
    for part in PurePosixPath(path).parts:
        p=p/part
        require(not p.is_symlink(),"symlink in repository path")
    require(p.is_dir(),"missing checkout: "+path)
    require(Path(git(p,"rev-parse","--show-toplevel").decode().strip()).resolve()==p.resolve(),"repository root mismatch")
    require(git(p,"rev-parse","HEAD").decode().strip()==rev,"revision mismatch: "+path)
    # Inspect committed objects, not arbitrary working-tree files.
    return p
def manifest(lock):
    root=ET.Element("manifest")
    ET.SubElement(root,"remote",name="reos-vendor-research",fetch="https://github.com/")
    for d in lock["donors"]:
        require(d["path"] in ("vendor/xiaomi/ingres","vendor/xiaomi/sm8450-common"),"unexpected vendor path")
        require(re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+",d["repository"]) and re.fullmatch(r"[a-f0-9]{40}",d["revision"]),"invalid source lock")
        ET.SubElement(root,"project",name=d["repository"],path=d["path"],revision=d["revision"],remote="reos-vendor-research")
    require(len(root.findall("project"))==2 and len({p.attrib["path"] for p in root.findall("project")})==2,"incomplete vendor manifest")
    ET.indent(root,space="  ")
    return b'<?xml version="1.0" encoding="utf-8"?>\n'+ET.tostring(root,encoding="utf-8")+b"\n"
def audit(root,lock):
    manifest(lock)
    seen=set()
    overlap=set()
    reports=[]
    for d in lock["donors"]:
        dev=checked(root,d["device_path"],d["device_revision"])
        ven=checked(root,d["path"],d["revision"])
        require(path_ok(d["source_list"]),"invalid list path")
        wanted=expected(git(dev,"show","HEAD:"+d["source_list"]).decode("utf-8"))
        actual=read_tree(git(ven,"ls-tree","-r","-z","HEAD"))
        r=compare(wanted,actual)
        require(len(wanted)==d["expected_vendor_files"],"locked inventory count drift")
        overlap.update(seen & set(actual))
        seen.update(actual)
        reports.append({"path":d["path"],"revision":d["revision"],"source_firmware":d["source_firmware"],**r})
    return {"donors":reports,"cross_donor_overlaps":sorted(overlap),"unique_vendor_paths":len(seen),
            "inventory_matches":not overlap and all(r["paths_match"] for r in reports),
            "original_vendor_verified":False,"build_ready":False,"release_ready":False,
            "scope":lock["scope"]}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("manifest").add_argument("output",type=Path)
    sub.add_parser("audit").add_argument("root",type=Path)
    a=p.parse_args()
    try:
        lock=json.loads(LOCK.read_text())
        if a.action=="manifest":
            data=manifest(lock)
            with a.output.open("xb") as f: f.write(data)
            return 0
        r=audit(a.root.resolve(),lock)
        print(json.dumps(r,indent=2))
        return 0 if r["inventory_matches"] else 1
    except (OSError,ValueError,KeyError,subprocess.SubprocessError) as e:
        p.exit(2,"Vendor source audit failed: "+str(e)+"\n")
if __name__=="__main__": sys.exit(main())
