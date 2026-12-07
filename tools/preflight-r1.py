#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Combine local R1 evidence without writing to a device or approving flashing."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path


MAX_REPORT = 32 * 1024 * 1024


def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def read_json(path):
    if not path.is_file() or path.is_symlink():
        raise ValueError("invalid report path")
    with path.open("rb") as f:
        raw = f.read(MAX_REPORT + 1)
    if len(raw) > MAX_REPORT:
        raise ValueError("report exceeds size limit")
    data = json.loads(raw)
    if not isinstance(data, dict):
        raise ValueError("expected a JSON object")
    return data


def summarize(package, boot, modules, config):
    if any(r.get("release_ready") is not False for r in (package, boot, modules, config)):
        raise ValueError("unexpected release claim in input")
    coverage = modules["loaded_name_coverage"]
    checks = {
        "paired_package_consistency": package.get("paired_package_verified") is True,
        "boot_layout_observed": boot.get("header_version") in (3, 4),
        "observed_module_files": modules.get("all_observed_files_screened") is True,
        "observed_loaded_names": coverage.get("all_loaded_names_screened") is True,
        "selected_reference_config_matches": config.get("selected_config_matches") is True,
    }
    return {"schema": 1, "device": "ingres", "checks": checks,
            "local_screen_passed": all(checks.values()), "release_ready": False,
            "package": package, "boot": boot, "module_audit": modules, "reference_config": config,
            "scope": "Offline consistency and observed-file screen only. No live boot, full vendor inventory, AVB, root integration, or release approval."}


def evaluate(args):
    comparison = read_json(args.comparison)
    package = load("verify-candidate-package").verify(args.package, comparison, read_json(args.source_run))
    boot = load("audit-android-boot").read(args.boot)
    audit = load("audit-rom-modules")
    symvers = args.package / "Module.symvers"
    with symvers.open("rb") as f:
        table = f.read(MAX_REPORT + 1)
    if len(table) > MAX_REPORT:
        raise ValueError("symbol table exceeds size limit")
    expected = comparison["exports"]["candidate_sha256"]
    if audit.digest(table) != expected:
        raise ValueError("symbol table differs from paired evidence")
    modules = audit.evaluate(read_json(args.probe), args.mirror, table)
    if modules.get("symvers_sha256") != expected:
        raise ValueError("symbol table audit mismatch")
    config_audit = load("audit-rom-config")
    reference = read_json(config_audit.LOCK)
    config_path = args.package / "resolved.config"
    if config_path.is_symlink() or not config_path.is_file():
        raise ValueError("invalid candidate configuration path")
    with config_path.open("rb") as f:
        raw = f.read(8_000_001)
    if len(raw) > 8_000_000 or hashlib.sha256(raw).hexdigest() != comparison["candidate_config_sha256"]:
        raise ValueError("configuration differs from paired evidence")
    config = config_audit.compare(config_audit.parse_config(raw.decode("utf-8")), reference)
    config["candidate_config_sha256"] = comparison["candidate_config_sha256"]
    config["reference_archive_sha256"] = reference["archive"]["sha256"]
    return summarize(package, boot, modules, config)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("package", "comparison", "source-run", "boot", "probe", "mirror"):
        p.add_argument("--" + key, type=Path, required=True)
    args = p.parse_args()
    try:
        result = evaluate(args)
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        p.exit(2, "R1 preflight failed: " + str(exc) + "\n")
    print(json.dumps(result, indent=2))
    return 0 if result["local_screen_passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
