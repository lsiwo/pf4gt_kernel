#!/usr/bin/env python3
"""Stage audited Qualcomm workspace aliases without changing donor checkouts."""
import argparse
import json
import os
from pathlib import Path
import subprocess

BSP = "vendor/xiaomi/sm8450"
REV = "b99d699a87601e0238128e3f8d405ecf86f41274"
LINKS = (
    ("soc-repo", BSP, True),
    ("build/qcom_build_extensions", BSP + "/qcom_build_extensions", True),
    ("build/msm_kernel_extensions.bzl", BSP + "/kleaf-scripts/msm_kernel_extensions.bzl", False),
)
MARKERS = ("BUILD.bazel", "qcom_build_extensions/BUILD.bazel",
           "kleaf-scripts/msm_kernel_extensions.bzl")

def plan(root):
    root = root.resolve()
    rows = []
    for dest, src, directory in LINKS:
        target = root / src
        link = root / dest
        if not target.resolve().is_relative_to(root) or not link.parent.resolve().is_relative_to(root):
            raise ValueError("alias escapes workspace")
        if not (target.is_dir() if directory else target.is_file()):
            status = "source_missing"
        elif not link.parent.is_dir():
            status = "parent_missing"
        elif link.is_symlink():
            status = "match" if link.resolve() == target.resolve() else "conflict"
        elif link.exists():
            status = "conflict"
        else:
            status = "create"
        rows.append({"destination": dest, "source": src, "status": status})
    return rows

def verify_bsp(root):
    bsp = root / BSP
    def git(*args):
        return subprocess.check_output(["git", "-C", str(bsp), *args], text=True).strip()
    if (Path(git("rev-parse", "--show-toplevel")).resolve() != bsp.resolve()
            or git("rev-parse", "HEAD") != REV or git("status", "--porcelain")):
        raise ValueError("BSP must be exact clean pinned checkout")
    if any(not (bsp / m).is_file() for m in MARKERS):
        raise ValueError("required BSP markers missing")

def apply(root):
    root = root.resolve()
    verify_bsp(root)
    rows = plan(root)
    if any(r["status"] not in ("match", "create") for r in rows):
        raise ValueError("layout has conflicts or missing paths; nothing written")
    created = []
    try:
        for row in rows:
            if row["status"] == "create":
                link = root / row["destination"]
                src = root / row["source"]
                link.symlink_to(os.path.relpath(src, link.parent), target_is_directory=src.is_dir())
                created.append((link, src))
    except OSError:
        # Roll back only links created by this invocation that still match.
        for link, src in reversed(created):
            if link.is_symlink() and link.resolve() == src.resolve():
                link.unlink()
        raise
    return plan(root)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("workspace", type=Path)
    p.add_argument("--apply", action="store_true", help="explicitly create missing aliases")
    a = p.parse_args()
    rows = apply(a.workspace) if a.apply else plan(a.workspace)
    print(json.dumps({"aliases": rows, "build_ready": False,
                      "scope": "workspace aliases only, no build or bootloader changes"}, indent=2))
    return 0 if all(r["status"] == "match" for r in rows) else 1

if __name__ == "__main__":
    raise SystemExit(main())
