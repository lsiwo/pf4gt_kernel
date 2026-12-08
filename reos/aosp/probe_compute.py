#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read-only Re:Compute driver inventory; no vendor library loading or DSP calls."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location("probe_rom",ROOT/"tools/probe-rom.py")
rom=importlib.util.module_from_spec(spec)
spec.loader.exec_module(rom)
LOCK=Path(__file__).with_name("compute-reference.json")
def require(ok,msg):
    if not ok: raise ValueError(msg)
def paths(lock):
    require(lock["device"]=="ingres","wrong reference")
    names=lock["gpu"]+lock["dsp"]
    require(len(names)==len(set(names)) and 0<len(names)<=64,"invalid path inventory")
    for p in names:
        require(re.fullmatch(r"/vendor/(?:lib64|lib|bin)/[A-Za-z0-9_./+-]+",p) and ".." not in p.split("/"),"invalid path")
    return names
def command(lock):
    # Only strictly validated, repository-controlled paths enter the shell.
    return ("for p in "+" ".join(paths(lock))+"; do\n"
            " if [ -f \"$p\" ]; then\n"
            "   if [ -r \"$p\" ]; then s=readable; else s=present; fi\n"
            " else s=unobserved; fi\n"
            " printf '%s\\t%s\\n' \"$p\" \"$s\"\n"
            "done")
def parse(raw,lock):
    require(isinstance(raw,str) and len(raw)<=65536,"inventory unavailable")
    expected=set(paths(lock))
    result={}
    for line in raw.splitlines():
        p=line.split("\t")
        require(len(p)==2 and p[0] in expected and p[0] not in result and p[1] in ("readable","present","unobserved"),"invalid inventory record")
        result[p[0]]=p[1]
    require(set(result)==expected,"incomplete inventory")
    return result
def features(raw):
    if raw is None: return {"status":"unavailable","vulkan_declarations":[]}
    require(len(raw)<=250000,"feature output exceeds bound")
    names=[]
    for line in raw.splitlines():
        if line.startswith("feature:android.hardware.vulkan."):
            require(re.fullmatch(r"feature:android\.hardware\.vulkan\.[A-Za-z0-9_.]+(?:=[0-9]{1,12})?",line),"invalid feature record")
            names.append(line.removeprefix("feature:"))
    require(len(set(names))==len(names),"duplicate Vulkan declaration")
    return {"status":"observed","vulkan_declarations":sorted(names)}
def collect(probe,lock):
    before=rom.identity(probe)
    files=parse(probe(command(lock),timeout=30),lock)
    gpu=features(probe("pm list features",timeout=30))
    require(before==rom.identity(probe),"ROM identity changed")
    payload={"identity":before,"files":files,"features":gpu}
    digest=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return {"schema":1,"device":"ingres","evidence":payload,"evidence_sha256":digest,
            "backend":{"cpu":"existing_reassist_fixture_backend","vulkan":"not_runtime_tested","htp":"not_runtime_tested","selected":"cpu"},
            "accelerator_dispatch_allowed":False,"release_ready":False,
            "scope":"ADB shell-visible presence only, not app linker namespace, ABI, SDK or operator compatibility, latency, output quality, or thermal qualification."}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    if a.output.exists(): p.error("output already exists")
    try:
        transport=rom.select_transport()
        result=collect(rom.bound_probe(transport),json.loads(LOCK.read_text()))
        require(transport==rom.select_transport(),"ADB transport changed")
        with a.output.open("x",encoding="utf-8") as f:
            json.dump(result,f,indent=2)
            f.write("\n")
    except (OSError,ValueError,TypeError,KeyError) as e:
        p.exit(2,"Compute inventory refused: "+str(e)+"\n")
    print("Local driver inventory saved. CPU fallback remains selected.")
if __name__=="__main__": main()
