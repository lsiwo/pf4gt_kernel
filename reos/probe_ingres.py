#!/usr/bin/env python3
"""Read-only, unprivileged ingres baseline inventory. No serials, logs or app lists."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
from datetime import datetime, timezone

# Fixed commands only; never interpolate device output into a shell command.
PROBES = {
    "device": ["getprop", "ro.product.device"],
    "vendor_device": ["getprop", "ro.product.vendor.device"],
    "abi": ["getprop", "ro.product.cpu.abi"],
    "soc": ["getprop", "ro.soc.model"],
    "platform": ["getprop", "ro.board.platform"],
    "android": ["getprop", "ro.build.version.release"],
    "sdk": ["getprop", "ro.build.version.sdk"],
    "security_patch": ["getprop", "ro.build.version.security_patch"],
    "kernel": ["uname", "-r"],
    "selinux": ["getenforce"],
    "verified_boot": ["getprop", "ro.boot.verifiedbootstate"],
    "cpu_online": ["cat", "/sys/devices/system/cpu/online"],
    "memory": ["cat", "/proc/meminfo"],
    "gpu_driver": ["cat", "/sys/class/kgsl/kgsl-3d0/devfreq/governor"],
    "thermal_zones": ["sh", "-c", "for p in /sys/class/thermal/thermal_zone*/type; do [ -r \"$p\" ] && cat \"$p\"; done"],
    "battery_status": ["cat", "/sys/class/power_supply/battery/status"],
    "ntsync": ["sh", "-c", "if [ -c /dev/ntsync ]; then echo present; else echo not_observed; fi"],
    "binder": ["sh", "-c", "if [ -c /dev/binder ]; then echo present; else echo not_observed; fi"],
}

def adb_probe(args):
    try:
        p = subprocess.run(["adb", "shell", *args], capture_output=True,
                           text=True, timeout=10)
        value = p.stdout.strip()
        if p.returncode or not value or len(value) > 16000:
            return {"status": "unavailable"}
        return {"status": "observed", "value": value}
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return {"status": "unavailable"}

def value(record):
    return record.get("value") if record.get("status") == "observed" else None

def collect(probe=adb_probe):
    records = {k: probe(PROBES[k]) for k in ("device", "vendor_device", "abi")}
    if "ingres" not in (value(records["device"]), value(records["vendor_device"])):
        raise ValueError("device identity not confirmed as ingres")
    if value(records["abi"]) != "arm64-v8a":
        raise ValueError("ARM64 Android ABI not confirmed")
    for key, command in PROBES.items():
        if key not in records:
            records[key] = probe(command)
    # Keep only total RAM; omit changing per-process/system memory accounting.
    mem = value(records["memory"])
    match = re.search(r"^MemTotal:\s+(\d+)\s+kB$", mem or "", re.M)
    records["memory"] = ({"status": "observed", "value": int(match.group(1)), "unit": "KiB"}
                         if match else {"status": "unavailable"})
    return records

def report(records):
    canonical = json.dumps(records, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return {"schema": 1, "platform": "ingres", "scope": "current running Android baseline only",
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "observations_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
            "observations": records,
            "verified_capabilities": [],
            "notes": "Presence is not functionality. No Re:OS or Re:Kernel release gate is passed by this report."}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    if a.output.exists():
        p.error("output already exists")
    try:
        data = report(collect())
    except ValueError as exc:
        p.error(str(exc))
    with a.output.open("x", encoding="utf-8") as f:
        json.dump(data, f, indent=2, ensure_ascii=True)
        f.write("\n")
    print("Baseline observation report written. Review before sharing.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
