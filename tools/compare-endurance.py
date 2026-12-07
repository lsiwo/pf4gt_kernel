#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Offline, conservative comparison of matched 180-minute endurance trials."""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re

DURATION = 10800
MAX_GAP = 10
REPEATS = 3
CONTEXT = ("device", "rom", "game_version", "scene", "resolution", "quality",
           "fps_limit", "brightness", "refresh_rate", "network", "case",
           "surface_method", "energy_method", "frame_method")

def require(condition, message):
    if not condition:
        raise ValueError(message)

def number(value):
    result = float(value)
    require(math.isfinite(result), "non-finite sample")
    return result

def csv_rows(root, record, fields):
    require(isinstance(record, dict), "invalid file record")
    rel = record["path"]
    require(isinstance(rel, str) and not Path(rel).is_absolute(), "invalid relative path")
    path = (root / rel).resolve()
    require(path.is_relative_to(root) and path.is_file(), "file outside bundle or missing")
    digest = record["sha256"]
    require(isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest), "invalid SHA256")
    raw = path.read_bytes()
    require(hashlib.sha256(raw).hexdigest() == digest, "file hash mismatch")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""))
    require(tuple(reader.fieldnames or ()) == fields, "unexpected CSV columns")
    rows = []
    for row in reader:
        require(None not in row and all(v is not None for v in row.values()), "invalid CSV row")
        rows.append(tuple(number(row[k]) for k in fields))
    return rows

def percentile(values, fraction):
    require(bool(values), "empty frame intervals")
    ordered = sorted(values)
    return ordered[math.ceil(len(ordered) * fraction) - 1]

def summarize(samples, frames, uncertainty):
    require(len(samples) >= 2 and samples[0][0] == 0 and samples[-1][0] == DURATION,
            "samples must cover exact 180 minutes")
    require(0 <= uncertainty <= 2, "invalid declared temperature uncertainty")
    require(samples[0][3] == 0, "energy counter must start at zero")
    for i, (t, ambient, surface, energy) in enumerate(samples):
        require(20 <= ambient <= 24 and -20 <= surface <= 100 and energy >= 0,
                "measurement outside protocol bounds")
        if i:
            prev = samples[i-1]
            require(0 < t-prev[0] <= MAX_GAP, "missing or unordered telemetry interval")
            require(energy >= prev[3], "energy counter decreased")
    require(len(frames) >= 2, "insufficient presented frame timestamps")
    previous = 0.0
    intervals = []
    last_hour_frames = 0
    for (t,) in frames:
        require(previous < t <= DURATION, "invalid presented frame order or range")
        intervals.append((t-previous)*1000)
        previous = t
        # Last hour is the half-open-at-start window (7200, 10800].
        if t > DURATION - 3600:
            last_hour_frames += 1
    # Include the terminal no-frame period as a conservative latency bound.
    if previous < DURATION:
        intervals.append((DURATION-previous)*1000)
    require(samples[-1][3] > 0, "nonpositive total energy")
    # Integrate the ambient observations over time rather than weighting
    # a densely sampled segment more than a sparsely sampled one.
    ambient_integral = math.fsum(
        (b[0]-a[0])*(a[1]+b[1])/2 for a,b in zip(samples,samples[1:]))
    stalls = {}
    for threshold in (100, 250, 1000):
        # Strictly greater than threshold; excess time avoids counting the
        # whole interval as a freeze. Include boundary gaps as observations.
        excess = [v-threshold for v in intervals if v>threshold]
        stalls[str(threshold)] = {"count": len(excess),
                                  "excess_ms": math.fsum(excess)}
    return {
        "surface_peak_c": max(r[2] for r in samples),
        "surface_upper_c": max(r[2] for r in samples) + uncertainty,
        "initial_surface_c": samples[0][2],
        "ambient_mean_c": ambient_integral/DURATION,
        "fps": len(frames)/DURATION,
        "last_hour_fps": last_hour_frames/3600,
        "p95_ms": percentile(intervals, .95),
        "p99_ms": percentile(intervals, .99),
        "max_frame_gap_ms": max(intervals),
        "stall_diagnostics": stalls,
        "total_energy_j": samples[-1][3],
        "mean_power_w": samples[-1][3]/DURATION,
        "energy_j_per_frame": samples[-1][3]/len(frames),
    }

