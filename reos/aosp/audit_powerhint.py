#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Audit pinned Qualcomm taro power hints without executing vendor resource requests."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent
LOCK=ROOT/"powerhint-reference.json"
def require(ok,msg):
    if not ok: raise ValueError(msg)
def u32(s):
    require(isinstance(s,str) and re.fullmatch(r"(?:0[xX][0-9a-fA-F]{1,8}|[0-9]{1,10})",s),"invalid resource integer")
    v=int(s,16) if s.lower().startswith("0x") else int(s,10)
    require(v<=0xffffffff,"resource integer overflow")
    return v
def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def audit(raw,lock,gpu):
    require(0<len(raw)<=1024*1024,"invalid XML size")
    require(b"<!DOCTYPE" not in raw.upper() and b"<!ENTITY" not in raw.upper(),"XML declarations prohibited")
    require(lock["device"]=="ingres" and lock["target"]=="taro","wrong reference")
    require(blob(raw)==lock["source"]["git_blob"],"donor XML identity mismatch")
    root=ET.fromstring(raw)
    require(root.tag=="HintConfigs","wrong XML root")
    records=[]
    seen=set()
    gpuids={u32(x) for x in lock["gpu_resource_ids"]}
    counts=sorted({len(v) for v in gpu["gpu_frequency_sets_hz"]})
    require(counts and all(0<n<=128 for n in counts),"invalid GPU base tables")
    for e in root.findall("./Powerhint/Config"):
        if e.get("Target")!="taro": continue
        require(set(e.attrib)<= {"Id","Enable","Target","Timeout","Resources"},"unknown taro field")
        ident=u32(e.get("Id"))
        require(ident not in seen,"duplicate taro hint")
        seen.add(ident)
        require(e.get("Enable") in ("true","false"),"unknown enable flag")
        timeout=u32(e.get("Timeout")) if e.get("Timeout") is not None else None
        rawres=e.attrib["Resources"].strip()
        fields=[u32(x.strip()) for x in rawres.split(",")] if rawres else []
        require(len(fields)<=256 and len(fields)%2==0,"invalid resource pairs")
        pairs=list(zip(fields[::2],fields[1::2]))
        require(len({x for x,_ in pairs})==len(pairs),"duplicate resource opcode")
        levels=[{"opcode":f"0x{k:08x}","index":v,
                 "within_base_table_index_counts":[n for n in counts if v<n]}
                for k,v in pairs if k in gpuids]
        records.append({"id":f"0x{ident:08x}","enabled":e.get("Enable")=="true",
                        "timeout_ms_declared":timeout,"resource_pairs":len(pairs),
                        "requires_explicit_lifetime_review":timeout==0 and bool(pairs),
                        "gpu_index_screen":levels,"resource_dispatch_verified":False})
    summary={"profiles":len(records),"nonempty":sum(x["resource_pairs"]>0 for x in records),
             "zero_timeout":sum(x["timeout_ms_declared"]==0 for x in records)}
    require(summary==lock["expected"],"pinned profile count drift")
    return {"schema":1,"device":"ingres","target":"taro","summary":summary,"profiles":records,
            "gpu_index_warning_count":sum(any(len(x["within_base_table_index_counts"])!=len(counts) for x in r["gpu_index_screen"]) for r in records),
            "hardware_write_allowed":False,"build_ready":False,"release_ready":False,
            "scope":"Static donor inventory only. Zero timeout needs lifetime/release review. GPU index check assumes direct zero-based indexing solely for screening; actual opcode mapping and active GPU table unverified."}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("xml",type=Path)
    a=p.parse_args()
    try:
        require(a.xml.is_file() and a.xml.stat().st_size<=1024*1024,"invalid XML file")
        print(json.dumps(audit(a.xml.read_bytes(),json.loads(LOCK.read_text()),json.loads((ROOT/"ingres-power-reference.json").read_text())),indent=2))
    except (OSError,ValueError,TypeError,KeyError,ET.ParseError) as e:
        p.exit(2,"Power hint audit failed: "+str(e)+"\n")
if __name__=="__main__": main()
