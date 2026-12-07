#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare selected reference kernel configuration with a candidate; no flash or KMI claim."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "sources/ingres-rom-reference.lock.json"
SET = re.compile(r"(CONFIG_[A-Za-z0-9_]+)=(.*)")
UNSET = re.compile(r"# (CONFIG_[A-Za-z0-9_]+) is not set")

def parse_config(text):
    result = {}
    for line in text.splitlines():
        m = SET.fullmatch(line)
        n = UNSET.fullmatch(line)
        if not (m or n):
            if line.startswith("CONFIG_"):
                raise ValueError("malformed config line")
            continue
        key, value = m.groups() if m else (n.group(1), "n")
        if key in result:
            raise ValueError("duplicate config key: " + key)
        result[key] = value
    if not result:
        raise ValueError("empty configuration")
    return result

def compare(cfg, ref):
    if ref.get("schema") != 1 or ref.get("device") != "ingres":
        raise ValueError("unsupported reference")
    selected = ref["selected_config"]
    if not selected or set(selected) & set(ref["review_only_config"]):
        raise ValueError("invalid reference")
    def rows(expected):
        return [{"key": k, "reference": v, "candidate": cfg.get(k),
                 "status": "match" if cfg.get(k) == v else
                           "unobserved" if k not in cfg else "different"}
                for k, v in sorted(expected.items())]
    critical = rows(selected)
    review = rows(ref["review_only_config"])
    mismatches = [x for x in critical if x["status"] != "match"]
    return {"selected_count": len(critical),
            "matched": len(critical) - len(mismatches),
            "selected_config_matches": not mismatches,
            "differences": mismatches, "review_only": review,
            "release_ready": False,
            "scope": "Selected config equality only; no source equivalence, KMI, ROM, root, security or boot certification."}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("config", type=Path)
    p.add_argument("--strict", action="store_true", help="reject selected differences; still not release approval")
    a = p.parse_args()
    try:
        raw = a.config.read_bytes()
        result = compare(parse_config(raw.decode("utf-8")), json.loads(LOCK.read_text()))
        result["candidate_config_sha256"] = hashlib.sha256(raw).hexdigest()
    except (OSError, ValueError, KeyError, TypeError) as exc:
        p.exit(2, str(exc) + "\n")
    print(json.dumps(result, indent=2))
    return 1 if a.strict and not result["selected_config_matches"] else 0

if __name__ == "__main__":
    sys.exit(main())
