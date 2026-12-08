#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Combine pinned research manifests without replacing existing AOSP projects."""
import argparse
import copy
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
import xml.etree.ElementTree as ET
import stage
import hal_sources
import vendor_reconstruction as vendor
import policy_sources

ROOT=Path(__file__).resolve().parent
def require(ok,msg):
    if not ok: raise ValueError(msg)
def read_json(path): return json.loads(path.read_text())
def valid_path(s):
    return isinstance(s,str) and bool(re.fullmatch(r"[A-Za-z0-9_.+/-]+",s)) and not s.startswith("/") and str(PurePosixPath(s))==s and not any(p in (".","..") for p in s.split("/"))
def overlap(a,b): return a==b or a.startswith(b+"/") or b.startswith(a+"/")
def parse_base(raw):
    require(0<len(raw)<=32*1024*1024,"invalid base manifest size")
    require(b"<!DOCTYPE" not in raw.upper() and b"<!ENTITY" not in raw.upper(),"XML declarations prohibited")
    root=ET.fromstring(raw)
    require(root.tag=="manifest","wrong base manifest root")
    # Use repo manifest -r output, not an unresolved default.xml/include graph.
    require(not any(root.findall(".//"+t) for t in ("include","submanifest","extend-project","remove-project")),"base manifest must be flattened")
    paths=set()
    dests=set()
    remotes=set()
    for r in root.findall("remote"):
        name=r.get("name")
        require(bool(name) and name not in remotes,"invalid base remote")
        remotes.add(name)
    for p in root.findall("project"):
        path=p.get("path",p.get("name"))
        require(valid_path(path) and path not in paths,"invalid or duplicate base project path")
        require(re.fullmatch(r"[a-f0-9]{40}",p.get("revision","")),"base project not pinned; use repo manifest -r")
        require(not p.findall("project"),"nested base project unsupported")
        paths.add(path)
        for link in list(p.findall("linkfile"))+list(p.findall("copyfile")):
            dest=link.get("dest")
            require(valid_path(dest) and dest not in dests,"invalid or duplicate base file destination")
            dests.add(dest)
    require(bool(paths),"empty base project list")
    return paths,dests,remotes
def combine(base_raw,include_vendor=False,source_lock=None,hal_lock=None,vendor_lock=None,policy_lock=None):
    sl=source_lock if source_lock is not None else read_json(stage.LOCK)
    hl=hal_lock if hal_lock is not None else read_json(hal_sources.LOCK)
    vl=vendor_lock if vendor_lock is not None else read_json(vendor.LOCK)
    stage.validate_bsp_locks(sl,read_json(stage.BSP/"modules.lock.json"),read_json(stage.BSP/"devicetrees.lock.json"))
    require(sl["platform"]==hl["device"]==vl["device"]=="ingres","target mismatch")
    device={r["path"]:r["revision"] for r in stage.donor_records(sl)}
    require(all(device.get(d["device_path"])==d["device_revision"] for d in vl["donors"]),"vendor/device lock drift")
    pl=policy_lock if policy_lock is not None else read_json(policy_sources.LOCK)
    inputs=[stage.manifest(sl),hal_sources.manifest(hl),policy_sources.manifest(pl)]
    if include_vendor: inputs.append(vendor.manifest(vl))
    paths,dests,remotes=parse_base(base_raw)
    root=ET.Element("manifest")
    added=set()
    added_dests=set()
    for raw in inputs:
        m=ET.fromstring(raw)
        for r in m.findall("remote"):
            name=r.get("name")
            require(name not in remotes,"remote name conflict: "+name)
            remotes.add(name)
            root.append(copy.deepcopy(r))
        for p in m.findall("project"):
            path=p.get("path")
            require(valid_path(path),"invalid donor path")
            require(not any(overlap(path,x) for x in paths|added|dests|added_dests),"checkout collision: "+path)
            added.add(path)
            root.append(copy.deepcopy(p))
    for p in root.findall("project"):
        for f in list(p.findall("linkfile"))+list(p.findall("copyfile")):
            dest=f.get("dest")
            require(valid_path(dest) and not any(overlap(dest,x) for x in paths|added|dests|added_dests),"file destination collision: "+str(dest))
            added_dests.add(dest)
    require(len(added)==(29 if include_vendor else 27),"unexpected project count")
    ET.indent(root,space="  ")
    xml=b'<?xml version="1.0" encoding="utf-8"?>\n'+ET.tostring(root,encoding="utf-8")+b"\n"
    return xml,{"schema":1,"device":"ingres","base_manifest_sha256":hashlib.sha256(base_raw).hexdigest(),
                "base_projects":len(paths),"research_projects":len(added),
                "vendor_donors_included":include_vendor,"output_sha256":hashlib.sha256(xml).hexdigest(),
                "research_manifest_collision_screen_passed":True,
                "build_ready":False,"release_ready":False,
                "scope":"Path collision screen against supplied flattened pinned manifest only. Does not prove AOSP version, module closure, firmware or runtime compatibility."}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("base_manifest",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--include-vendor-research",action="store_true",help="Include optional unverified donor firmware source references")
    a=p.parse_args()
    try:
        require(a.base_manifest.is_file() and a.base_manifest.stat().st_size<=32*1024*1024,"invalid base file")
        xml,report=combine(a.base_manifest.read_bytes(),a.include_vendor_research)
        with a.output.open("xb") as f: f.write(xml)
        print(json.dumps(report,indent=2))
    except (OSError,ValueError,TypeError,KeyError,ET.ParseError) as e:
        p.exit(2,"Manifest refused: "+str(e)+"\n")
if __name__=="__main__": main()
