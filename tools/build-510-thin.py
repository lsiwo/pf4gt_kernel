#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Separate ThinLTO experiment. Never a ROM-compatible or flashable release."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("reference_config", ROOT / "tools/audit-rom-config.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

REQUIRED = {
    "CONFIG_ARM64": "y", "CONFIG_ARM64_4K_PAGES": "y",
    "CONFIG_MODULES": "y", "CONFIG_MODVERSIONS": "y",
    "CONFIG_LTO": "y", "CONFIG_LTO_CLANG": "y",
    "CONFIG_CFI_CLANG": "y", "CONFIG_CFI_CLANG_SHADOW": "y",
    "CONFIG_CFI_PERMISSIVE": "n", "CONFIG_SHADOW_CALL_STACK": "y",
    "CONFIG_SECURITY_SELINUX": "y", "CONFIG_THERMAL": "y",
    "CONFIG_LTO_NONE": "n",
}
MODE_KEYS = {"CONFIG_LTO_CLANG_FULL", "CONFIG_LTO_CLANG_THIN"}

def verify(before, after):
    for cfg, mode in ((before, "FULL"), (after, "THIN")):
        required = dict(REQUIRED)
        required["CONFIG_LTO_CLANG_FULL"] = "y" if mode == "FULL" else "n"
        required["CONFIG_LTO_CLANG_THIN"] = "y" if mode == "THIN" else "n"
        for key, want in required.items():
            if cfg.get(key) != want:
                raise ValueError(f"{mode}: {key} expected {want}, got {cfg.get(key)}")
    changes = {k: [before.get(k), after.get(k)] for k in sorted(before.keys() | after.keys())
               if before.get(k) != after.get(k)}
    if set(changes) != MODE_KEYS:
        raise ValueError("unexpected resolved Kconfig delta: " + json.dumps(changes))
    return changes

def run(*args, cwd=None, env=None):
    subprocess.run(args, cwd=cwd, env=env, check=True)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source", type=Path, default=ROOT / "kernel-src")
    p.add_argument("--out", type=Path, default=ROOT / "out-thin")
    p.add_argument("--clang-bin", type=Path, required=True)
    p.add_argument("--variant", choices=("baseline", "candidate"), required=True)
    p.add_argument("--jobs", type=int, choices=range(1, 9), default=4)
    p.add_argument("--link-jobs", type=int, choices=range(1, 9), default=4)
    p.add_argument("--config-only", action="store_true")
    a = p.parse_args()
    src, out, clang = a.source.resolve(), a.out.resolve(), a.clang_bin.resolve()
    # Existing builder checks clean pinned source, compiler, patches and ingres config.
    run(sys.executable, str(ROOT / "tools/build-candidate.py"), "--source", str(src),
        "--out", str(out), "--clang-bin", str(clang), "--variant", a.variant,
        "--jobs", str(a.jobs), "--link-jobs", str(a.link_jobs), "--config-only")
    config = out / ".config"
    before = config.read_bytes()
    env = dict(os.environ, PATH=str(clang) + os.pathsep + os.environ["PATH"],
               ARCH="arm64", LLVM="1", LLVM_IAS="1",
               CROSS_COMPILE="aarch64-linux-gnu-", CROSS_COMPILE_COMPAT="arm-linux-gnueabi-",
               KBUILD_BUILD_USER="rekernel", KBUILD_BUILD_HOST="build",
               KCFLAGS="-D__ANDROID_COMMON_KERNEL__",
               REKERNEL_REAL_LD=str(clang / "ld.lld"), REKERNEL_LINK_JOBS=str(a.link_jobs))
    cmd = ["make", "O=" + str(out), "-j" + str(a.jobs),
           "LD=" + str(ROOT / "tools/510-linker.sh")]
    run("bash", str(src / "scripts/config"), "--file", str(config),
        "-d", "LTO_CLANG_FULL", "-e", "LTO_CLANG_THIN", cwd=src, env=env)
    run(*cmd, "olddefconfig", cwd=src, env=env)
    after = config.read_bytes()
    changes = verify(audit.parse_config(before.decode()), audit.parse_config(after.decode()))
    run(sys.executable, str(ROOT / "tools/check-ingres-config.py"), str(config))
    (out / "full.config").write_bytes(before)
    report = {"schema": 2, "variant": a.variant, "full_sha256": hashlib.sha256(before).hexdigest(),
              "thin_sha256": hashlib.sha256(after).hexdigest(), "delta": changes,
              "release_ready": False, "scope": "ThinLTO research only; not equivalent to Full LTO or proof of ABI/boot"}
    (out / "lto-delta.json").write_text(json.dumps(report, indent=2) + "\n")
    print(json.dumps(report, indent=2), flush=True)
    if not a.config_only:
        run("/usr/bin/time", "-v", *cmd, "Image", "modules", cwd=src, env=env)
    print("Experimental ThinLTO diagnostics only. DO NOT FLASH.")

if __name__ == "__main__":
    main()
