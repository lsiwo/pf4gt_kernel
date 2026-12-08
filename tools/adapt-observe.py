#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Re:Adapt read-only Android observations; not an actuator or calibrated input."""
import argparse
import json
from pathlib import Path
import re
import runpy
import time
from datetime import datetime, timezone

COMMAND = r"""
emit() {
    [ -r "$1" ] || return 0
    v="$(cat "$1" 2>/dev/null)" || return 0
    printf '%s\t%s\n' "$1" "$v"
}
for p in /sys/devices/system/cpu/cpufreq/policy[0-9]*; do
    [ -d "$p" ] || continue
    for n in related_cpus scaling_available_frequencies scaling_min_freq scaling_max_freq scaling_cur_freq; do emit "$p/$n"; done
done
p=/sys/class/kgsl/kgsl-3d0/devfreq
for n in available_frequencies min_freq max_freq cur_freq; do emit "$p/$n"; done
for p in /sys/class/devfreq/*; do
    [ -d "$p" ] || continue
    for n in name available_frequencies min_freq max_freq cur_freq; do emit "$p/$n"; done
done
"""
THERMAL = "dumpsys thermalservice | grep -E '^ *Thermal Status: [0-6] *$'"
CPU = re.compile(r"/sys/devices/system/cpu/cpufreq/policy[0-9]{1,6}/(related_cpus|scaling_available_frequencies|scaling_min_freq|scaling_max_freq|scaling_cur_freq)")
DEV = re.compile(r"/sys/class/(?:kgsl/kgsl-3d0/devfreq|devfreq/[A-Za-z0-9_.:+-]{1,128})/(name|available_frequencies|min_freq|max_freq|cur_freq)")
MAX_AGE_MS = 2000

def parse_nodes(raw):
    if raw is None:
        return None
    out = {}
    for line in raw.splitlines():
        path, sep, value = line.partition("\t")
        if (not sep or not (CPU.fullmatch(path) or DEV.fullmatch(path))
                or any(x in (".", "..") for x in path.split("/"))
                or path in out or len(value) > 4096
                or (value and not value.isprintable())):
            raise ValueError("invalid or duplicate observation")
        out[path] = value
        if len(out) > 1024:
            raise ValueError("too many observations")
    return out

def thermal_status(raw):
    # A missing or ambiguous status is unknown, never a safety clearance.
    if raw is None:
        return None
    m = re.fullmatch(r" *Thermal Status: ([0-6]) *", raw)
    return int(m[1]) if m else None

def sample(probe, sequence, clock):
    start = clock()
    nodes = parse_nodes(probe(COMMAND, timeout=10))
    middle = clock()
    status = thermal_status(probe(THERMAL, timeout=10))
    end = clock()
    if not start <= middle <= end:
        raise ValueError("monotonic clock regressed")
    return {"sequence": sequence, "start_ms": start,
            "nodes_end_ms": middle, "end_ms": end,
            "collection_ms": end - start,
            "within_collection_window": end - start <= MAX_AGE_MS,
            "nodes": nodes, "android_thermal_status": status,
            "skin_mc": None, "vendor_thermal_ok": None,
            "deadline_us": None, "opp_map_revision": None,
            "telemetry_valid": 0, "recommendation": "fallback"}

