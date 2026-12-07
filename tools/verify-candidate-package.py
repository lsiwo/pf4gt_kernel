#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Verify a downloaded research Image against its same-run paired report."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re

FILES = frozenset("Image Module.symvers System.map full.config resolved.config lto-delta.json image-layout.json project-commit.txt donor-commit.txt toolchain-commit.txt applied-source.patch LICENSE KERNEL-COPYING donor-source-url.txt STATUS.txt".split())
MAX_FILE = 256 * 1024 * 1024

spec = importlib.util.spec_from_file_location("arm64", Path(__file__).with_name("audit-arm64-image.py"))
arm64 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(arm64)


def require(ok, message):
    if not ok:
        raise ValueError(message)


def safe_file(root, name, maximum=MAX_FILE):
    path = root / name
    require(not path.is_symlink() and path.is_file(), "missing or unsafe file: " + name)
    require(path.stat().st_size <= maximum, "oversized file: " + name)
    return path


def digest(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def verify(root, comparison, source):
    require(root.is_dir() and not root.is_symlink(), "invalid package directory")
    require({p.name for p in root.iterdir()} == FILES | {"SHA256SUMS"}, "unexpected package contents")
    hashes = {}
    for line in safe_file(root, "SHA256SUMS", 8192).read_text(encoding="ascii").splitlines():
        match = re.fullmatch(r"([a-f0-9]{64})  ([A-Za-z0-9_.-]+)", line)
        require(match is not None, "invalid checksum line")
        h, name = match.groups()
        require(name in FILES and name not in hashes, "unexpected or duplicate checksum file")
        require(digest(safe_file(root, name)) == h, "checksum mismatch: " + name)
        hashes[name] = h
    require(set(hashes) == FILES, "incomplete checksum manifest")
    commit = safe_file(root, "project-commit.txt", 128).read_text().strip()
    require(re.fullmatch(r"[a-f0-9]{40}", commit) and commit == source["head_sha"], "source commit mismatch")
    require(source.get("status") == "completed" and source.get("conclusion") == "success", "source run not successful")
    require(comparison.get("lane") == "thinlto_research" and comparison.get("release_ready") is False
            and comparison.get("screen_passed") is True and comparison.get("config_bytes_verified") is True,
            "paired raw configuration and export screen not passed")
    require(hashes["Image"] == comparison["candidate_image_sha256"], "Image differs from paired evidence")
    require(hashes["resolved.config"] == comparison["candidate_config_sha256"], "resolved config differs from paired evidence")
    require(hashes["full.config"] == comparison["candidate_full_config_sha256"], "Full config differs from paired evidence")
    require(hashes["Module.symvers"] == comparison["exports"]["candidate_sha256"], "exports differ from paired evidence")
    layout = json.loads(safe_file(root, "image-layout.json", 65536).read_text())
    observed = arm64.read(safe_file(root, "Image"))
    require(observed["sha256"] == hashes["Image"], "Image changed during verification")
    require(layout == observed, "Image layout report mismatch")
    return {"schema": 1, "source_run_id": source["id"], "project_commit": commit,
            "image_sha256": hashes["Image"], "files_verified": len(hashes),
            "paired_package_verified": True, "release_ready": False,
            "scope": "Same-run artifact consistency only; no boot, vendor KMI, signature or flash approval."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("package", type=Path)
    p.add_argument("comparison", type=Path)
    p.add_argument("source_run", type=Path)
    a = p.parse_args()
    try:
        report = verify(a.package, json.loads(a.comparison.read_text()), json.loads(a.source_run.read_text()))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        p.exit(2, "Candidate package verification failed: " + str(exc) + "\n")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
