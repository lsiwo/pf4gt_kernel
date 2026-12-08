#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read-only migration source observation and target-files compatibility screening."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import zipfile
import probe_layout as layout

ROOT=Path(__file__).resolve().parent
REFERENCE=json.loads((ROOT/"firmware-evidence.json").read_text())
AB=set("boot dtbo odm product recovery system system_ext vbmeta vbmeta_system vendor vendor_boot vendor_dlkm".split())
DYNAMIC=set("odm product system system_ext vendor vendor_dlkm".split())
FSTAB="/vendor/etc/fstab.qcom"
MAX=2*1024*1024
PROPS={"build_id":"ro.build.id","incremental":"ro.build.version.incremental",
       "timestamp":"ro.build.date.utc","security_patch":"ro.build.version.security_patch",
       "virtual_ab":"ro.virtual_ab.enabled","ab_update":"ro.build.ab_update"}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def digest(raw): return hashlib.sha256(raw).hexdigest()
def canonical(obj): return json.dumps(obj,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode()
def fstab(raw):
    require(0<len(raw)<=MAX,"invalid fstab length")
    result={}
    for line in raw.decode("utf-8").splitlines():
        p=line.split("#",1)[0].split()
        if not p or (len(p)>1 and p[1] not in ("/data","/metadata")): continue
        require(len(p)==5 and p[1] not in result,"ambiguous data/metadata fstab")
        flags={}
        for flag in p[4].split(","):
            key,sep,value=flag.partition("=")
            require(key and key not in flags,"duplicate fs_mgr flag")
            flags[key]=value if sep else True
        result[p[1]]={"source":p[0],"filesystem":p[2],"mount_flags":sorted(p[3].split(",")),"fs_mgr":flags}
    require(set(result)=={"/data","/metadata"},"data/metadata fstab missing")
    return result
def observe(probe):
    before=layout.collect(probe)
    props={}
    for k,p in PROPS.items():
        v=probe("getprop "+p)
        require(v is not None and 0<len(v.strip())<=512 and all(32<=ord(c)<=126 for c in v.strip()),"unavailable source property: "+k)
        props[k]=v.strip()
    raw=probe("cat "+FSTAB)
    require(raw is not None,"source vendor fstab unavailable")
    contract=fstab(raw.encode())
    require(before["evidence"]==layout.collect(probe)["evidence"],"source layout changed")
    for k,p in PROPS.items():
        require(probe("getprop "+p)==props[k],"source build changed")
    require(probe("cat "+FSTAB)==raw,"source fstab changed")
    evidence={"layout":before,"properties":props,"fstab":contract,"fstab_text_sha256":digest(raw.encode())}
    return {"schema":1,"device":"ingres","evidence":evidence,"evidence_sha256":digest(canonical(evidence)),
            "release_ready":False,"scope":"Read-only local Android observations, not trusted boot attestation."}
def parse_kv(raw):
    require(0<len(raw)<=MAX,"invalid metadata length")
    r={}
    for line in raw.decode("utf-8").splitlines():
        s=line.strip()
        if not s or s.startswith("#"): continue
        k,sep,v=s.partition("=")
        require(sep and k and k not in r,"malformed or duplicate metadata key")
        r[k]=v
    return r
def read_entry(z,name):
    matches=[i for i in z.infolist() if i.filename==name]
    require(len(matches)==1 and 0<matches[0].file_size<=MAX,"missing/oversized/duplicate target entry: "+name)
    return z.read(matches[0])
def inspect_target(z):
    misc=parse_kv(read_entry(z,"META/misc_info.txt"))
    ab=read_entry(z,"META/ab_partitions.txt").decode().splitlines()
    require(len(ab)==len(set(ab)) and set(ab)==AB,"unexpected A/B partition set")
    require(misc.get("ab_update")=="true" and misc.get("virtual_ab")=="true","Virtual A/B contract differs")
    require(misc.get("use_dynamic_partitions")=="true","dynamic partitions missing")
    require(set(misc.get("dynamic_partition_list","").split())==DYNAMIC,"dynamic partition set differs")
    require(misc.get("super_partition_size")=="9126805504","super size differs")
    require(misc.get("avb_enable")=="true","AVB not enabled")
    for k,v in misc.items():
        if k.startswith("avb_") and "args" in k:
            require(not re.search(r"--flags(?:\s+|=)(?!0(?:\s|$))\S+|--disable-(?:verification|verity)",v),"unsafe AVB argument")
    require(not any(i.filename in ("IMAGES/userdata.img","IMAGES/metadata.img") for i in z.infolist()),"unexpected data or metadata image")
    system=parse_kv(read_entry(z,"SYSTEM/build.prop"))
    return {"misc":misc,"partitions":sorted(ab),"fstab":fstab(read_entry(z,"VENDOR/etc/fstab.qcom")),"system":system}
def compare(source,target):
    require(source["schema"]==1 and source["device"]=="ingres","wrong source report")
    e=source["evidence"]
    require(source["evidence_sha256"]==digest(canonical(e)),"source evidence digest differs")
    lr=e["layout"]
    require(lr["evidence_sha256"]==digest(canonical(lr["evidence"])),"layout digest differs")
    le=lr["evidence"]
    identity=le["identity"]
    boot=le["boot_properties"]
    props=e["properties"]
    require(identity["device"]=="ingres" and identity["vendor_device"]=="ingres" and identity["android"]=="17","wrong source identity")
    require(props["build_id"]==REFERENCE["source_build"],"source build not matched to supplied images")
    require(boot["model"]=="21121210G" or boot["model"]=="POCO F4 GT","wrong model")
    require(boot["slot"] in ("_a","_b") and boot["platform"]=="taro" and not le["duplicate_block_alias"],"slot or board mismatch")
    require(set(le["partitions"])==set(layout.NAMES) and all(v["status"] in ("matches_donor_size","observed_no_size_reference") for v in le["partitions"].values()),"partition layout incomplete or differs")
    require(boot["crypto_state"]=="encrypted" and boot["crypto_type"]=="file","source FBE not confirmed")
    require(props["virtual_ab"]=="true" and props["ab_update"]=="true","source A/B not confirmed")
    require(e["fstab"]==target["fstab"],"data/metadata mount or encryption contract differs")
    dst=target["system"]
    require(dst.get("ro.build.version.release")=="17","target Android mismatch")
    require(dst.get("ro.build.id") and dst.get("ro.build.fingerprint"),"target build identity missing")
    require(dst.get("ro.build.date.utc","").isdigit() and props["timestamp"].isdigit()
            and int(dst["ro.build.date.utc"])>=int(props["timestamp"]),"target timestamp downgrade")
    require(re.fullmatch(r"\d{4}-\d{2}-\d{2}",dst.get("ro.build.version.security_patch",""))
            and re.fullmatch(r"\d{4}-\d{2}-\d{2}",props["security_patch"])
            and dst["ro.build.version.security_patch"]>=props["security_patch"],"target patch level downgrade")
    return {"schema":1,"device":"ingres","source_build":props["build_id"],"target_build":dst["ro.build.id"],
            "source_fingerprint":identity["rom_fingerprint"],"target_fingerprint":dst["ro.build.fingerprint"],
            "static_migration_contract_matched":True,"data_preservation_verified":False,"release_ready":False,
            "blockers":["source_partition_hashes_and_vendor_provenance_unverified","ota_signing_and_existing_trust_unverified",
                        "avb_keys_and_rollback_counters_unverified","package_and_apex_signing_continuity_unverified",
                        "snapshot_space_merge_and_real_data_unlock_unverified","on_device_upgrade_and_recovery_unverified"],
            "scope":"Strict text metadata screen. Matching fstab and layouts do not establish data unlock, cryptographic trust, OTA acceptance or successful upgrade."}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    sp=p.add_subparsers(dest="action",required=True)
    a=sp.add_parser("observe")
    a.add_argument("output",type=Path)
    b=sp.add_parser("compare")
    b.add_argument("source_report",type=Path)
    b.add_argument("target_files",type=Path)
    x=p.parse_args()
    try:
        if x.action=="observe":
            require(not x.output.exists(),"choose a new report")
            transport=layout.probe_rom.select_transport()
            r=observe(layout.probe_rom.bound_probe(transport))
            require(layout.probe_rom.select_transport()==transport,"ADB transport changed")
            with x.output.open("x",encoding="utf-8") as f: json.dump(r,f,indent=2)
            print("Local source report saved. No device writes.")
        else:
            require(0<x.source_report.stat().st_size<=MAX,"invalid source report size")
            with zipfile.ZipFile(x.target_files) as z: r=compare(json.loads(x.source_report.read_text()),inspect_target(z))
            print(json.dumps(r,indent=2))
    except (OSError,ValueError,TypeError,KeyError,zipfile.BadZipFile) as exc: p.exit(2,"Migration refused: "+str(exc)+"\n")
if __name__=="__main__": main()
