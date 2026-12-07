#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Re:Sense offline battery telemetry estimate; not calibrated external evidence."""
import argparse
import csv
import hashlib
import io
import json
import math
from pathlib import Path

FIELDS = ("elapsed_s", "skin_zone", "skin_c", "battery_c",
          "current_ua", "voltage_uv", "status")

def require(condition, message):
    if not condition:
        raise ValueError(message)

def finite(value):
    v = float(value)
    require(math.isfinite(v), "non-finite sample")
    return v

def analyze(raw, discharge_sign, max_gap=15.0):
    require(discharge_sign in (-1, 1), "explicit discharge current convention required")
    require(math.isfinite(max_gap) and 0 < max_gap <= 60, "invalid max gap")
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8"), newline=""))
    require(tuple(reader.fieldnames or ()) == FIELDS, "unexpected telemetry columns")
    rows = []
    zone = None
    for i, row in enumerate(reader, 2):
        require(None not in row and all(v is not None for v in row.values()),
                f"line {i}: invalid CSV row")
        t, skin, battery, current, voltage = (
            finite(row[k]) for k in ("elapsed_s", "skin_c", "battery_c",
                                     "current_ua", "voltage_uv"))
        require(t >= 0 and -20 <= skin <= 150 and -20 <= battery <= 100,
                f"line {i}: implausible measurement")
        require(row["status"] == "Discharging", f"line {i}: not confirmed discharging")
        require(0 < voltage <= 20_000_000 and 0 <= current*discharge_sign <= 30_000_000,
                f"line {i}: invalid battery current sign or voltage")
        require(current.is_integer() and voltage.is_integer(),
                f"line {i}: expected integer micro-units")
        require(bool(row["skin_zone"].strip()), f"line {i}: missing zone")
        if zone is None:
            zone = row["skin_zone"]
        require(zone == row["skin_zone"], f"line {i}: thermal zone changed")
        if rows:
            require(0 < t-rows[-1][0] <= max_gap, f"line {i}: unordered or missing samples")
        rows.append((t, skin, battery, current*discharge_sign*voltage*1e-12))
    require(len(rows) >= 2, "at least two valid observations required")
    duration = rows[-1][0] - rows[0][0]
    energy = math.fsum((b[0]-a[0])*(a[3]+b[3])/2 for a,b in zip(rows,rows[1:]))
    require(energy > 0 and math.isfinite(energy), "nonpositive or invalid estimated energy")
    return {
        "schema": 1, "input_sha256": hashlib.sha256(raw).hexdigest(),
        "samples": len(rows), "observed_start_s": rows[0][0],
        "observed_end_s": rows[-1][0], "observed_duration_s": duration,
        "max_gap_s": max(b[0]-a[0] for a,b in zip(rows,rows[1:])),
        "skin_zone": zone, "internal_skin_peak_c": max(r[1] for r in rows),
        "battery_peak_c": max(r[2] for r in rows),
        "estimated_energy_j": energy, "estimated_energy_wh": energy/3600,
        "estimated_mean_power_w": energy/duration,
        "discharge_current_sign": discharge_sign,
        "release_ready": False,
        "scope": "Battery-gauge estimate over observed timestamps only; no external surface or energy calibration, no continuous discharge attestation, no release gate."
    }

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("telemetry", type=Path)
    p.add_argument("--discharge-sign", required=True, choices=["negative","positive"],
                   help="Verified sign convention of current_now while discharging")
    p.add_argument("--max-gap", type=float, default=15)
    a = p.parse_args()
    try:
        report = analyze(a.telemetry.read_bytes(),
                         -1 if a.discharge_sign=="negative" else 1, a.max_gap)
    except (OSError, ValueError, TypeError, csv.Error) as exc:
        p.exit(2, "Invalid telemetry: " + str(exc) + "\n")
    print(json.dumps(report, indent=2, allow_nan=False))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
