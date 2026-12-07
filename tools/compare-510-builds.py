#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare diagnostic artifacts from a matched 5.10 build run, without executing artifacts."""
import argparse
import importlib.util
import json
from pathlib import Path
import re

spec = importlib.util.spec_from_file_location("symvers", Path(__file__).with_name("compare-symvers.py"))
symvers = importlib.util.module_from_spec(spec)
spec.loader.exec_module(symvers)

def require(condition, message):
    if not condition:
        raise ValueError(message)

def read(root, name, maximum):
    path = root / name
    require(path.is_file() and not path.is_symlink() and path.resolve().parent == root.resolve(),
            "missing or unsafe evidence: " + name)
    require(0 < path.stat().st_size <= maximum, "invalid evidence size: " + name)
    return path.read_bytes()

def collect(root):
    cfg = json.loads(read(root, "rom-config-comparison.json", 1_000_000))
    require(isinstance(cfg, dict) and cfg.get("release_ready") is False,
            "invalid configuration report")
    digest = cfg.get("candidate_config_sha256")
    require(isinstance(digest, str) and re.fullmatch(r"[a-f0-9]{64}", digest),
            "missing resolved configuration hash")
    image = read(root, "image.sha256", 4096).decode("utf-8").strip()
    match = re.fullmatch(r"([a-f0-9]{64})[ \t]+\*?[^\r\n]*arch/arm64/boot/Image", image)
    require(match, "invalid Image digest record")
    table = read(root, "Module.symvers", 32_000_000)
    return digest, match.group(1), table

def compare(baseline, candidate):
    require(baseline.resolve() != candidate.resolve(), "distinct artifact directories required")
    old_cfg, old_img, old_table = collect(baseline)
    new_cfg, new_img, new_table = collect(candidate)
    exports = symvers.compare(old_table, new_table)
    return {"schema": 1,
            "baseline_config_sha256": old_cfg, "candidate_config_sha256": new_cfg,
            "config_bytes_match": old_cfg == new_cfg,
            "baseline_image_sha256": old_img, "candidate_image_sha256": new_img,
            "image_hashes_differ": old_img != new_img,
            "exports": exports,
            "screen_passed": old_cfg == new_cfg and exports["baseline_exports_preserved"],
            "release_ready": False,
            "scope": "Artifact-reported hashes and export preservation only; Image bytes, device vendor KMI, runtime and boot not verified."}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline", type=Path)
    p.add_argument("candidate", type=Path)
    a = p.parse_args()
    try:
        result = compare(a.baseline, a.candidate)
    except (OSError, ValueError, TypeError) as exc:
        p.exit(2, "Invalid paired evidence: " + str(exc) + "\n")
    print(json.dumps(result, indent=2))
    return 0 if result["screen_passed"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
