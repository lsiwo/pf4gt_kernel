#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Local read-only ADB partition and boot-state observation; never authorizes flashing."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
from datetime import datetime, timezone

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location("probe_rom",ROOT/"tools/probe-rom.py")
probe_rom=importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe_rom)

# Reference sizes are pinned donor declarations, not physical measurements.
SIZES={"boot":0x0C000000,"dtbo":0x01800000,"recovery":0x06400000,
       "vendor_boot":0x06000000,"super":9126805504}
NAMES=tuple(n+"_"+s for n in ("boot","dtbo","recovery","vendor_boot","vbmeta","vbmeta_system") for s in ("a","b"))+("super",)
PROPS={
    "slot":"ro.boot.slot_suffix",
    "hardware":"ro.boot.hardware",
    "platform":"ro.board.platform",
    "model":"ro.product.model",
    "vendor_patch":"ro.vendor.build.security_patch",
    "verified_boot":"ro.boot.verifiedbootstate",
    "vbmeta_state":"ro.boot.vbmeta.device_state",
    "verity_mode":"ro.boot.veritymode",
    "crypto_state":"ro.crypto.state",
    "crypto_type":"ro.crypto.type",
}
PARTITION_COMMAND=r"""
for n in boot_a boot_b dtbo_a dtbo_b recovery_a recovery_b vendor_boot_a vendor_boot_b vbmeta_a vbmeta_b vbmeta_system_a vbmeta_system_b super; do
    p="/dev/block/by-name/$n"
    if [ ! -e "$p" ]; then p="/dev/block/bootdevice/by-name/$n"; fi
    target="$(readlink -f "$p" 2>/dev/null)" || target=""
    b=""
    case "$target" in /dev/block/*) [ -b "$target" ] && b="$(basename "$target")";; esac
    case "$b" in
      ""|*[!a-zA-Z0-9_-]*) size="unavailable";;
      *) size="$(cat "/sys/class/block/$b/size" 2>/dev/null)" || size="unavailable";;
    esac
    printf '%s\t%s\t%s\n' "$n" "$b" "$size"
done
"""

def require(ok,msg):
    if not ok: raise ValueError(msg)

def rows(raw):
    result={name:None for name in NAMES}
    if raw is None: return result
    seen=set()
    for line in raw.splitlines():
        fields=line.split("\t")
        require(len(fields)==3,"malformed partition record")
        name,block,sectors=fields
        require(name in result and name not in seen,"unexpected or duplicate partition")
        seen.add(name)
        if sectors=="unavailable":
            require(not block or re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",block),"invalid block identifier")
            continue
        require(re.fullmatch(r"[a-zA-Z0-9_-]{1,64}",block) and
                re.fullmatch(r"[1-9][0-9]{0,15}",sectors),"invalid partition size")
        size=int(sectors)*512 # Linux sysfs size is always in 512-byte sectors.
        require(size<=2**50,"partition size exceeds bound")
        result[name]={"block":block,"bytes":size}
    require(seen==set(NAMES),"incomplete partition response")
    return result

def compare(partitions):
    counts={}
    for name,value in partitions.items():
        base=name[:-2] if name.endswith(("_a","_b")) else name
        expected=SIZES.get(base)
        size=value["bytes"] if value else None
        status="unobserved" if size is None else (
            "observed_no_size_reference" if expected is None else
            "matches_donor_size" if size==expected else "differs_from_donor_size")
        counts[name]={"observed_bytes":size,"donor_bytes":expected,"status":status}
    blocks=[v["block"] for v in partitions.values() if v]
    return counts,len(blocks)!=len(set(blocks))

def props(probe):
    result={}
    for name,prop in PROPS.items():
        value=probe("getprop "+prop)
        if value is not None:
            value=value.strip()
            require(len(value)<=512 and all(32<=ord(c)<=126 for c in value),"invalid boot property")
        result[name]=value or None
    return result

def collect(probe):
    identity=probe_rom.identity(probe)
    before=props(probe)
    partitions=rows(probe(PARTITION_COMMAND,timeout=30))
    require(identity==probe_rom.identity(probe) and before==props(probe),"identity or boot state changed")
    comparison,alias=compare(partitions)
    blockers=[]
    if before["slot"] not in ("_a","_b"): blockers.append("active_slot_unconfirmed")
    if before["platform"]!="taro": blockers.append("board_platform_unconfirmed")
    if alias: blockers.append("duplicate_partition_block_alias")
    if any(v["status"] in ("unobserved","differs_from_donor_size") for v in comparison.values()):
        blockers.append("partition_evidence_incomplete_or_different")
    blockers.extend(["regional_firmware_provenance_unverified","avb_chain_and_rollback_unverified",
                     "dynamic_partition_metadata_unverified","vendor_kmi_and_device_tests_unverified"])
    evidence={"identity":identity,"boot_properties":before,"partitions":comparison,
              "duplicate_block_alias":alias,"blockers":blockers}
    canonical=json.dumps(evidence,sort_keys=True,separators=(",",":"),ensure_ascii=True)
    return {"schema":1,"device":"ingres","timestamp_utc":datetime.now(timezone.utc).isoformat(),
            "evidence":evidence,"evidence_sha256":hashlib.sha256(canonical.encode()).hexdigest(),
            "release_ready":False,
            "scope":"Visible physical partition sizes and Android-reported properties only; no root, flash, reboot, raw partition reads, rollback counters or attestation."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("output",type=Path)
    a=p.parse_args()
    if a.output.exists(): p.error("output already exists")
    try:
        transport=probe_rom.select_transport()
        result=collect(probe_rom.bound_probe(transport))
        require(probe_rom.select_transport()==transport,"ADB transport changed")
        with a.output.open("x",encoding="utf-8") as f:
            json.dump(result,f,indent=2,ensure_ascii=True)
            f.write("\n")
    except (OSError,ValueError,TypeError,KeyError) as e:
        p.exit(2,"Observation failed: "+str(e)+"\n")
    print("Local report saved; review firmware fingerprints before sharing. No device writes.")
if __name__=="__main__": main()
