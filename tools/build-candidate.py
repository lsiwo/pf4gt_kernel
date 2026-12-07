#!/usr/bin/env python3
"""Build a non-flashable Re:Kernel GKI candidate; no automatic root integration."""
import argparse
import os
from pathlib import Path
import subprocess

REV = "db5ba085d8220a0f1c7d5d27b1bebe38574a55b8"
ROOT = Path(__file__).resolve().parents[1]
PATCHES = [ROOT / "patches" / name for name in (
    "0001-schedutil-limits-iowait.patch", "0002-walt-policy-limits.patch",
    "0003-adreno-burst-steps.patch", "0004-memlat-counter-width.patch")]

def run(*args, cwd=None, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)

def output(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=ROOT / "kernel-src")
    p.add_argument("--out", type=Path, default=ROOT / "out")
    p.add_argument("--clang-bin", type=Path, required=True)
    p.add_argument("--variant", choices=["baseline", "candidate"], default="candidate")
    p.add_argument("--jobs", type=int, default=min(8, os.cpu_count() or 1))
    p.add_argument("--link-jobs", type=int, default=2, choices=range(1, 9))
    p.add_argument("--check-only", action="store_true")
    p.add_argument("--config-only", action="store_true")
    p.add_argument("--target", choices=["ingres", "gki"], default="ingres")
    a = p.parse_args()
    src, out, clang = a.source.resolve(), a.out.resolve(), a.clang_bin.resolve()
    if a.jobs < 1:
        p.error("jobs must be positive")
    if output("git", "rev-parse", "HEAD", cwd=src) != REV:
        p.error("unexpected source revision")
    if output("git", "status", "--porcelain", cwd=src):
        p.error("source must be clean; refusing to overwrite modifications")
    run("git", "apply", "--check", *(str(p) for p in PATCHES), cwd=src)
    if a.check_only:
        print("Patch context verified")
        return
    if not (clang / "clang").is_file() or "r416183b" not in output(str(clang / "clang"), "--version"):
        p.error("expected Android Clang r416183b")
    if out.exists():
        p.error("output already exists; choose a fresh path")
    if a.variant == "candidate":
        run("git", "apply", *(str(p) for p in PATCHES), cwd=src)
    env = dict(os.environ, PATH=str(clang) + os.pathsep + os.environ["PATH"],
               ARCH="arm64", LLVM="1", LLVM_IAS="1",
               CROSS_COMPILE="aarch64-linux-gnu-", CROSS_COMPILE_COMPAT="arm-linux-gnueabi-",
               KBUILD_BUILD_USER="rekernel", KBUILD_BUILD_HOST="build",
               KCFLAGS="-D__ANDROID_COMMON_KERNEL__")
    ld = clang / "ld.lld"
    if not ld.is_file():
        p.error("pinned ld.lld missing")
    help_text = output(str(ld), "--help")
    if not all(flag in help_text for flag in ("--threads", "--thinlto-jobs")):
        p.error("pinned ld.lld lacks required resource controls")
    # Keep Kbuild flags and source configuration intact; constrain only host linker workers.
    wrapper = ROOT / "tools/510-linker.sh"
    env.update(REKERNEL_REAL_LD=str(ld), REKERNEL_LINK_JOBS=str(a.link_jobs))
    print("Host compile jobs:", a.jobs, "linker jobs:", a.link_jobs, flush=True)
    cmd = ["make", "O=" + str(out), "-j" + str(a.jobs), "LD=" + str(wrapper)]
    run(*cmd, "gki_defconfig", cwd=src, env=env)
    if a.target == "ingres":
        fragments = [src / "arch/arm64/configs/vendor" / (name + "_GKI.config")
                     for name in ("waipio", "xiaomi", "ingres")]
        run("bash", str(src / "scripts/kconfig/merge_config.sh"), "-m", "-O",
            str(out), str(out / ".config"), *(str(f) for f in fragments),
            cwd=src, env=env)
        run(*cmd, "olddefconfig", cwd=src, env=env)
        run("python3", str(ROOT / "tools/check-ingres-config.py"),
            str(out / ".config"))
    if a.config_only:
        print("Configuration smoke test only:", out / ".config")
        return
    run("/usr/bin/time", "-v", *cmd, "Image", "modules", cwd=src, env=env)
    print("Experimental unvalidated image only:", out / "arch/arm64/boot/Image")
    print("No verified Re:SU integration, current ROM/vendor KMI or device boot validation. DO NOT FLASH.")

if __name__ == "__main__":
    main()
