#!/usr/bin/env python3
"""Offline module packaging checks for the pinned ingres 6.12 research stack."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess

REV = "8a38c57a1bf3589ed08aec65c9ee112ea3ade007"
STAGES = ("first_stage", "second_stage", "vendor_dlkm", "boot_deps")
NAME = re.compile(r"[A-Za-z0-9_.+-]+\.ko")
MODNAME = re.compile(r"[A-Za-z0-9_+-]+")

def canon(name):
    return name.replace("-", "_")

def lists(source):
    result = {}
    for stage in STAGES:
        lines = (source / f"modules.list.{stage}.612").read_text().splitlines()
        names = [s.split("#", 1)[0].strip() for s in lines]
        names = [s for s in names if s]
        if (not names or any(not NAME.fullmatch(s) for s in names)
                or len(set(names)) != len(names)):
            raise ValueError(f"invalid module list: {stage}")
        result[stage] = names
    return result

def field(path, key):
    return subprocess.check_output(["modinfo", "-F", key, str(path.resolve())],
                                   text=True, timeout=15).strip()

def inventory(root, query=field):
    result = {}
    filenames = set()
    for path in sorted(root.rglob("*.ko")):
        if path.is_symlink() or not path.is_file() or not path.resolve().is_relative_to(root.resolve()):
            raise ValueError(f"unsafe module path: {path}")
        name = canon(query(path, "name"))
        deps = [canon(x.strip()) for x in query(path, "depends").split(",") if x.strip()]
        if (not MODNAME.fullmatch(name) or name in result or path.name in filenames
                or any(not MODNAME.fullmatch(x) for x in deps)):
            raise ValueError(f"invalid or ambiguous module: {path}")
        filenames.add(path.name)
        result[name] = dict(file=path.name, vermagic=query(path, "vermagic"),
                            depends=deps, sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    return result

def builtins(path):
    result = set()
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        name = Path(line).name
        if not NAME.fullmatch(name):
            raise ValueError(f"invalid modules.builtin entry: {line}")
        result.add(canon(name[:-3]))
    return result

def audit(expected, early, full, builtin, release):
    if not release or any(c.isspace() for c in release):
        raise ValueError("invalid kernel release")
    errors = []
    early_files = {v["file"] for v in early.values()}
    full_files = {v["file"] for v in full.values()}
    for stage, names in expected.items():
        have = early_files if stage == "first_stage" else full_files
        for name in names:
            if name not in have:
                errors.append(f"{stage}: missing packaged {name}")
    for name in set(early) & set(full):
        if early[name]["sha256"] != full[name]["sha256"]:
            errors.append(f"{name}: early/full copies differ")
    # Full inventory must be a union of boot and vendor modules, not just vendor_dlkm.
    for name in early:
        if name not in full:
            errors.append(f"{name}: early module absent from full inventory")
    for label, modules in (("early", early), ("full", full)):
        for name, row in modules.items():
            vermagic = row["vermagic"].split()
            if not vermagic or vermagic[0] != release:
                errors.append(f"{label}:{name}: kernel release mismatch")
            if name in builtin:
                errors.append(f"{label}:{name}: packaged and built-in")
            for dep in row["depends"]:
                if dep not in modules and dep not in builtin:
                    errors.append(f"{label}:{name}: dependency {dep} absent")
    return {"ok": not errors, "errors": errors,
            "early_count": len(early), "full_count": len(full),
            "expected_counts": {k: len(v) for k,v in expected.items()},
            "scope": "module packaging and declared hard dependencies only; no KMI CRC, softdep, signature, DT or boot certification"}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--device-source", type=Path, required=True)
    p.add_argument("--early", type=Path, required=True, help="actual first-stage module inventory")
    p.add_argument("--full", type=Path, required=True, help="deduplicated union of all packaged modules")
    p.add_argument("--builtin", type=Path, required=True)
    p.add_argument("--kernelrelease", required=True)
    a = p.parse_args()
    def git(*args):
        return subprocess.check_output(["git", "-C", str(a.device_source), *args], text=True).strip()
    if git("rev-parse", "HEAD") != REV or git("status", "--porcelain"):
        p.error("device source must match exact clean pinned revision")
    if not a.early.is_dir() or not a.full.is_dir() or not a.builtin.is_file():
        p.error("missing staging inventory or modules.builtin")
    report = audit(lists(a.device_source), inventory(a.early), inventory(a.full),
                   builtins(a.builtin), a.kernelrelease)
    print(json.dumps(report, indent=2))
    return 0 if report["ok"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
