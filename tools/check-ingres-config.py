#!/usr/bin/env python3
"""Check essential device config after Kconfig dependency resolution; not a release gate."""
import sys
from pathlib import Path

REQUIRED = {
    "CONFIG_ARM64": "y", "CONFIG_ARM64_4K_PAGES": "y",
    "CONFIG_MODULES": "y", "CONFIG_MODVERSIONS": "y",
    "CONFIG_THERMAL": "y", "CONFIG_SECURITY_SELINUX": "y",
    "CONFIG_ARCH_WAIPIO": "y", "CONFIG_ARM_QCOM_CPUFREQ_HW": "m",
    "CONFIG_SCHED_WALT": "m", "CONFIG_QCOM_KGSL": "m",
    "CONFIG_QCOM_TSENS": "m", "CONFIG_QCOM_RPMH": "m",
    "CONFIG_QCOM_LLCC": "m", "CONFIG_QCOM_MEMLAT": "m",
    "CONFIG_DEVFREQ_GOV_QCOM_ADRENO_TZ": "m",
    "CONFIG_INPUT_XM_GAMEKEY": "m", "CONFIG_LEDS_AW_22XXX": "m",
    "CONFIG_BQ_FG_2S": "y", "CONFIG_BQ_FUEL_GAUGE": "y",
    "CONFIG_MI_CHARGER_M81": "y", "CONFIG_MI_THERMAL_MULTI_CHARGE": "y",
    "CONFIG_MI_THERMAL_INTERFACE": "m",
}
def inspect(path):
    cfg = dict(line.split("=", 1) for line in Path(path).read_text().splitlines()
               if line.startswith("CONFIG_") and "=" in line)
    return [f"{k}: expected {v}; got {cfg.get(k, 'unset')}"
            for k, v in REQUIRED.items() if cfg.get(k) != v]
if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: check-ingres-config.py .config")
    errors = inspect(sys.argv[1])
    if errors:
        print("\n".join(errors), file=sys.stderr)
        raise SystemExit(1)
    print("Selected ingres config requirements satisfied. Not proof of ABI or boot compatibility.")
