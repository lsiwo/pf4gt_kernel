#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Re:Probe: read-only ROM identity and recursive visible vendor module evidence."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "sources/ingres-rom-reference.lock.json"
ROOTS = ("/vendor/lib/modules", "/vendor_dlkm/lib/modules",
         "/odm/lib/modules", "/odm_dlkm/lib/modules", "/system_dlkm/lib/modules")
IDENTITY = {
    "device": "getprop ro.product.device",
    "vendor_device": "getprop ro.product.vendor.device",
    "abi": "getprop ro.product.cpu.abi",
    "android": "getprop ro.build.version.release",
    "sdk": "getprop ro.build.version.sdk",
    "rom_fingerprint": "getprop ro.build.fingerprint",
    "vendor_fingerprint": "getprop ro.vendor.build.fingerprint",
    "kernel_release": "uname -r",
}
MODULE_NAME = re.compile(r"[A-Za-z0-9_.+-]+\.ko(?:\.(?:xz|zst|gz))?")
PATH_COMPONENT = re.compile(r"[A-Za-z0-9_.+-]+")
LOADED_NAME = re.compile(r"[A-Za-z0-9_]+")
SHA256 = re.compile(r"[a-f0-9]{64}")

# Fixed read-only commands; never interpolate remote output into commands.
# find does not follow symlink directories by default. Every root has an
# explicit SCAN result so an inaccessible recursive walk cannot look empty.
MODULE_COMMAND = """
for d in /vendor/lib/modules /vendor_dlkm/lib/modules /odm/lib/modules /odm_dlkm/lib/modules /system_dlkm/lib/modules; do
    if [ ! -d "$d" ] || [ ! -r "$d" ] || [ ! -x "$d" ]; then
        printf 'ROOT\\t%s\\tunavailable\\n' "$d"
        printf 'SCAN\\t%s\\tunavailable\\n' "$d"
        continue
    fi
    printf 'ROOT\\t%s\\tvisible\\n' "$d"
    found="$(find "$d" -type f \\( -name '*.ko' -o -name '*.ko.xz' -o -name '*.ko.zst' -o -name '*.ko.gz' \\) -print 2>/dev/null)" || {
        printf 'SCAN\\t%s\\tunavailable\\n' "$d"
        continue
    }
    printf 'SCAN\\t%s\\tcomplete\\n' "$d"
    if [ -n "$found" ]; then
        printf '%s\\n' "$found" | while IFS= read -r f; do
            [ -n "$f" ] || continue
            case "$f" in "$d"/*) ;; *) continue ;; esac
            if [ -r "$f" ] && hash="$(sha256sum "$f" 2>/dev/null)"; then
                printf 'FILE\\t%s\\t%s\\n' "$f" "$(printf '%s' "$hash" | cut -c 1-64)"
            else
                printf 'FILE\\t%s\\tunavailable\\n' "$f"
            fi
        done
    fi
done
"""
LOADED_COMMAND = "if [ -r /proc/modules ]; then awk '{print $1}' /proc/modules; else exit 1; fi"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def transport_from_devices(raw):
    """Select exactly one authorized transport, without retaining its serial."""
    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    require(bool(lines) and lines[0] == "List of devices attached",
            "unexpected adb devices output")
    require(len(lines) == 2, "connect exactly one authorized ADB device")
    fields = lines[1].split()
    require(len(fields) >= 3 and fields[1] == "device",
            "ADB device is not authorized or online")
    matches = [f.removeprefix("transport_id:") for f in fields[2:]
               if f.startswith("transport_id:")]
    require(len(matches) == 1 and re.fullmatch(r"[1-9][0-9]{0,18}", matches[0]),
            "ADB transport ID unavailable; use recent platform-tools")
    return matches[0]


def select_transport():
    try:
        p = subprocess.run(["adb", "devices", "-l"], capture_output=True,
                           timeout=15, check=False)
        require(p.returncode == 0 and len(p.stdout) <= 65536,
                "ADB device enumeration failed")
        return transport_from_devices(p.stdout.decode("utf-8"))
    except (OSError, UnicodeError, subprocess.TimeoutExpired) as exc:
        raise ValueError("ADB device enumeration failed") from exc


def adb_prefix(transport):
    require(isinstance(transport, str) and re.fullmatch(r"[1-9][0-9]{0,18}", transport),
            "invalid ADB transport ID")
    return ["adb", "-t", transport]


def bound_probe(transport):
    adb_prefix(transport)
    return lambda command, timeout=15: adb(command, timeout, transport)


