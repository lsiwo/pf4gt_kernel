#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Strict recovery lane after failed 5.10.272 boot; no device writes."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
LOCK = json.loads((ROOT / "sources/ingres-boot-recovery.lock.json").read_text())
spec = importlib.util.spec_from_file_location("config_audit", ROOT / "tools/audit-rom-config.py")
config_audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(config_audit)
OLD = "\tif (sugov_cpu_is_busy(sg_cpu) && next_f < sg_policy->next_freq) {"
NEW = "\tif (sugov_cpu_is_busy(sg_cpu) && next_f < sg_policy->next_freq &&\n\t    !sg_policy->need_freq_update) {"


def canonical(raw):
    cfg = config_audit.parse_config(raw.decode("utf-8"))
    digest = hashlib.sha256(json.dumps(cfg, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()
    return len(cfg), digest


def verify_config(raw):
    count, digest = canonical(raw)
    if count != LOCK["config_count"] or digest != LOCK["config_canonical_sha256"]:
        raise ValueError(f"Original configuration mismatch: {count} keys, SHA256 {digest}")
    return {"count": count, "sha256": digest, "matches_original": True}


def modify(source):
    if source.count(OLD) != 1:
        raise ValueError("Unexpected schedutil patch context")
    return source.replace(OLD, NEW, 1)


def run(*args, cwd=None, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)


def output(*args, cwd=None, env=None):
    return subprocess.check_output(args, cwd=cwd, env=env, text=True).strip()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--clang-bin", type=Path, required=True)
    p.add_argument("--original-config", type=Path, help="Local extracted configuration; never uploaded")
    p.add_argument("--variant", choices=("baseline", "candidate"), required=True)
    p.add_argument("--config-only", action="store_true")
    a = p.parse_args()
    src, out, clang = a.source.resolve(), a.out.resolve(), a.clang_bin.resolve()
    if output("git", "rev-parse", "HEAD", cwd=src) != LOCK["source_commit"] or output("git", "status", "--porcelain", cwd=src):
        p.error("expected exact clean pinned source")
    compiler = output(str(clang / "clang"), "--version").splitlines()[0]
    if compiler != LOCK["clang_version_text"]:
        p.error("compiler mismatch: " + compiler)
    if out.exists():
        p.error("output already exists")
    env = dict(os.environ, PATH=str(clang)+os.pathsep+os.environ["PATH"],
               ARCH="arm64", LLVM="1", LLVM_IAS="1",
               CROSS_COMPILE="aarch64-linux-gnu-", CROSS_COMPILE_COMPAT="arm-linux-gnueabi-",
               KCFLAGS="-D__ANDROID_COMMON_KERNEL__",
               KBUILD_BUILD_USER="rekernel", KBUILD_BUILD_HOST="recovery",
               REKERNEL_REAL_LD=str(clang/"ld.lld"), REKERNEL_LINK_JOBS="1")
    cmd = ["make", "O="+str(out), "-j4", "LD="+str(ROOT/"tools/510-linker.sh")]
    if a.original_config:
        raw = a.original_config.read_bytes()
        verify_config(raw)
        out.mkdir(parents=True)
        (out/".config").write_bytes(raw)
    else:
        run(*cmd, "gki_defconfig", cwd=src, env=env)
        fragments = [src/"arch/arm64/configs/vendor"/(name+"_GKI.config") for name in ("waipio","xiaomi","ingres")]
        run("bash", str(src/"scripts/kconfig/merge_config.sh"), "-m", "-O", str(out), str(out/".config"), *(str(f) for f in fragments), cwd=src, env=env)
        run("bash", str(src/"scripts/config"), "--file", str(out/".config"), "-d", "DEBUG_FS", "-d", "PAGE_OWNER", "-d", "PAGE_PINNER", "-e", "LTO_CLANG_FULL", "-d", "LTO_CLANG_THIN", cwd=src, env=env)
    run(*cmd, "olddefconfig", cwd=src, env=env)
    evidence = verify_config((out/".config").read_bytes())
    print(json.dumps(evidence), flush=True)
    if a.variant == "candidate":
        path = src/"kernel/sched/cpufreq_schedutil.c"
        path.write_text(modify(path.read_text()))
        if output("git", "diff", "--name-only", cwd=src) != "kernel/sched/cpufreq_schedutil.c":
            p.error("unexpected modified files")
        run("git", "diff", "--check", cwd=src)
    if a.config_only:
        return
    run("/usr/bin/time", "-v", *cmd, "Image", "modules", cwd=src, env=env)
    verify_config((out/".config").read_bytes())
    release = (out/"include/config/kernel.release").read_text().strip()
    print("Actual build release:", release)
    print("Research only: original dirty-tree changes, vendor KMI, AVB and boot unverified.")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