def collect(api, count, interval_ms, clock, sleep):
    if type(count) is not int or not 1 <= count <= 120:
        raise ValueError("samples must be 1..120")
    if type(interval_ms) is not int or not 250 <= interval_ms <= 5000:
        raise ValueError("interval must be 250..5000 ms")
    transport = api["select_transport"]()
    probe = api["bound_probe"](transport)
    before = api["identity"](probe)
    rows = []
    for i in range(count):
        row = sample(probe, i + 1, clock)
        if rows and row["start_ms"] <= rows[-1]["end_ms"]:
            raise ValueError("overlapping or repeated sample clock")
        rows.append(row)
        if i + 1 < count:
            sleep(interval_ms / 1000)
    if before != api["identity"](probe) or transport != api["select_transport"]():
        raise ValueError("ROM identity or transport changed")
    finished = clock()
    if finished < rows[-1]["end_ms"]:
        raise ValueError("monotonic clock regressed")
    for row in rows:
        row["age_at_capture_end_ms"] = finished - row["start_ms"]
    return {"schema": 1, "mode": "shadow_observation_only",
            "identity": before, "timestamp_utc": datetime.now(timezone.utc).isoformat(),
            "clock": "host_monotonic_ms", "samples": rows, "release_ready": False,
            "scope": "Non-atomic raw Android shell observations, not live controller inputs. "
                     "Devfreq devices are unclassified; do not infer DDR or units from name. "
                     "No calibrated skin, vendor clearance, workload deadline or OPP mapping. "
                     "All recommendations intentionally defer to stock."}

def self_test():
    path = "/sys/class/kgsl/kgsl-3d0/devfreq/cur_freq"
    assert parse_nodes(path + "\t400000000") == {path: "400000000"}
    assert parse_nodes(None) is None
    assert parse_nodes("") == {}
    assert thermal_status("Thermal Status: 0") == 0
    assert thermal_status("Thermal Status: 6") == 6
    assert thermal_status(None) is None
    assert thermal_status("Thermal Status: 0\nThermal Status: 1") is None
    assert thermal_status("Thermal Status: 7") is None
    checks = 8
    for raw in [path + "\t1\n" + path + "\t2",
                "/sys/class/devfreq/../cur_freq\t1",
                "/data/foo\t1", path]:
        try:
            parse_nodes(raw)
        except ValueError:
            checks += 1
        else:
            raise AssertionError("invalid node accepted")
    def fake_probe(command, timeout):
        return path + "\t400000000" if command == COMMAND else "Thermal Status: 0"
    row = sample(fake_probe, 1, iter([100, 150, 200]).__next__)
    assert row["telemetry_valid"] == 0 and row["recommendation"] == "fallback"
    assert row["skin_mc"] is None and row["vendor_thermal_ok"] is None
    assert row["within_collection_window"]
    checks += 3
    assert not sample(fake_probe, 2, iter([0, 1000, 2001]).__next__)["within_collection_window"]
    checks += 1
    try:
        sample(fake_probe, 1, iter([100, 90, 110]).__next__)
    except ValueError:
        checks += 1
    else:
        raise AssertionError("clock regression accepted")
    api = {"select_transport": lambda: "1", "bound_probe": lambda _: fake_probe,
           "identity": lambda _: {"device": "ingres"}}
    result = collect(api, 2, 250, iter([0, 1, 2, 252, 253, 254, 260]).__next__,
                     lambda _: None)
    assert [r["age_at_capture_end_ms"] for r in result["samples"]] == [260, 8]
    assert [r["sequence"] for r in result["samples"]] == [1, 2]
    assert not result["release_ready"]
    checks += 3
    bad = dict(api, select_transport=iter(["1", "2"]).__next__)
    try:
        collect(bad, 1, 250, iter([0, 1, 2]).__next__, lambda _: None)
    except ValueError:
        checks += 1
    else:
        raise AssertionError("transport change accepted")
    print(f"{checks} synthetic observation checks passed")

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", nargs="?", type=Path)
    parser.add_argument("--samples", type=int, default=10)
    parser.add_argument("--interval-ms", type=int, default=500)
    parser.add_argument("--self-test", action="store_true")
    args = parser.parse_args()
    if args.self_test:
        self_test()
        return
    if args.output is None or args.output.exists():
        parser.error("a new output path is required")
    try:
        api = runpy.run_path(str(Path(__file__).with_name("probe-rom.py")))
        report = collect(api, args.samples, args.interval_ms,
                         lambda: time.monotonic_ns() // 1_000_000, time.sleep)
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(report, f, indent=2, ensure_ascii=True)
            f.write("\n")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(2, "Observation failed: " + str(exc) + "\n")
    print("Local shadow observations saved; review before sharing. No phone writes.")

if __name__ == "__main__":
    main()
