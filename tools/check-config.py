#!/usr/bin/env python3
"""Fail closed on core config regressions against the extracted reference."""
import pathlib
import sys

REQUIRED = {
    "CONFIG_ARM64": "y",
    "CONFIG_KSU": "y",
    "CONFIG_SCHED_THERMAL_PRESSURE": "y",
    "CONFIG_ARM64_4K_PAGES": "y",
    "CONFIG_MODULES": "y",
    "CONFIG_MODVERSIONS": "y",
    "CONFIG_PREEMPT": "y",
    "CONFIG_IKCONFIG": "y",
    "CONFIG_IKCONFIG_PROC": "y",
    "CONFIG_THERMAL": "y",
    "CONFIG_CPU_THERMAL": "y",
    "CONFIG_DEVFREQ_THERMAL": "y",
    "CONFIG_CPU_FREQ": "y",
    "CONFIG_CPU_FREQ_GOV_SCHEDUTIL": "y",
    "CONFIG_UCLAMP_TASK": "y",
    "CONFIG_SECURITY_SELINUX": "y",
    "CONFIG_QCOM_KGSL": "m",
    "CONFIG_QCOM_TSENS": "m",
    "CONFIG_SCHED_WALT": "m",
}
def load(path):
    return dict(line.split("=", 1) for line in pathlib.Path(path).read_text().splitlines()
                if line.startswith("CONFIG_") and "=" in line)
def main():
    if len(sys.argv) != 2:
        raise SystemExit("Usage: check_config.py path/to/.config")
    cfg = load(sys.argv[1])
    errors = [f"{key}: expected {expected}, got {cfg.get(key, 'unset')}"
              for key, expected in REQUIRED.items() if cfg.get(key) != expected]
    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1
    print("Core config guard passed; this does NOT establish root version, KMI or boot compatibility.")
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
