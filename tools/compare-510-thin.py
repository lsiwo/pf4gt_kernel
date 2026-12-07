#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare matched ThinLTO diagnostic artifacts; never release approval."""
import argparse
import importlib.util
import hashlib
import json
from pathlib import Path
import re

spec = importlib.util.spec_from_file_location("paired", Path(__file__).with_name("compare-510-builds.py"))
paired = importlib.util.module_from_spec(spec)
spec.loader.exec_module(paired)

build_spec = importlib.util.spec_from_file_location("thinbuild", Path(__file__).with_name("build-510-thin.py"))
thinbuild = importlib.util.module_from_spec(build_spec)
build_spec.loader.exec_module(thinbuild)

DELTA = {"CONFIG_LTO_CLANG_FULL": ["y", "n"], "CONFIG_LTO_CLANG_THIN": ["n", "y"]}

def manifest(root, variant, expected_thin):
    m = json.loads(paired.read(root, "lto-delta.json", 65536))
    paired.require(isinstance(m, dict) and type(m.get("schema")) is int
                   and m["schema"] in (1, 2) and m.get("release_ready") is False,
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

def verify_config_bytes(root, m):
    names = ("full.config", "resolved.config")
    present = [((root / name).exists() or (root / name).is_symlink()) for name in names]
    if m["schema"] == 1 and not any(present):
        return False
    paired.require(all(present), "incomplete raw configuration evidence")
    full, thin = (paired.read(root, name, 8_000_000) for name in names)
    paired.require(hashlib.sha256(full).hexdigest() == m["full_sha256"], "raw Full LTO config hash mismatch")
    paired.require(hashlib.sha256(thin).hexdigest() == m["thin_sha256"], "raw ThinLTO config hash mismatch")
    actual_delta = thinbuild.verify(thinbuild.audit.parse_config(full.decode("utf-8")),
                                    thinbuild.audit.parse_config(thin.decode("utf-8")))
    paired.require(actual_delta == DELTA, "raw configuration delta mismatch")
    return True


def compare(baseline, candidate):
    result = paired.compare(baseline, candidate)
    a = manifest(baseline, "baseline", result["baseline_config_sha256"])
    b = manifest(candidate, "candidate", result["candidate_config_sha256"])
    paired.require(a["schema"] == b["schema"], "mixed evidence schemas")
    old_verified = verify_config_bytes(baseline, a)
    new_verified = verify_config_bytes(candidate, b)
    paired.require(old_verified == new_verified, "asymmetric raw configuration evidence")
    result.update(config_bytes_verified=old_verified,
                  evidence_level="raw_configs_verified" if old_verified else "reported_hashes_only",
                  lane="thinlto_research", baseline_full_config_sha256=a["full_sha256"],
                  candidate_full_config_sha256=b["full_sha256"],
                  reference_config_hashes_match=a["full_sha256"] == b["full_sha256"],
                  lto_delta=DELTA)
    result["screen_passed"] = result["screen_passed"] and result["reference_config_hashes_match"]
    result["scope"] = (
        ("Independently checked raw configuration hashes and resolved LTO delta; "
         if old_verified else "Legacy reported configuration hashes and reported LTO delta only; ")
        + "ThinLTO export preservation screen; no Image byte verification, Full LTO equivalence, "
          "vendor KMI or device boot certification.")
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
