#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Prepare a real AOSP research checkout or run its build; never flash or sign release images."""
import argparse
import hashlib
import json
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import re
import stage
import combined_manifest
import hal_sources
import policy_sources
import vendor_reconstruction
import stage_assist

ROOT=Path(__file__).resolve().parent
def require(ok,msg):
    if not ok: raise ValueError(msg)
def host_requirements(free,ram,system,machine):
    require(system=="Linux" and machine in ("x86_64","amd64"),"Linux x86_64 build host required")
    require(free>=400_000_000_000,"need at least 400 GB free before clean AOSP sync")
    require(ram>=64_000_000_000,"need at least 64 GB RAM for full AOSP builder")
def memory():
    return next(int(s.split()[1])*1024 for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemTotal:"))
def run(root,*args):
    print("+ "+" ".join(map(str,args)),flush=True)
    subprocess.run([str(x) for x in args],cwd=root,check=True)
def write_new(path,raw):
    with path.open("xb") as f: f.write(raw)
def json_new(path,obj):
    write_new(path,(json.dumps(obj,indent=2)+"\n").encode())
def load(path): return json.loads(path.read_text())
def sha(raw): return hashlib.sha256(raw).hexdigest()

def patch_external(root):
    lock=load(ROOT.parent/"bsp/driver-fixes.json")
    mods=stage.safe_target(root,"kernel/xiaomi/sm8450-modules")
    require(stage.git(mods,"rev-parse","HEAD")==lock["source_commit"] and not stage.git(mods,"status","--porcelain"),"wrong or dirty external source")
    kernel=stage.safe_target(root,"kernel/xiaomi/sm8450")
    require(stage.git(kernel,"rev-parse","HEAD:include/uapi/linux/if_link.h")=="c0190ac8a37093d57474f8a7ac6fb09dc8d7d69d","wrong RMNET UAPI")
    changes={}
    for e in lock["edits"]+lock["wlan_edits"]:
        path=e["path"]
        require(path not in changes and not path.startswith("/"),"duplicate or absolute external patch path")
        f=stage.safe_target(mods,path)
        require(f.is_file() and 0<f.stat().st_size<=2*1024*1024,"invalid external patch input")
        raw=f.read_bytes()
        oid=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        require(oid==e["blob"]==stage.git(mods,"rev-parse","HEAD:"+path),"external patch preimage differs")
        for before,after in e["replacements"]:
            old,new=before.encode(),after.encode()
            require(raw.count(old)==1,"external patch context differs")
            raw=raw.replace(old,new,1)
        changes[path]=raw
    for path,raw in changes.items(): (mods/path).write_bytes(raw)
    require(set(stage.git(mods,"diff","--name-only").splitlines())==set(changes),"unexpected external changes")
    stage.git(mods,"diff","--check")
    return {p:sha(raw) for p,raw in changes.items()}

def prepare(root,assist,include_vendor,jobs):
    require(root.is_dir() and not any(root.iterdir()),"choose an existing empty, dedicated workspace")
    require(assist.is_file() and not assist.is_relative_to(root),"keep pinned assistant archive outside workspace")
    host_requirements(shutil.disk_usage(root).free,memory(),platform.system(),platform.machine())
    require(shutil.which("repo") and shutil.which("git"),"install official repo launcher and git first")
    lock=load(stage.LOCK)
    tag=lock["aosp"]["target_tag"]
    require(tag=="android-17.0.0_r2","unexpected Android target")
    run(root,"repo","init","-u",lock["aosp"]["manifest"],"-b","refs/tags/"+tag,"--depth=1","--no-clone-bundle")
    run(root,"repo","sync","-c","-j"+str(jobs),"--fail-fast")
    evidence=root/".repo/reos-evidence"
    evidence.mkdir()
    run(root,"repo","manifest","-r","-o",evidence/"base.xml")
    # Verify the actual public tag's release-config project, not just a label.
    require(stage.git(root/"build/release","rev-parse","HEAD")=="1dd4bb079b8d31788dded6bb16758b868944e225","AOSP release-config revision differs")
    xml,report=combined_manifest.combine((evidence/"base.xml").read_bytes(),include_vendor)
    local=root/".repo/local_manifests"
    local.mkdir(exist_ok=True)
    require(not any(local.iterdir()),"unexpected existing local manifests")
    write_new(local/"reos.xml",xml)
    json_new(evidence/"combined.json",report)
    run(root,"repo","sync","-c","-j"+str(jobs),"--fail-fast")
    run(root,"repo","manifest","-r","-o",evidence/"combined-pinned.xml")
    modules=load(stage.BSP/"modules.lock.json")
    dt=load(stage.BSP/"devicetrees.lock.json")
    json_new(evidence/"bsp.json",stage.verify_sources(root,lock,modules,dt))
    json_new(evidence/"hal.json",hal_sources.verify(root,load(hal_sources.LOCK)))
    json_new(evidence/"policy.json",policy_sources.verify(root,load(policy_sources.LOCK)))
    if include_vendor:
        r=vendor_reconstruction.audit(root,load(vendor_reconstruction.LOCK))
        require(r["inventory_matches"],"research vendor inventory mismatch")
        json_new(evidence/"vendor-research.json",r)
    json_new(evidence/"overlay.json",stage.write_overlay(root,ROOT/"overlay"))
    json_new(evidence/"assist.json",stage_assist.install(root,assist,load(stage_assist.LOCK)))
    stage.apply_kernel(root,lock,stage.PATCH)
    json_new(evidence/"external-patches.json",patch_external(root))
    json_new(evidence/"prepared.json",{"target":"reos_ingres-aosp_current-userdebug",
            "source_manifest_sha256":sha((evidence/"combined-pinned.xml").read_bytes()),
            "vendor_research_included":include_vendor,"build_verified":False,"release_ready":False})
    print("Source preparation completed. Vendor and AOSP BSP build hooks still require actual build verification.")

def build(root,jobs,images):
    evidence=root/".repo/reos-evidence"
    prepared=load(evidence/"prepared.json")
    require(prepared["target"]=="reos_ingres-aosp_current-userdebug","wrong staged product")
    require(sha((evidence/"combined-pinned.xml").read_bytes())==prepared["source_manifest_sha256"],"staged manifest changed")
    require(platform.system()=="Linux" and platform.machine() in ("x86_64","amd64") and memory()>=64_000_000_000,"adequate Linux builder required")
    require(shutil.disk_usage(root).free>=150_000_000_000,"need 150 GB free for build outputs")
    missing=[p for p in load(stage.LOCK)["required_paths"] if not (root/p).exists()]
    require(not missing,"missing BSP/vendor paths: "+", ".join(missing))
    # Do not fake Lineage make hooks or suppress missing Soong dependencies.
    # Run real build graph first; compilation only after it succeeds.
    command='source build/envsetup.sh && lunch reos_ingres-aosp_current-userdebug && m -j"$1" nothing'
    if images: command+=' && m -j"$1" target-files-package'
    run(root,"bash","-c",command,"reos-build",str(jobs))
    print("Build command succeeded; local userdebug research outputs are not flash authorization.")
def main():
    p=argparse.ArgumentParser(description=__doc__)
    sp=p.add_subparsers(dest="action",required=True)
    a=sp.add_parser("prepare")
    a.add_argument("workspace",type=Path)
    a.add_argument("--assist-archive",required=True,type=Path)
    a.add_argument("--include-vendor-research",action="store_true")
    a.add_argument("--jobs",type=int,default=8)
    b=sp.add_parser("build")
    b.add_argument("workspace",type=Path)
    b.add_argument("--jobs",type=int,default=8)
    b.add_argument("--images",action="store_true",help="compile target-files after actual Soong graph passes")
    a=p.parse_args()
    try:
        require(1<=a.jobs<=32,"jobs outside supported range")
        root=a.workspace.resolve(strict=True)
        if a.action=="prepare": prepare(root,a.assist_archive.resolve(strict=True),a.include_vendor_research,a.jobs)
        else: build(root,a.jobs,a.images)
    except (OSError,ValueError,KeyError,StopIteration,subprocess.SubprocessError) as e:
        p.exit(2,"ROM build refused or failed: "+str(e)+"\n")
if __name__=="__main__": main()
