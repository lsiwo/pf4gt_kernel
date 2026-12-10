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
SUGOV_OLD = "\tif (sugov_cpu_is_busy(sg_cpu) && next_f < sg_policy->next_freq) {"
SUGOV_NEW = "\tif (sugov_cpu_is_busy(sg_cpu) && next_f < sg_policy->next_freq &&\n\t    !sg_policy->need_freq_update) {"

WALT_OLD = "\tif (waltgov_up_down_rate_limit(wg_policy, time, next_freq)) {"
WALT_NEW = """\t/*
\t * Do not rate-limit a correction when the previous request is outside
\t * the current policy bounds. next_freq was resolved against those bounds.
\t */
\tif ((!wg_policy->next_freq ||
\t     (wg_policy->next_freq >= wg_policy->policy->min &&
\t      wg_policy->next_freq <= wg_policy->policy->max)) &&
\t    waltgov_up_down_rate_limit(wg_policy, time, next_freq)) {"""

MEMLAT_DECL_OLD = "\tunsigned int ratio;"
MEMLAT_DECL_NEW = "\tunsigned int ratio;\n\tunsigned long inst_per_access;"

MEMLAT_RATIO_OLD = "\t\tratio = hw->core_stats[i].inst_count;\n\n\t\tif (hw->core_stats[i].mem_count)\n\t\t\tratio /= hw->core_stats[i].mem_count;"
MEMLAT_RATIO_NEW = "\t\t/* Divide at counter width before narrowing for the trace ABI. */\n\t\tinst_per_access = hw->core_stats[i].inst_count;\n\t\tif (hw->core_stats[i].mem_count)\n\t\t\tinst_per_access /= hw->core_stats[i].mem_count;\n\t\tratio = min_t(unsigned long, inst_per_access, UINT_MAX);"
LMH_DECL_OLD = "\tstruct device *cpu_dev = NULL;\n\tuint32_t cpu, idx = 0;"
LMH_DECL_NEW = "\tstruct device *cpu_dev = NULL;\n\tstruct dev_pm_opp *opp;\n\tuint32_t cpu, idx = 0;"
LMH_GET_OLD = "\t\tdev_pm_opp_find_freq_floor(cpu_dev, &freq_ceil);\n\t\tdev_pm_opp_find_freq_ceil(cpu_dev, &freq_floor);"
LMH_GET_NEW = """\t\topp = dev_pm_opp_find_freq_floor(cpu_dev, &freq_ceil);
\t\tif (!IS_ERR(opp))
\t\t\tdev_pm_opp_put(opp);
\t\topp = dev_pm_opp_find_freq_ceil(cpu_dev, &freq_floor);
\t\tif (!IS_ERR(opp))
\t\t\tdev_pm_opp_put(opp);"""
LMH_NOTIFY_OLD = """\t\tfreq_val = FREQ_KHZ_TO_HZ(max_limit);
\t\topp_entry = dev_pm_opp_find_freq_floor(cpu_dev, &freq_val);
\t\t/*
\t\t * Hardware mitigation frequency can be lower than the lowest
\t\t * possible CPU frequency. In that case freq floor call will
\t\t * fail with -ERANGE and we need to match to the lowest
\t\t * frequency using freq_ceil.
\t\t */
\t\tif (IS_ERR(opp_entry) && PTR_ERR(opp_entry) == -ERANGE) {
\t\t\topp_entry = dev_pm_opp_find_freq_ceil(cpu_dev,
\t\t\t\t\t\t\t\t&freq_val);
\t\t\tif (IS_ERR(opp_entry))
\t\t\t\tdev_err(cpu_dev,
\t\t\t\t\t"frequency:%lu. opp error:%ld\\n",
\t\t\t\t\tfreq_val, PTR_ERR(opp_entry));
\t\t}
\t\tif (FREQ_HZ_TO_KHZ(freq_val) == hw->max_freq[idx]) {"""
LMH_NOTIFY_NEW = """\t\tfreq_val = FREQ_KHZ_TO_HZ(max_limit);
\t\topp_entry = dev_pm_opp_find_freq_floor(cpu_dev, &freq_val);
\t\t/*
\t\t * Hardware mitigation frequency can be lower than the lowest
\t\t * possible CPU frequency. In that case freq floor call will
\t\t * fail with -ERANGE and we need to match to the lowest
\t\t * frequency using freq_ceil.
\t\t */
\t\tif (IS_ERR(opp_entry) && PTR_ERR(opp_entry) == -ERANGE) {
\t\t\topp_entry = dev_pm_opp_find_freq_ceil(cpu_dev,
\t\t\t\t\t\t\t\t&freq_val);
\t\t\tif (IS_ERR(opp_entry))
\t\t\t\tdev_err(cpu_dev,
\t\t\t\t\t"frequency:%lu. opp error:%ld\\n",
\t\t\t\t\tfreq_val, PTR_ERR(opp_entry));
\t\t}
\t\tif (!IS_ERR(opp_entry))
\t\t\tdev_pm_opp_put(opp_entry);
\t\tif (FREQ_HZ_TO_KHZ(freq_val) == hw->max_freq[idx]) {"""


def canonical(raw):
    cfg = config_audit.parse_config(raw.decode("utf-8"))
    digest = hashlib.sha256(json.dumps(cfg, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode()).hexdigest()
    return len(cfg), digest


def verify_config(raw):
    count, digest = canonical(raw)
    if count != LOCK["config_count"] or digest != LOCK["config_canonical_sha256"]:
        raise ValueError(f"Original configuration mismatch: {count} keys, SHA256 {digest}")
    return {"count": count, "sha256": digest, "matches_original": True}


def replace_once(source, old, new, label):
    if source.count(old) != 1:
        raise ValueError("Unexpected " + label + " patch context")
    return source.replace(old, new, 1)


def modify(source):
    return replace_once(source, SUGOV_OLD, SUGOV_NEW, "schedutil")


def modify_walt(source):
    return replace_once(source, WALT_OLD, WALT_NEW, "WALT")


def modify_memlat(source):
    source = replace_once(source, MEMLAT_DECL_OLD, MEMLAT_DECL_NEW,
                          "memlat declaration")
    return replace_once(source, MEMLAT_RATIO_OLD, MEMLAT_RATIO_NEW,
                        "memlat counter ratio")


def modify_lmh(source):
    source = replace_once(source, LMH_DECL_OLD, LMH_DECL_NEW,
                          "LMH OPP declaration")
    source = replace_once(source, LMH_GET_OLD, LMH_GET_NEW,
                          "LMH OPP range references")
    return replace_once(source, LMH_NOTIFY_OLD, LMH_NOTIFY_NEW,
                        "LMH mitigation OPP reference")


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
        sugov = src/"kernel/sched/cpufreq_schedutil.c"
        walt = src/"kernel/sched/walt/cpufreq_walt.c"
        memlat = src/"drivers/devfreq/governor_memlat.c"
        lmh = src/"drivers/thermal/qcom/msm_lmh_dcvs.c"
        sugov.write_text(modify(sugov.read_text()))
        walt.write_text(modify_walt(walt.read_text()))
        memlat.write_text(modify_memlat(memlat.read_text()))
        lmh.write_text(modify_lmh(lmh.read_text()))
        expected = "\n".join((
            "drivers/devfreq/governor_memlat.c",
            "drivers/thermal/qcom/msm_lmh_dcvs.c",
            "kernel/sched/cpufreq_schedutil.c",
            "kernel/sched/walt/cpufreq_walt.c",
        ))
        if output("git", "diff", "--name-only", cwd=src) != expected:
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
