#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare matched ThinLTO diagnostic artifacts; never release approval."""
import argparse
import importlib.util
import json
from pathlib import Path
import re

spec = importlib.util.spec_from_file_location("paired", Path(__file__).with_name("compare-510-builds.py"))
paired = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paired)

DELTA = {"CONFIG_LTO_CLANG_FULL": ["y", "n"], "CONFIG_LTO_CLANG_THIN": ["n", "y"]}

def manifest(root, variant, expected_thin):
    m = json.loads(paired.read(root, "lto-delta.json", 65536))
    paired.require(isinstance(m, dict) and type(m.get("schema")) is int
                   and m["schema"] == 1 and m.get("release_ready") is False,
                   "invalid LTO delta manifest")
    paired.require(m.get("variant") == variant, "wrong variant: " + variant)
    paired.require(m.get("delta") == DELTA, "unexpected LTO delta")
    for key in ("full_sha256", "thin_sha256"):
        value = m.get(key)
        paired.require(isinstance(value, str) and re.fullmatch(r"[a-f0-9]{64}", value),
                       "invalid " + key)
    paired.require(m["thin_sha256"] == expected_thin, "ThinLTO config hash mismatch")
    paired.require(m["full_sha256"] != m["thin_sha256"], "LTO config did not change")
    return m

def compare(baseline, candidate):
    result = paired.compare(baseline, candidate)
    a = manifest(baseline, "baseline", result["baseline_config_sha256"])
    b = manifest(candidate, "candidate", result["candidate_config_sha256"])
    result.update(lane="thinlto_research", baseline_full_config_sha256=a["full_sha256"],
                  candidate_full_config_sha256=b["full_sha256"],
                  reference_config_hashes_match=a["full_sha256"] == b["full_sha256"],
                  lto_delta=DELTA)
    result["screen_passed"] = result["screen_passed"] and result["reference_config_hashes_match"]
    result["scope"] = ("Reported configuration hashes, exact reported LTO choice delta and ThinLTO "
                       "export preservation only; no independent config/Image byte verification, "
                       "Full LTO equivalence, vendor KMI or device boot certification.")
    return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("candidate", type=Path)
    a = p.parse_args()
    try:
        r = compare(a.baseline, a.candidate)
    except (OSError, ValueError, TypeError) as exc:
        p.exit(2, "Invalid ThinLTO evidence: " + str(exc) + "\n")
    print(json.dumps(r, indent=2))
    return 0 if r["screen_passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
