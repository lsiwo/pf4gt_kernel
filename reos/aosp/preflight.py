#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""AOSP readiness check. Never downloads, patches, builds or flashes a device."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import importlib.util

LOCK = Path(__file__).with_name("sources.lock.json")
_safety_spec = importlib.util.spec_from_file_location("release_safety", LOCK.with_name("release_safety.py"))
release_safety = importlib.util.module_from_spec(_safety_spec)
_safety_spec.loader.exec_module(release_safety)
MIN_DISK = 400_000_000_000
RECOMMENDED_RAM = 64_000_000_000

def report(root, disk_free, ram_bytes, lock):
    paths = ["build/envsetup.sh", "build/soong/soong_ui.bash", ".repo/manifest.xml"] + lock["required_paths"]
    missing = [p for p in paths if not (root/p).exists()]
    blockers = []
    if disk_free < MIN_DISK:
        blockers.append("Insufficient free space for full clean AOSP checkout/build (400 GB baseline)")
    if ram_bytes < RECOMMENDED_RAM:
        blockers.append("Below 64 GB reference build-host RAM; provision adequate resources")
    if missing:
        blockers.append("AOSP or required device/HAL/vendor/kernel sources absent")
    # Mere presence never establishes compatibility or source provenance.
    blockers.extend(["AOSP source manifest and complete dependency revisions not locked",
                     "Lineage-specific BSP and kernel build rules not ported",
                     "ReKernel external module and DT/DTBO integration not verified",
                     "Vendor provenance, VINTF, SELinux, AVB and hardware qualification pending"])
    safety = release_safety.inspect(root)
    if safety["findings"]:
        blockers.append("Board source safety findings: review AVB, vendor identity and configuration before release")
    return {"schema":1,"safety":safety,"target":lock["target"],"disk_free_bytes":disk_free,"ram_bytes":ram_bytes,
            "missing_paths":missing,"blockers":blockers,"build_ready":False,"release_ready":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("aosp_root",type=Path)
    a=p.parse_args()
    if not a.aosp_root.is_dir(): p.error("AOSP root must exist")
    try:
        mem=next(int(s.split()[1])*1024 for s in Path("/proc/meminfo").read_text().splitlines() if s.startswith("MemTotal:"))
        r=report(a.aosp_root,shutil.disk_usage(a.aosp_root).free,mem,json.loads(LOCK.read_text()))
    except (OSError,ValueError,StopIteration,KeyError) as e:
        p.error(str(e))
    print(json.dumps(r,indent=2))
    return 0 if r["build_ready"] else 1

if __name__=="__main__":
    sys.exit(main())
