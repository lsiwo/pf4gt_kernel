#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read-only Re:Glacier inventory for the running ingres ROM; no root or tuning."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import runpy
import subprocess
from datetime import datetime, timezone

# Reuse the repository's existing authorized transport and identity checks.
P = runpy.run_path(str(Path(__file__).with_name("probe-rom.py")))
LIMIT = 262144
MAX_FILES = 64
PATH = re.compile(r"/(?:vendor|odm)/etc/(?:[A-Za-z0-9_.+-]+/)?(?:thermal|powerhint|power_hint)[A-Za-z0-9_.+-]*\.(?:conf|xml|json|cfg|txt)", re.I)
SHA = re.compile(r"[0-9a-f]{64}")

# All paths and field names in shell snippets are fixed. Raw values retain
# driver units; thermal zone names are not interpreted as surface temperatures.
NODES = r'''
emit() {
    [ -r "$1" ] || return 0
    v="$(cat "$1" 2>/dev/null)" || return 0
    printf '%s\t%s\n' "$1" "$v"
}
for p in /sys/devices/system/cpu/cpufreq/policy[0-9]*; do
    [ -d "$p" ] || continue
    for n in related_cpus affected_cpus scaling_driver scaling_governor scaling_available_governors scaling_available_frequencies cpuinfo_min_freq cpuinfo_max_freq scaling_min_freq scaling_max_freq scaling_cur_freq; do emit "$p/$n"; done
done
for p in /sys/class/kgsl/kgsl-3d0 /sys/class/kgsl/kgsl-3d0/devfreq; do
    for n in gpuclk min_gpuclk max_gpuclk gpu_available_frequencies available_frequencies governor min_freq max_freq cur_freq; do emit "$p/$n"; done
done
for p in /sys/class/thermal/thermal_zone[0-9]*; do
    [ -d "$p" ] || continue
    for n in type temp mode; do emit "$p/$n"; done
    for f in "$p"/trip_point_*_temp "$p"/trip_point_*_type "$p"/trip_point_*_hyst; do emit "$f"; done
done
for p in /sys/class/thermal/cooling_device[0-9]*; do
    [ -d "$p" ] || continue
    for n in type cur_state max_state; do emit "$p/$n"; done
done
'''
INVENTORY = r'''
for d in /vendor/etc /vendor/etc/thermal /vendor/etc/power /odm/etc /odm/etc/thermal /odm/etc/power; do
    [ -d "$d" ] || continue
    for f in "$d"/thermal* "$d"/powerhint* "$d"/power_hint*; do
        [ -f "$f" ] && [ -r "$f" ] || continue
        h="$(sha256sum "$f" 2>/dev/null)" || continue
        printf '%s\t%s\n' "$f" "${h%% *}"
    done
done
'''
NODE = re.compile(r"/sys/(?:devices/system/cpu/cpufreq/policy[0-9]+/[a-z_]+|class/kgsl/kgsl-3d0/(?:devfreq/)?[a-z_]+|class/thermal/(?:thermal_zone|cooling_device)[0-9]+/(?:[a-z_]+|trip_point_[0-9]+_(?:temp|type|hyst)))")

def parse_nodes(raw):
    if raw is None:
        return None
    out = {}
    for line in raw.splitlines():
        p, sep, value = line.partition("\t")
        if not sep or not NODE.fullmatch(p) or p in out or len(value) > 4096 or (value and not value.isprintable()):
            raise ValueError("invalid or duplicate node")
        out[p] = value
        if len(out) > 8192:
            raise ValueError("too many nodes")
    return out

def parse_inventory(raw):
    if raw is None:
        return None
    out = {}
    for line in raw.splitlines():
        p, sep, digest = line.partition("\t")
        if not sep or not PATH.fullmatch(p):
            continue  # Non-allowlisted names are intentionally excluded.
        if any(x in (".", "..") for x in p.split("/")) or not SHA.fullmatch(digest) or p in out:
            raise ValueError("invalid config inventory")
        out[p] = digest
        if len(out) > MAX_FILES:
            raise ValueError("too many configurations")
    return out

def config_bytes(transport, path, digest):
    if not PATH.fullmatch(path) or any(x in (".", "..") for x in path.split("/")) or not SHA.fullmatch(digest):
        raise ValueError("unsafe config path or digest")
    try:
        # Validated path contains no shell metacharacters or whitespace.
        p = subprocess.run([*P["adb_prefix"](transport), "exec-out",
                            "head", "-c", str(LIMIT + 1), path],
                           capture_output=True, timeout=20, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return {"status": "unavailable"}
    if p.returncode or len(p.stdout) > LIMIT:
        return {"status": "unavailable_or_oversize"}
    if hashlib.sha256(p.stdout).hexdigest() != digest:
        return {"status": "digest_mismatch"}
    try:
        value = p.stdout.decode("utf-8")
    except UnicodeError:
        return {"status": "not_utf8"}
    if "\x00" in value:
        return {"status": "not_text"}
    return {"status": "observed", "text": value}

def collect(transport, include_configs=False):
    probe = P["bound_probe"](transport)
    before = P["identity"](probe)
    nodes = parse_nodes(probe(NODES, timeout=60))
    configs = parse_inventory(probe(INVENTORY, timeout=60))
    observations = []
    for path, digest in sorted((configs or {}).items()):
        entry = {"path": path, "sha256": digest}
        if include_configs:
            entry.update(config_bytes(transport, path, digest))
        observations.append(entry)
    if before != P["identity"](probe) or transport != P["select_transport"]():
        raise ValueError("ROM identity or transport changed")
    if configs != parse_inventory(probe(INVENTORY, timeout=60)):
        raise ValueError("config inventory changed during collection")
    return {"schema": 1, "identity": before,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "nodes": nodes, "config_inventory_available": configs is not None,
            "configs": observations, "release_ready": False,
            "scope": "Read-only non-atomic shell observations. Missing nodes are unknown. No physical surface-temperature, calibration, hardware safety or performance evidence."}

def self_test():
    h = "a" * 64
    p = "/vendor/etc/thermal-engine.conf"
    assert parse_inventory(p + "\t" + h) == {p: h}
    assert parse_inventory(None) is None
    assert parse_inventory("/data/local/tmp/thermal.conf\t" + h) == {}
    n = "/sys/class/thermal/thermal_zone0/temp"
    assert parse_nodes(n + "\t45000") == {n: "45000"}
    assert parse_nodes(None) is None
    assert parse_nodes("") == {}
    assert parse_nodes("/sys/devices/system/cpu/cpufreq/policy0/affected_cpus\t") == {"/sys/devices/system/cpu/cpufreq/policy0/affected_cpus": ""}
    for fn, raw in [(parse_nodes, n + "\t1\n" + n + "\t2"),
                    (parse_nodes, "/data/local/tmp/foo\t1"),
                    (parse_inventory, p + "\tbad"),
                    (parse_inventory, p + "\t" + h + "\n" + p + "\t" + h)]:
        try:
            fn(raw)
        except ValueError:
            continue
        raise AssertionError("invalid input accepted")
    print("11 parser checks passed")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path)
    parser.add_argument("--include-configs", action="store_true", help="Include readable, SHA256-checked thermal/power configuration text. Review before sharing.")
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if args.output is None or args.output.exists():
        parser.error("a new output path is required")
    try:
        result = collect(P["select_transport"](), args.include_configs)
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=True)
            f.write("\n")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(2, "Observation failed: " + str(exc) + "\n")
    print("Local inventory saved; review before sharing. No phone writes.")

if __name__ == "__main__":
    main()