def evaluate(bundle_path):
    root = bundle_path.resolve().parent
    data = json.loads(bundle_path.read_text())
    require(data.get("schema") == 1, "unsupported schema")
    require(data.get("kind") in ("physical", "synthetic"), "explicit data kind required")
    context = data["context"]
    require(isinstance(context, dict) and set(context) == set(CONTEXT)
            and all(isinstance(v, str) and v.strip() for v in context.values()), "incomplete context")
    require(context["device"] == "ingres", "wrong target")
    require(data.get("external_cooling") is False and data.get("charging") is False,
            "external cooling and charging are prohibited")
    require(data.get("surface_measurement") == "external_interval_max",
            "internal sensor proxy is not acceptable")
    require(isinstance(data.get("calibration_reference"), str)
            and data["calibration_reference"].strip(), "calibration reference required")
    uncertainty = number(data["surface_uncertainty_c"])
    kernels = data["kernels"]
    require(set(kernels) == {"baseline", "candidate"} and all(
        isinstance(v, str) and re.fullmatch(r"[a-f0-9]{40,64}", v) for v in kernels.values())
        and kernels["baseline"] != kernels["candidate"], "distinct exact kernel identifiers required")
    pairs = data["pairs"]
    require(isinstance(pairs, list) and len(pairs) == REPEATS, "exactly three predeclared pairs required")
    seen = set()
    seen_samples, seen_frames = set(), set()
    results = []
    for i, pair in enumerate(pairs, 1):
        require(set(pair) == {"baseline", "candidate"}, "invalid pair")
        rows = {}
        for role in ("baseline", "candidate"):
            run = pair[role]
            require(run["kernel"] == kernels[role], "kernel mismatch")
            require(run.get("completed_without_failure") is True, "failed or unconfirmed run")
            samples = csv_rows(root, run["samples"], ("elapsed_s", "ambient_c", "surface_max_c", "energy_j"))
            frames = csv_rows(root, run["frames"], ("presented_s",))
            # Disallow identical full traces reused as independent runs.
            identity = (run["samples"]["sha256"], run["frames"]["sha256"])
            require(identity not in seen, "duplicate trial trace")
            seen.add(identity)
            if data["kind"] == "physical":
                require(identity[0] not in seen_samples, "reused physical sample trace")
                require(identity[1] not in seen_frames, "reused physical frame trace")
                seen_samples.add(identity[0])
                seen_frames.add(identity[1])
            rows[role] = summarize(samples, frames, uncertainty)
        b, c = rows["baseline"], rows["candidate"]
        require(abs(b["initial_surface_c"]-c["initial_surface_c"]) <= .5,
                "pair initial surface mismatch")
        require(abs(b["ambient_mean_c"]-c["ambient_mean_c"]) <= 1,
                "pair ambient mismatch")
        checks = {
            "TH-01": c["surface_upper_c"] <= 40,
            "PERF-01": c["fps"] >= b["fps"] and c["last_hour_fps"] >= b["last_hour_fps"]
                       and c["p95_ms"] <= b["p95_ms"] and c["p99_ms"] <= b["p99_ms"],
            "EN-01": c["energy_j_per_frame"] <= b["energy_j_per_frame"],
        }
        diagnostics = {
            "max_frame_gap_no_worse": c["max_frame_gap_ms"] <= b["max_frame_gap_ms"],
            "total_energy_no_worse": c["total_energy_j"] <= b["total_energy_j"],
            "stall_thresholds": {k: {
                "count_no_worse": c["stall_diagnostics"][k]["count"] <= b["stall_diagnostics"][k]["count"],
                "excess_no_worse": c["stall_diagnostics"][k]["excess_ms"] <= b["stall_diagnostics"][k]["excess_ms"]
            } for k in ("100","250","1000")},
        }
        results.append({"pair": i, **rows, "numerical_checks": checks,
                        "supplementary_diagnostics": diagnostics})
    summary = {k: all(p["numerical_checks"][k] for p in results) for k in ("TH-01", "PERF-01", "EN-01")}
    ranges = {role: {key: [min(p[role][key] for p in results), max(p[role][key] for p in results)]
                     for key in ("fps", "last_hour_fps", "p95_ms", "p99_ms", "energy_j_per_frame", "surface_upper_c",
                                 "max_frame_gap_ms", "total_energy_j", "mean_power_w")}
              for role in ("baseline", "candidate")}
    return {"data_kind": data["kind"], "pairs": results, "repeat_ranges": ranges,
            "all_pairs_numerical_checks": summary, "release_gates_passed": [],
            "scope": "offline arithmetic only; physical provenance, calibration, independence, stability and release review not authenticated"}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    try:
        result = evaluate(args.bundle)
    except (ValueError, KeyError, TypeError, OSError, csv.Error) as exc:
        parser.exit(2, "Invalid evidence: " + str(exc) + "\n")
    print(json.dumps(result, indent=2, allow_nan=False))
    return 0 if all(result["all_pairs_numerical_checks"].values()) else 1

if __name__ == "__main__":
    raise SystemExit(main())
