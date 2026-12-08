#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Re:Boot 5.10.269 local staging checks. Never creates or flashes a boot image."""
import argparse
import importlib.util
import json
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent

def load(name):
    spec = importlib.util.spec_from_file_location(name, HERE / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def require(condition, message):
    if not condition:
        raise ValueError(message)

def read_json(path):
    require(path.is_file() and not path.is_symlink(), "invalid JSON input")
    with path.open("rb") as f:
        raw = f.read(32 * 1024 * 1024 + 1)
    require(len(raw) <= 32 * 1024 * 1024, "oversize JSON input")
    result = json.loads(raw)
    require(isinstance(result, dict), "expected JSON object")
    return result

def summarize(pair, boot, modules, identity, lock):
    checks = {
        "original_boot_matches": boot["sha256"] == lock["original_boot_sha256"],
        "original_kernel_matches": boot["sections"]["kernel"]["sha256"] == lock["original_kernel_sha256"],
        "running_release_matches_reference": identity["kernel_release"] == lock["original_release"],
        "paired_exports_identical": pair["same_build_exports_identical"] is True,
        "candidate_release_matches_reference": pair["candidate"]["release"] == lock["original_release"],
        "module_table_bound": modules["symvers_sha256"] == pair["candidate"]["hashes"]["Module.symvers"],
        "observed_modules_pass": modules["observed_files"] > 0 and modules["all_observed_files_screened"] is True,
        "loaded_names_pass": modules["loaded_name_coverage"]["all_loaded_names_screened"] is True,
    }
    return {"schema": 1, "device": "ingres", "checks": checks,
            "offline_screen_passed": all(checks.values()),
            "release_ready": False, "flash_allowed": False,
            "unresolved": ["boot image authenticity on running device", "dirty source changes",
                           "external AVB and signing", "full vendor KMI and module loading",
                           "hardware boot and rollback", "OTA and data migration"],
            "pair": pair, "boot": boot, "modules": modules,
            "scope": "Read-only local evidence; no boot construction, signing, flashing or release approval."}

def evaluate(baseline, candidate, boot_path, probe_path, mirror):
    compare = load("compare-269-recovery")
    boot = load("audit-android-boot").read(boot_path)
    lock = compare.build.LOCK
    require(boot["sha256"] == lock["original_boot_sha256"], "boot differs from pinned recovery reference")
    require(boot["sections"]["kernel"]["sha256"] == lock["original_kernel_sha256"], "original kernel hash mismatch")
    pair = compare.compare(baseline, candidate)
    require(pair["same_build_exports_identical"], "paired export mismatch")
    audit = load("audit-rom-modules")
    probe = read_json(probe_path)
    identity, _, _ = audit.observations(probe)
    table = compare.read(candidate, "Module.symvers", 32_000_000)
    require(audit.digest(table) == pair["candidate"]["hashes"]["Module.symvers"], "candidate symbol table changed")
    modules = audit.evaluate(probe, mirror, table)
    return summarize(pair, boot, modules, identity, lock)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ("baseline", "candidate", "boot", "work"):
        p.add_argument("--" + key, required=True, type=Path)
    p.add_argument("--reuse-evidence", action="store_true",
                   help="Reuse local probe.json and mirror from an existing work folder; may be stale")
    a = p.parse_args()
    try:
        # Reject the wrong boot and build before any long ADB collection.
        c = load("compare-269-recovery")
        b = load("audit-android-boot").read(a.boot)
        require(b["sha256"] == c.build.LOCK["original_boot_sha256"], "wrong original boot.img")
        require(c.compare(a.baseline, a.candidate)["same_build_exports_identical"], "paired export mismatch")
        if not a.reuse_evidence:
            a.work.mkdir(parents=True, exist_ok=False)
        require(a.work.is_dir() and not a.work.is_symlink(), "invalid work directory")
        probe, mirror, report = (a.work / n for n in ("probe.json", "mirror", "reboot-preflight.json"))
        require(not report.exists() and not report.is_symlink(), "report already exists; use fresh work folder")
        if not a.reuse_evidence:
            subprocess.run([sys.executable, str(HERE / "probe-rom.py"), str(probe)], check=True)
            subprocess.run([sys.executable, str(HERE / "mirror-rom-modules.py"), "--probe", str(probe),
                            "--mirror", str(mirror)], check=True)
        result = evaluate(a.baseline, a.candidate, a.boot, probe, mirror)
        result["reused_observations"] = a.reuse_evidence
        with report.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2)
            f.write("\n")
        for key, passed in result["checks"].items():
            print(("PASS " if passed else "BLOCK ") + key)
        print("Report saved locally:", report)
        print("No flash approval. Keep the original boot and backups.")
        return 0 if result["offline_screen_passed"] else 1
    except (OSError, ValueError, KeyError, TypeError, subprocess.CalledProcessError) as exc:
        p.exit(2, "Re:Boot staging failed: " + str(exc) + "\n")

if __name__ == "__main__":
    sys.exit(main())
