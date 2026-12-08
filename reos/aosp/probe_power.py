#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Re:Probe power: fixed read-only sysfs observations over authorized ADB."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import time

ROOT=Path(__file__).resolve().parents[2]
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
rom=load("probe_rom",ROOT/"tools/probe-rom.py")
audit=load("audit_power",Path(__file__).with_name("audit_power_domains.py"))

# No remote input is interpolated into a command. Missing nodes are explicit.
COMMAND=r"""
emit() {
    v="$(cat "$2" 2>/dev/null)" || v=unavailable
    [ -n "$v" ] || v=unavailable
    printf '%s\t%s\t%s\n' "$1" "$2" "$v"
}
for p in /sys/devices/system/cpu/cpufreq/policy*; do
    [ -d "$p" ] || continue
    for f in related_cpus scaling_available_frequencies scaling_cur_freq scaling_min_freq scaling_max_freq; do
        emit CPU "$p/$f"
    done
done
g=/sys/class/kgsl/kgsl-3d0
for f in gpu_available_frequencies gpuclk min_gpuclk max_gpuclk gpubusy; do
    emit GPU "$g/$f"
done
d=/sys/devices/system/cpu/bus_dcvs/DDR
for f in available_frequencies hw_min_freq hw_max_freq cur_freq; do
    emit DDR "$d/$f"
done
for p in /sys/class/thermal/thermal_zone*; do
    [ -d "$p" ] || continue
    emit THERMAL "$p/type"
    emit THERMAL "$p/temp"
done
"""
CPU=re.compile(r"/sys/devices/system/cpu/cpufreq/policy([0-7])/(related_cpus|scaling_available_frequencies|scaling_cur_freq|scaling_min_freq|scaling_max_freq)")
GPU=re.compile(r"/sys/class/kgsl/kgsl-3d0/(gpu_available_frequencies|gpuclk|min_gpuclk|max_gpuclk|gpubusy)")
DDR=re.compile(r"/sys/devices/system/cpu/bus_dcvs/DDR/(available_frequencies|hw_min_freq|hw_max_freq|cur_freq)")
THERMAL=re.compile(r"/sys/class/thermal/thermal_zone([0-9]{1,3})/(type|temp)")

def require(ok,msg):
    if not ok: raise ValueError(msg)
def nums(s,limit,maximum):
    parts=s.split()
    require(0<len(parts)<=limit and all(re.fullmatch(r"[0-9]{1,15}",v) for v in parts),"invalid numeric observation")
    result=[int(x) for x in parts]
    require(all(v<=maximum for v in result),"observation outside bounds")
    return result
def parse(raw):
    require(isinstance(raw,str) and 0<len(raw)<=250000,"power observations unavailable")
    cpus={}
    gpu={}
    thermal={}
    ddr={}
    seen=set()
    for line in raw.splitlines():
        p=line.split("\t")
        require(len(p)==3,"malformed observation")
        kind,path,value=p
        require(path not in seen,"duplicate observation")
        seen.add(path)
        regex={"CPU":CPU,"GPU":GPU,"DDR":DDR,"THERMAL":THERMAL}.get(kind)
        match=regex.fullmatch(path) if regex else None
        require(match is not None,"unexpected sysfs path")
        if kind=="CPU":
            ident,key=match.groups()
            target=cpus.setdefault(int(ident),{})
            target[key]=None if value=="unavailable" else nums(value,128 if key=="scaling_available_frequencies" else 8 if key=="related_cpus" else 1,7 if key=="related_cpus" else 5_000_000)
        elif kind=="GPU":
            key=match.group(1)
            gpu[key]=None if value=="unavailable" else nums(value,128 if key=="gpu_available_frequencies" else 2 if key=="gpubusy" else 1,10**15 if key=="gpubusy" else 2_000_000_000)
        elif kind=="DDR":
            key=match.group(1)
            ddr[key]=None if value=="unavailable" else nums(value,128 if key=="available_frequencies" else 1,10_000_000)
        else:
            ident,key=match.groups()
            target=thermal.setdefault(int(ident),{})
            if value=="unavailable": target[key]=None
            elif key=="type":
                require(re.fullmatch(r"[A-Za-z0-9_.:+-]{1,128}",value),"invalid thermal zone type")
                target[key]=value
            else:
                require(re.fullmatch(r"-?[0-9]{1,7}",value),"invalid thermal reading")
                # Preserve native raw units; never assume surface temperature.
                target[key]=int(value)
    require(len(thermal)<=512,"too many thermal zones")
    require(set(gpu)=={"gpu_available_frequencies","gpuclk","min_gpuclk","max_gpuclk","gpubusy"},"incomplete GPU records")
    require(all(set(v)=={"related_cpus","scaling_available_frequencies","scaling_cur_freq","scaling_min_freq","scaling_max_freq"} for v in cpus.values()),"incomplete CPU records")
    require(all(set(v)=={"type","temp"} for v in thermal.values()),"incomplete thermal records")
    require(not ddr or set(ddr)=={"available_frequencies","hw_min_freq","hw_max_freq","cur_freq"},"incomplete DDR records")
    return {"cpu":cpus,"gpu":gpu,"thermal":thermal,"ddr":ddr or None}

def comparison(sample,reference):
    snapshot={"device":"ingres","cpu_policies":[{"related_cpus":v["related_cpus"],"available_khz":v["scaling_available_frequencies"]} for v in sample["cpu"].values()],"gpu_available_hz":sample["gpu"]["gpu_available_frequencies"]}
    try:
        return {"status":"observed","comparison":audit.compare(snapshot,reference)}
    except (ValueError,TypeError,KeyError) as e:
        return {"status":"incomplete_or_mismatched","reason":str(e)}

def collect(probe,reference,count=1,interval=2):
    require(type(count) is int and 1<=count<=120,"sample count outside limit")
    require(type(interval) is int and 2<=interval<=30,"interval outside limit")
    identity=rom.identity(probe)
    start=time.monotonic()
    samples=[]
    for i in range(count):
        raw=probe(COMMAND,timeout=30)
        sample=parse(raw)
        samples.append({"elapsed_ms":round((time.monotonic()-start)*1000),"observations":sample,"domain_audit":comparison(sample,reference)})
        if i+1<count: time.sleep(interval)
    require(identity==rom.identity(probe),"ROM identity changed")
    payload={"identity":identity,"samples":samples}
    digest=hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    return {"schema":1,"device":"ingres","evidence":payload,"evidence_sha256":digest,
            "hardware_write_allowed":False,"release_ready":False,
            "scope":"Sequential read-only sysfs observations; not synchronized counters, calibrated surface temperature, energy/frame, OPP or voltage qualification."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    p.add_argument("--samples",type=int,default=1)
    p.add_argument("--interval",type=int,default=2)
    a=p.parse_args()
    if a.output.exists(): p.error("output already exists")
    try:
        transport=rom.select_transport()
        result=collect(rom.bound_probe(transport),json.loads(audit.LOCK.read_text()),a.samples,a.interval)
        require(rom.select_transport()==transport,"ADB transport changed")
        with a.output.open("x",encoding="utf-8") as f:
            json.dump(result,f,indent=2)
            f.write("\n")
    except (OSError,ValueError,TypeError,KeyError) as e:
        p.exit(2,"Power probe failed: "+str(e)+"\n")
    print("Local power observations saved; no device settings changed.")
if __name__=="__main__": main()
