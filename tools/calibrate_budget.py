#!/usr/bin/env python3
"""Build provisional shadow profiles from normalized, reviewed trial summaries."""
import argparse
import hashlib
import json
from pathlib import Path

DOMAINS = 5
U32 = 2**32 - 1
CONTEXT_FIELDS = ("device", "rom", "kernel", "workload", "graphics", "refresh",
                  "ambient", "cooling", "charging", "opp_map_revision")

def number(value, low=0, high=U32):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"invalid integer {value!r}, expected {low}..{high}")
    return value

def nonempty(value):
    if not isinstance(value, str) or not value.strip():
        raise ValueError("nonempty string required")
    return value

def context_id(context):
    if not isinstance(context, dict) or set(context) != set(CONTEXT_FIELDS):
        raise ValueError("exact context fields required")
    for value in context.values():
        nonempty(value)
    if context["device"] != "ingres":
        raise ValueError("unsupported device")
    raw = json.dumps(context, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    digest = hashlib.sha256(raw.encode()).hexdigest()
    ident = int(digest[:8], 16)
    if not ident:
        raise ValueError("reserved context identifier")
    return ident, digest

def vector(value):
    if not isinstance(value, list) or len(value) != DOMAINS:
        raise ValueError("five ordered OPP indices required")
    return tuple(number(x) for x in value)

def calibrate(data):
    ident, digest = context_id(data["context"])
    if data["kind"] not in ("synthetic", "reviewed_measurements"):
        raise ValueError("explicit provenance kind required")
    margins = data["margins"]
    latency_margin = number(margins["p99_us"], 1)
    energy_margin = number(margins["energy_uj"], 1)
    temperature_margin = number(margins["skin_mc"], 1, 20000)
    groups = {}
    seen = set()
    for trial in data["trials"]:
        name = nonempty(trial["run_id"])
        if name in seen:
            raise ValueError("duplicate run_id")
        seen.add(name)
        nonempty(trial["evidence"])
        profile = number(trial["profile_id"], 1)
        opp = vector(trial["opp"])
        role = trial["role"]
        if role not in ("train", "holdout"):
            raise ValueError("unknown trial role")
        duration = number(trial["duration_ms"], 180000)
        start = number(trial["skin_start_mc"], -20000, 40000)
        peak = number(trial["skin_peak_mc"], start, 150000)
        p99 = number(trial["p99_us"], 1)
        energy = number(trial["energy_uj_per_frame"], 1)
        if trial["valid"] is not True:
            raise ValueError("invalid trial cannot be silently discarded")
        g = groups.setdefault(profile, {"opp": opp, "train": [], "holdout": []})
        if g["opp"] != opp:
            raise ValueError("profile OPP map changed")
        g[role].append((duration, start, peak, p99, energy))
    if not groups or len(groups) > 256:
        raise ValueError("expected 1..256 profiles")
    profiles, rejected = [], []
    for pid, g in sorted(groups.items()):
        train, holdout = g["train"], g["holdout"]
        if len(train) < 3 or not holdout:
            rejected.append({"id": pid, "reason": "need 3 training runs and >=1 holdout"})
            continue
        lo, hi = min(t[1] for t in train), max(t[1] for t in train)
        horizon = min(t[0] for t in train)
        peak = max(t[2] for t in train) + temperature_margin
        p99 = max(t[3] for t in train) + latency_margin
        energy = max(t[4] for t in train) + energy_margin
        if peak > 40000 or p99 > U32 or energy > U32:
            rejected.append({"id": pid, "reason": "bounds exceed shadow target or integer range"})
            continue
        # Held-out runs must cover at least the claimed horizon and lie in the fitted range.
        if any(t[0] < horizon or not lo <= t[1] <= hi or
               t[2] > peak or t[3] > p99 or t[4] > energy for t in holdout):
            rejected.append({"id": pid, "reason": "holdout exceeded provisional bounds"})
            continue
        profiles.append(dict(id=pid, context=ident, opp=list(g["opp"]),
                             repeats=len(train), horizon_ms=horizon,
                             p99_us_upper=p99, energy_uj_upper=energy,
                             skin_mc_upper=peak, skin_start_min_mc=lo,
                             skin_start_max_mc=hi))
    return dict(schema=1, mode="shadow_only", kind=data["kind"],
                context_sha256=digest, context_id=ident, profiles=profiles,
                rejected=rejected)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("input", type=Path)
    p.add_argument("output", type=Path)
    a = p.parse_args()
    result = calibrate(json.loads(a.input.read_text()))
    with a.output.open("x") as f:
        json.dump(result, f, indent=2, allow_nan=False)
        f.write("\n")
    print(f"{len(result['profiles'])} provisional profiles; {len(result['rejected'])} rejected")
    print("Observed trial bounds, not guaranteed predictions; no hardware control.")
    return 0 if result["profiles"] else 2

if __name__ == "__main__":
    raise SystemExit(main())
