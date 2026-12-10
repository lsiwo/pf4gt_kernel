#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compare same-run recovery builds; do not certify ROM compatibility."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import sys

def load(name):
    spec = importlib.util.spec_from_file_location(name, Path(__file__).with_name(name+".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

build = load("build-269-recovery")
exports = load("compare-symvers")
arm64 = load("audit-arm64-image")
FILES = set("Image Module.symvers System.map resolved.config kernel.release source.patch image-layout.json project-commit.txt donor-commit.txt toolchain-commit.txt KERNEL-COPYING LICENSE".split())

def require(ok, message):
    if not ok:
        raise ValueError(message)

def read(root, name, maximum=256*1024*1024):
    p = root/name
    require(p.is_file() and not p.is_symlink() and p.stat().st_size <= maximum, "invalid "+name)
    with p.open("rb") as f:
        raw = f.read(maximum+1)
    require(len(raw) <= maximum, "oversize "+name)
    return raw

def inspect(root):
    require(root.is_dir() and not root.is_symlink(), "invalid artifact")
    seen = {}
    for line in read(root, "SHA256SUMS", 8192).decode("ascii").splitlines():
        m = re.fullmatch(r"([a-f0-9]{64})  ([A-Za-z0-9_.-]+)", line)
        require(m is not None, "invalid manifest line")
        digest, name = m.groups()
        require(name in FILES and name not in seen, "unexpected manifest file")
        require(hashlib.sha256(read(root, name)).hexdigest() == digest, "hash mismatch: "+name)
        seen[name] = digest
    require(set(seen) == FILES, "incomplete manifest")
    config = build.verify_config(read(root, "resolved.config", 8_000_000))
    image = arm64.inspect(read(root, "Image"))
    require(image == json.loads(read(root, "image-layout.json", 65536)), "layout mismatch")
    require(image["sha256"] == seen["Image"], "image hash mismatch")
    require(read(root, "donor-commit.txt", 128).decode().strip() == build.LOCK["source_commit"], "donor mismatch")
    require(read(root, "toolchain-commit.txt", 128).decode().strip() == build.LOCK["clang_tree"], "toolchain mismatch")
    project = read(root, "project-commit.txt", 128).decode().strip()
    require(re.fullmatch(r"[a-f0-9]{40}", project), "invalid project commit")
    release = read(root, "kernel.release", 256).decode().strip()
    require(release.startswith("5.10.269") and not any(c.isspace() for c in release), "unexpected kernel release")
    return {"project_commit":project, "config":config, "image":image, "release":release, "hashes":seen}

def compare(baseline, candidate):
    a,b = inspect(baseline),inspect(candidate)
    require(a["project_commit"] == b["project_commit"], "different build project revisions")
    require(read(baseline,"source.patch",1_000_000) == b"", "baseline not clean")
    patch = read(candidate,"source.patch",1_000_000).decode()
    files = [line for line in patch.splitlines() if line.startswith("diff --git ")]
    expected_files = [
        "diff --git a/drivers/devfreq/governor_memlat.c b/drivers/devfreq/governor_memlat.c",
        "diff --git a/drivers/thermal/qcom/msm_lmh_dcvs.c b/drivers/thermal/qcom/msm_lmh_dcvs.c",
        "diff --git a/kernel/sched/cpufreq_schedutil.c b/kernel/sched/cpufreq_schedutil.c",
        "diff --git a/kernel/sched/walt/cpufreq_walt.c b/kernel/sched/walt/cpufreq_walt.c",
    ]
    require(files == expected_files, "unexpected candidate changed files")
    require(a["hashes"]["Image"] != b["hashes"]["Image"], "candidate Image identical to baseline")
    table = exports.compare(read(baseline,"Module.symvers",32_000_000),read(candidate,"Module.symvers",32_000_000))
    exact = table["baseline_exports_preserved"] and not table["added"]
    require(table["baseline_sha256"] == a["hashes"]["Module.symvers"] and table["candidate_sha256"] == b["hashes"]["Module.symvers"], "export evidence changed")
    return {"schema":1,"baseline":a,"candidate":b,"exports":table,"same_build_exports_identical":exact,
            "original_release":build.LOCK["original_release"],
            "candidate_release_matches_original":b["release"] == build.LOCK["original_release"],
            "release_ready":False,"scope":"Same-run compiled Image, configuration and export comparison only. Original dirty source changes, vendor KMI, module loading, AVB and device boot unverified."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("baseline",type=Path)
    p.add_argument("candidate",type=Path)
    a=p.parse_args()
    try:
        r=compare(a.baseline,a.candidate)
    except (ValueError,OSError,KeyError,TypeError) as exc:
        p.exit(2,"Invalid recovery evidence: "+str(exc)+"\n")
    print(json.dumps(r,indent=2))
    return 0 if r["same_build_exports_identical"] else 1

if __name__ == "__main__":
    sys.exit(main())
