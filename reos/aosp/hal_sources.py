#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Generate and verify pinned SM8450 HAL research inputs, never build or flash."""
import argparse
import json
from pathlib import Path, PurePosixPath
import re
import subprocess
import xml.etree.ElementTree as ET
LOCK=Path(__file__).with_name("hal-sources.lock.json")
def require(ok,msg):
    if not ok: raise ValueError(msg)
def path_ok(p):
    return isinstance(p,str) and re.fullmatch(r"[A-Za-z0-9_.+/-]+",p) and not p.startswith("/") and str(PurePosixPath(p))==p and ".." not in p.split("/")
def manifest(lock):
    require(lock["schema"]==1 and lock["device"]=="ingres","wrong HAL lock")
    records=lock["projects"]
    require(len(records)==19,"incomplete HAL lock")
    root=ET.Element("manifest")
    ET.SubElement(root,"remote",name="reos-hal-research",fetch="https://github.com/")
    seen=set()
    for r in records:
        p=r["path"]
        require(path_ok(p) and p.startswith(("hardware/","vendor/qcom/opensource/")) and "sm8450-6.6" not in p and p not in seen,"unexpected project path")
        require(re.fullmatch(r"LineageOS/[A-Za-z0-9_.-]+",r["repository"]) and re.fullmatch(r"[a-f0-9]{40}",r["revision"]),"unpinned project")
        seen.add(p)
        e=ET.SubElement(root,"project",path=p,name=r["repository"],remote="reos-hal-research",revision=r["revision"])
        if p=="hardware/qcom-caf/common":
            require(lock["link"]=={"project":p,"src":"os_pickup_qssi.bp","dest":"hardware/qcom-caf/sm8450/Android.bp"},"unexpected link")
            ET.SubElement(e,"linkfile",src=lock["link"]["src"],dest=lock["link"]["dest"])
    require("hardware/qcom-caf/common" in seen,"missing common project")
    require(not any(a!=b and b.startswith(a+"/") for a in seen for b in seen),"overlapping checkouts")
    ET.indent(root,space="  ")
    return b'<?xml version="1.0" encoding="utf-8"?>\n'+ET.tostring(root,encoding="utf-8")+b"\n"
def git(p,*args):
    return subprocess.check_output(["git","-C",str(p),*args],stderr=subprocess.STDOUT,timeout=60).decode().strip()
def checkout(root,rel):
    require(path_ok(rel),"invalid checkout path")
    p=root
    for part in PurePosixPath(rel).parts:
        p=p/part
        require(not p.is_symlink(),"symlink checkout path")
    require(p.is_dir(),"missing project: "+rel)
    return p
def verify(root,lock):
    manifest(lock)
    projects={}
    for r in lock["projects"]:
        p=checkout(root,r["path"])
        require(Path(git(p,"rev-parse","--show-toplevel")).resolve()==p.resolve(),"wrong git root")
        require(git(p,"rev-parse","HEAD")==r["revision"],"wrong revision: "+r["path"])
        require(not git(p,"status","--porcelain"),"dirty HAL checkout: "+r["path"])
        projects[r["path"]]=p
    for project,file,oid in lock["verified_files"]:
        require(project in projects and path_ok(file) and re.fullmatch(r"[a-f0-9]{40}",oid),"invalid file lock")
        require(git(projects[project],"rev-parse","HEAD:"+file)==oid,"file identity differs: "+file)
    link=root/lock["link"]["dest"]
    expected=projects[lock["link"]["project"]]/lock["link"]["src"]
    require(link.is_symlink() and link.resolve(strict=True)==expected.resolve(strict=True),"missing or mismatched Soong link")
    return {"verified_projects":len(projects),"verified_file_objects":len(lock["verified_files"]),"link_valid":True,"build_ready":False,"release_ready":False,"scope":lock["scope"]}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("manifest").add_argument("output",type=Path)
    sub.add_parser("verify").add_argument("root",type=Path)
    a=p.parse_args()
    try:
        lock=json.loads(LOCK.read_text())
        if a.action=="manifest":
            with a.output.open("xb") as f: f.write(manifest(lock))
        else: print(json.dumps(verify(a.root.resolve(),lock),indent=2))
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as e:
        p.exit(2,"HAL staging refused: "+str(e)+"\n")
if __name__=="__main__": main()