def adb(command, timeout=15, transport=None):
    try:
        prefix = adb_prefix(transport) if transport is not None else ["adb"]
        p = subprocess.run([*prefix, "shell", command], capture_output=True,
                           timeout=timeout, check=False)
        if p.returncode or len(p.stdout) > 2_000_000:
            return None
        return p.stdout.decode("utf-8").replace("\r\n", "\n").strip("\n")
    except (OSError, UnicodeError, subprocess.TimeoutExpired):
        return None


def identity(probe):
    result = {}
    for key, command in IDENTITY.items():
        raw = probe(command)
        if raw is not None:
            raw = raw.strip()
            require(len(raw) <= 512 and all(32 <= ord(c) <= 126 for c in raw),
                    "malformed identity: " + key)
        result[key] = raw or None
    require("ingres" in (result["device"], result["vendor_device"]), "ingres not confirmed")
    require(result["abi"] == "arm64-v8a", "ARM64 ABI not confirmed")
    require(result["kernel_release"] and result["rom_fingerprint"],
            "running kernel and ROM fingerprint required")
    require(result["android"] and result["sdk"], "Android version not observed")
    return result


def module_path_root(path):
    """Return the exact allowed root for a safe direct or nested module path."""
    if not isinstance(path, str):
        return None
    for root in ROOTS:
        prefix = root + "/"
        if not path.startswith(prefix):
            continue
        parts = path[len(prefix):].split("/")
        if not parts or any(part in ("", ".", "..") for part in parts):
            return None
        if any(not PATH_COMPONENT.fullmatch(part) for part in parts[:-1]):
            return None
        if not MODULE_NAME.fullmatch(parts[-1]):
            return None
        return root
    return None


def module_rows(raw):
    if raw is None:
        return {"status": "unavailable", "roots": {}, "scans": {}, "files": []}
    roots, scans, files = {}, {}, {}
    for line in raw.splitlines():
        fields = line.split("\t")
        require(len(fields) == 3, "malformed module inventory")
        tag, path, value = fields
        if tag == "ROOT":
            require(path in ROOTS and path not in roots and value in ("visible", "unavailable"),
                    "unexpected module root")
            roots[path] = value
        elif tag == "SCAN":
            require(path in ROOTS and path not in scans
                    and value in ("complete", "unavailable"),
                    "unexpected module scan status")
            scans[path] = value
        elif tag == "FILE":
            root = module_path_root(path)
            require(root is not None and roots.get(root) == "visible"
                    and scans.get(root) == "complete" and path not in files,
                    "invalid or duplicate module path")
            require(value == "unavailable" or SHA256.fullmatch(value), "invalid module digest")
            files[path] = None if value == "unavailable" else value
        else:
            raise ValueError("unexpected module inventory record")
    require(set(roots) == set(ROOTS) and set(scans) == set(ROOTS),
            "incomplete module-root observations")
    for root in ROOTS:
        if roots[root] == "unavailable":
            require(scans[root] == "unavailable", "inconsistent unavailable root scan")
    complete = all(roots[root] == "unavailable" or scans[root] == "complete"
                   for root in ROOTS)
    return {"status": "observed" if complete else "partial", "roots": roots,
            "scans": scans,
            "files": [{"path": p, "sha256": h} for p, h in sorted(files.items())]}


def loaded_rows(raw):
    if raw is None:
        return {"status": "unavailable", "names": []}
    names = raw.splitlines()
    require(all(LOADED_NAME.fullmatch(n) for n in names)
            and len(names) == len(set(names)), "invalid loaded module names")
    return {"status": "observed", "names": sorted(names)}


def collect(probe=adb, ref=None):
    if ref is None:
        ref = json.loads(LOCK.read_text())
    require(ref.get("schema") == 1 and ref.get("device") == "ingres", "wrong reference")
    before = identity(probe)
    inventory = module_rows(probe(MODULE_COMMAND, timeout=300))
    loaded = loaded_rows(probe(LOADED_COMMAND))
    require(before == identity(probe), "ROM identity changed during observation")
    reference = ref["archive"]["release"]
    payload = {"identity": before, "module_inventory": inventory, "loaded_modules": loaded,
               "reference_release": reference,
               "reference_release_string_matches": before["kernel_release"] == reference,
               "reference_binary_matches": None}
    canonical = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return {"schema": 1, "device": "ingres", "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "evidence": payload, "evidence_sha256": hashlib.sha256(canonical.encode()).hexdigest(),
            "release_ready": False,
            "scope": "Read-only observations; recursive scans cover visible configured roots only. No attestation of binary identity, full device inventory, provider loading, KMI, or compatibility."}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output already exists")
    try:
        transport = select_transport()
        result = collect(bound_probe(transport))
        require(select_transport() == transport, "ADB transport changed during observation")
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=True)
            f.write("\n")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(2, "Observation failed: " + str(exc) + "\n")
    print("Local ROM evidence saved. Review fingerprints and module inventory before sharing.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
