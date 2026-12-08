#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Stage research product and kernel patch; never build or flash."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parent
LOCK=ROOT/"sources.lock.json"
PATCH=ROOT/"patches/0001-rekernel-schedutil.patch"

def require(ok,message):
    if not ok: raise ValueError(message)

def sha(raw):
    return hashlib.sha256(raw).hexdigest()

def manifest(lock):
    m=ET.Element("manifest")
    ET.SubElement(m,"remote",name="reos-ingres-research",fetch="https://github.com/")
    records=list(lock["donors"])+[{"path":"kernel/xiaomi/sm8450","repository":lock["kernel"]["source"],"revision":lock["kernel"]["revision"]}]
    seen=set()
    for r in records:
        url=re.fullmatch(r"https://github\.com/([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+)\.git",r["repository"])
        require(url is not None,"invalid donor repository")
        path=r["path"]
        require(path in ("device/xiaomi/ingres","device/xiaomi/sm8450-common","kernel/xiaomi/sm8450") and path not in seen,"unexpected or duplicate path")
        require(re.fullmatch(r"[a-f0-9]{40}",r["revision"]) is not None,"unpinned revision")
        seen.add(path)
        ET.SubElement(m,"project",name=url.group(1),path=path,remote="reos-ingres-research",revision=r["revision"])
    require(len(seen)==3,"incomplete donor inputs")
    ET.indent(m,space="  ")
    return b'<?xml version="1.0" encoding="utf-8"?>\n'+ET.tostring(m,encoding="utf-8")+b"\n"

def inventory(source):
    result={}
    for p in sorted(source.rglob("*")):
        require(not p.is_symlink(),"symlink in overlay")
        if p.is_file(): result[p.relative_to(source).as_posix()]=sha(p.read_bytes())
        else: require(p.is_dir(),"unsupported overlay entry")
    require("AndroidProducts.mk" in result and "reos_ingres.mk" in result,"missing product files")
    return result

def safe_target(root,relative):
    for part in Path(relative).parts:
        require(part not in ("..",".","/"),"unsafe target")
        root=root/part
        require(not root.is_symlink(),"symlink in target path")
    return root

def write_overlay(root,source):
    require((root/"build/envsetup.sh").is_file() and (root/".repo/manifest.xml").is_file(),"expected initialized AOSP source tree")
    expected=inventory(source)
    target=safe_target(root,"vendor/lsiwo/reos")
    require(not target.exists(),"refusing to overwrite existing ReOS product")
    target.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".reos-stage-",dir=target.parent) as temp:
        dest=Path(temp)/"product"
        shutil.copytree(source,dest)
        require(inventory(dest)==expected,"staged overlay differs")
        require(not target.exists(),"target appeared during staging")
        dest.rename(target)
    return expected

def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],stderr=subprocess.STDOUT,text=True).strip()

def apply_kernel(root,lock,patch):
    kernel=safe_target(root,"kernel/xiaomi/sm8450")
    require(kernel.is_dir(),"kernel checkout missing")
    require(Path(git(kernel,"rev-parse","--show-toplevel")).resolve()==kernel.resolve(),"kernel checkout root mismatch")
    require(git(kernel,"rev-parse","HEAD")==lock["kernel"]["revision"],"wrong kernel revision")
    require(not git(kernel,"status","--porcelain"),"kernel checkout not clean")
    require(sha(patch.read_bytes())==lock["kernel"]["patch_sha256"],"patch hash mismatch")
    git(kernel,"apply","--check",str(patch))
    git(kernel,"apply",str(patch))
    require(git(kernel,"diff","--name-only")=="kernel/sched/cpufreq_schedutil.c","unexpected kernel diff")
    git(kernel,"diff","--check")

def main():
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    sub.add_parser("manifest").add_argument("output",type=Path)
    sub.add_parser("overlay").add_argument("root",type=Path)
    sub.add_parser("kernel").add_argument("root",type=Path)
    a=p.parse_args()
    try:
        lock=json.loads(LOCK.read_text())
        if a.action=="manifest":
            with a.output.open("xb") as f: f.write(manifest(lock))
        elif a.action=="overlay":
            print(json.dumps(write_overlay(a.root.resolve(),ROOT/"overlay"),indent=2))
        else:
            apply_kernel(a.root.resolve(),lock,PATCH)
            print("Research patch applied; full module, DT and ROM integration unverified.")
    except (ValueError,OSError,KeyError,subprocess.CalledProcessError) as e:
        p.exit(2,"Staging failed: "+str(e)+"\n")

if __name__=="__main__": main()
