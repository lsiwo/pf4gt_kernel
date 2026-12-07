#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Re:ABI compare two actual Module.symvers inventories, offline."""
import argparse
import hashlib
import json
from pathlib import Path
import re

KINDS = {"EXPORT_SYMBOL", "EXPORT_SYMBOL_GPL", "EXPORT_UNUSED_SYMBOL",
         "EXPORT_UNUSED_SYMBOL_GPL", "EXPORT_SYMBOL_GPL_FUTURE"}
FIELDS = ("crc", "owner", "kind", "namespace")

def parse(raw):
    result = {}
    for i, line in enumerate(raw.decode("utf-8").splitlines(), 1):
        if not line.strip():
            continue
        parts = line.split("\t")
        if len(parts) != 5:
            raise ValueError(f"line {i}: expected five tab-separated fields")
        crc, symbol, owner, kind, namespace = parts
        if not (re.fullmatch(r"0x[0-9a-fA-F]{8}", crc)
                and re.fullmatch(r"[A-Za-z0-9_.$]+", symbol)
                and owner and not any(c.isspace() or ord(c)<32 for c in owner)
                and kind in KINDS
                and all(32<=ord(c)<127 for c in namespace)):
            raise ValueError(f"line {i}: invalid export")
        if symbol in result:
            raise ValueError(f"duplicate export: {symbol}")
        result[symbol] = dict(zip(FIELDS, (crc.lower(), owner, kind, namespace)))
    if result.get("module_layout", {}).get("owner") != "vmlinux":
        raise ValueError("missing kernel-owned module_layout")
    return result

def compare(baseline, candidate):
    old, new = parse(baseline), parse(candidate)
    removed = sorted(old.keys() - new.keys())
    added = sorted(new.keys() - old.keys())
    changed = []
    counts = dict.fromkeys(FIELDS, 0)
    for symbol in sorted(old.keys() & new.keys()):
        diff = {k: {"baseline": old[symbol][k], "candidate": new[symbol][k]}
                for k in FIELDS if old[symbol][k] != new[symbol][k]}
        if diff:
            changed.append({"symbol": symbol, "changes": diff})
            for k in diff:
                counts[k] += 1
    return {
        "schema": 1,
        "baseline_sha256": hashlib.sha256(baseline).hexdigest(),
        "candidate_sha256": hashlib.sha256(candidate).hexdigest(),
        "baseline_count": len(old), "candidate_count": len(new),
        "unchanged_count": len(old) - len(removed) - len(changed),
        "removed": removed, "added": added, "changed": changed,
        "changed_field_counts": counts,
        "baseline_exports_preserved": not removed and not changed,
        "release_ready": False,
        "scope": "Export table comparison only; not vendor KMI, signatures, runtime or boot validation."
    }

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("candidate", type=Path)
    p.add_argument("--strict", action="store_true", help="reject removal or any changed baseline export")
    a = p.parse_args()
    try:
        r = compare(a.baseline.read_bytes(), a.candidate.read_bytes())
    except (OSError, ValueError) as exc:
        p.exit(2, "Invalid evidence: " + str(exc) + "\n")
    print(json.dumps(r, indent=2))
    return int(a.strict and not r["baseline_exports_preserved"])

if __name__ == "__main__":
    raise SystemExit(main())
