#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Inventory actual donor VINTF contracts. Not a substitute for libvintf/checkvintf."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET
import stage
import hal_sources
ROOT=Path(__file__).resolve().parent
LOCK=ROOT/"vintf-reference.json"
MAX_XML=2*1024*1024
TRIO={"gamekeys":("vendor.lineage.gamekeys","IGameKeys/default"),
      "leds":("vendor.lineage.leds","ILeds/default"),
      "touchinjector":("vendor.lineage.touchinjector","ITouchInjector/default")}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def one(e,tag):
    values=e.findall(tag)
    require(len(values)==1 and bool(values[0].text and values[0].text.strip()),"missing/duplicate "+tag)
    return values[0].text.strip()
def values(e,tag):
    return [x.text.strip() for x in e.findall(tag) if x.text and x.text.strip()]
def parse(raw):
    require(0<len(raw)<=MAX_XML,"invalid XML size")
    require(b"<!DOCTYPE" not in raw.upper() and b"<!ENTITY" not in raw.upper(),"XML declarations prohibited")
    root=ET.fromstring(raw)
    require(root.tag in ("manifest","compatibility-matrix") and root.get("type") in ("device","framework"),"invalid VINTF root")
    records=[]
    for h in root.findall("hal"):
        fmt=h.get("format","hidl")
        require(fmt in ("hidl","aidl","native"),"unknown HAL format")
        name=one(h,"name")
        require(re.fullmatch(r"[A-Za-z0-9_.]+",name),"invalid HAL name")
        interfaces=[]
        for i in h.findall("interface"):
            interfaces.append({"name":one(i,"name"),"instances":values(i,"instance"),"regex_instances":values(i,"regex-instance")})
        records.append({"name":name,"format":fmt,"versions":values(h,"version"),
                        "fqnames":values(h,"fqname"),"interfaces":interfaces,
                        "transport":values(h,"transport"),"optional":h.get("optional"),
                        "override":h.get("override"),
                        "other_fields":sorted({c.tag for c in h}-{"name","version","fqname","interface","transport"})})
    require(len(records)<=2048,"too many HAL records")
    return {"root":root.tag,"type":root.get("type"),"schema_version":root.get("version"),
            "target_level":root.get("target-level"),"hal_blocks":len(records),"hals":records}
def exact_aidl(doc,name,instance):
    # Only the simple explicit AIDL v1 singleton contract used by these three services.
    result=[]
    for h in doc["hals"]:
        if h["name"]!=name or h["format"]!="aidl" or h["versions"]!=["1"]: continue
        inst=set(h["fqnames"])
        for i in h["interfaces"]:
            inst.update(i["name"]+"/"+v for v in i["instances"])
        if inst=={instance} and not any(i["regex_instances"] for i in h["interfaces"]):
            result.append(h)
    return len(result)==1
def summarize(docs,lock):
    require(docs["base_device"]["target_level"]==lock["expected_base_target_level"],"base FCM changed")
    require(docs["base_device"]["hal_blocks"]==lock["expected_base_hal_blocks"],"base HAL count changed")
    matrix=docs["device_framework_matrix"]
    require(matrix["root"]=="compatibility-matrix" and matrix["type"]=="framework","wrong device matrix")
    matches={}
    for role,(name,inst) in TRIO.items():
        doc=docs[role]
        matches[role]=(doc["root"]=="manifest" and doc["type"]=="device" and exact_aidl(doc,name,inst) and exact_aidl(matrix,name,inst))
    require(all(matches.values()),"device AIDL declaration mismatch")
    return {"schema":1,"device":"ingres","files":docs,"base_target_level":docs["base_device"]["target_level"],
            "device_aidl_declarations_match":matches,"nfc_variant_selected":False,
            "vintf_compatibility_verified":False,"build_ready":False,"release_ready":False,"scope":lock["scope"]}
def git(path,*args):
    return subprocess.check_output(["git","-C",str(path),*args],stderr=subprocess.STDOUT,timeout=60)
def audit(root,lock):
    require(lock["schema"]==1 and lock["device"]=="ingres","wrong VINTF lock")
    sl=json.loads(stage.LOCK.read_text())
    hl=json.loads(hal_sources.LOCK.read_text())
    stage.manifest(sl)
    hal_sources.manifest(hl)
    projects={r["path"]:r["revision"] for r in stage.donor_records(sl)+hl["projects"]}
    docs={}
    seen=set()
    for g in lock["groups"]:
        rel=g["path"]
        require(rel in projects and rel not in seen,"unexpected or duplicate checkout")
        seen.add(rel)
        p=hal_sources.checkout(root,rel)
        require(Path(git(p,"rev-parse","--show-toplevel").decode().strip()).resolve()==p.resolve(),"wrong git root")
        require(git(p,"rev-parse","HEAD").decode().strip()==projects[rel],"wrong revision")
        require(not git(p,"status","--porcelain").strip(),"dirty source checkout")
        for file,oid,role in g["files"]:
            require(hal_sources.path_ok(file) and re.fullmatch(r"[a-f0-9]{40}",oid) and role not in docs,"invalid file lock")
            require(int(git(p,"cat-file","-s","HEAD:"+file))<=MAX_XML,"oversized committed XML")
            raw=git(p,"show","HEAD:"+file)
            require(blob(raw)==oid,"file identity mismatch: "+file)
            docs[role]={"project":rel,"file":file,"git_blob":oid,**parse(raw)}
    require(len(docs)==13,"incomplete VINTF inventory")
    return summarize(docs,lock)
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    a=p.parse_args()
    try:
        print(json.dumps(audit(a.root.resolve(),json.loads(LOCK.read_text())),indent=2))
    except (OSError,ValueError,TypeError,KeyError,ET.ParseError,subprocess.SubprocessError) as e:
        p.exit(2,"VINTF inventory refused: "+str(e)+"\n")
if __name__=="__main__": main()
