#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check the exact four-file recovery transformation on its pinned 5.10.269 source.

This is a source-applicability check only: it does not compile, package, sign,
flash, or modify a device. The fetched tree lives in a temporary directory.
"""
import importlib.util
from pathlib import Path
import re
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    "build_269_recovery", ROOT / "tools/build-269-recovery.py")
builder = importlib.util.module_from_spec(spec)
spec.loader.exec_module(builder)

TRANSFORMS = (
    ("drivers/devfreq/governor_memlat.c", builder.modify_memlat),
    ("drivers/thermal/qcom/msm_lmh_dcvs.c", builder.modify_lmh),
    ("kernel/sched/cpufreq_schedutil.c", builder.modify),
    ("kernel/sched/walt/cpufreq_walt.c", builder.modify_walt),
)
EXPECTED = "\n".join(path for path, _ in TRANSFORMS)


def output(*args, cwd=None):
    return subprocess.check_output(
        args, cwd=cwd, text=True, stderr=subprocess.STDOUT).strip()


def check_tree(source):
    source = Path(source)
    if not source.is_dir() or source.is_symlink():
        raise ValueError("invalid source directory")
    actual = output("git", "rev-parse", "HEAD", cwd=source)
    if actual != builder.LOCK["source_commit"]:
        raise ValueError("pinned donor revision mismatch: " + actual)
    if output("git", "status", "--porcelain", cwd=source):
        raise ValueError("source tree is not clean before transformation")

    for relative, transform in TRANSFORMS:
        target = source / relative
        if not target.is_file() or target.is_symlink():
            raise ValueError("missing or unsafe source file: " + relative)
        original = target.read_bytes().decode("utf-8")
        modified = transform(original)
        if modified == original:
            raise ValueError("transformation made no change: " + relative)
        target.write_bytes(modified.encode("utf-8"))

    changed = output("git", "diff", "--name-only", cwd=source)
    if changed != EXPECTED:
        raise ValueError("unexpected changed-file set: " + changed)
    output("git", "diff", "--check", cwd=source)
    return changed.splitlines()


def main():
    url = builder.LOCK["source_repo"]
    revision = builder.LOCK["source_commit"]
    if (not url.startswith("https://github.com/") or not url.endswith(".git")
            or not re.fullmatch(r"[0-9a-f]{40}", revision)):
        raise SystemExit("invalid pinned donor URL or revision")

    with tempfile.TemporaryDirectory(prefix="rekernel-269-source-") as tmp:
        source = Path(tmp) / "kernel"
        source.mkdir()
        output("git", "init", cwd=source)
        output("git", "remote", "add", "origin", url, cwd=source)
        output("git", "fetch", "--depth=1", "origin", revision, cwd=source)
        output("git", "checkout", "--detach", "FETCH_HEAD", cwd=source)
        changed = check_tree(source)

    print("Exact pinned 5.10.269 source transformation passed.")
    print("Verified revision:", revision)
    print("Changed files:", ", ".join(changed))
    print("No compile, package, signing, flashing or device write was performed.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit("Pinned source check failed: " + str(exc))
