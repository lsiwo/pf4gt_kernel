# SM8450 cross-generation CPU/GPU transfer audit

Date: 2026-12-11. Research only; no kernel source, frequency table, device tree, firmware or runtime policy is changed by this audit.

## Exact comparison inputs

- Re:Kernel recovery donor: `Ingres-Centre/android_kernel_xiaomi_sm8450@ee20622327b849e6c915746daf54d88617331e50` (5.10.269).
- Modern SM8450 comparator A: `Ingres-lab/android_kernel_xiaomi_sm8450@bf2deaf45de549b6f4e954039d9ad9f0c4822da5` (6.6.144 lineage-24.0), as pinned in [kernel base selection](kernel-base-selection.md).
- Saved device observation: `ingres-rom-local-20261209-r3.json` records `msm_kgsl`, `msm_lmh_dcvs`, `memlat`, `sched_walt` and `llcc_qcom` among loaded modules. Its module-file inventory is empty, so this is not a vendor KMI or binary inventory. It is a dated observation, not a live capture.

## CPU findings

### schedutil

The 6.6 comparator already contains the `!sg_policy->need_freq_update` exception in the single-CPU busy-downscale guard. That corroborates the narrow 5.10.269 schedutil correction: a pending policy-limit recalculation must not be suppressed by the normal busy-CPU hysteresis. It does not justify removing the ordinary busy-downscale guard.

### WALT

The inspected 6.6 `waltgov_update_next_freq()` still calls `waltgov_up_down_rate_limit()` unconditionally after checking equality. It does not first test whether the previous stored request is within the current policy min/max. The 5.10 candidate's out-of-range exception remains a distinct correctness fix; normal in-range directional hysteresis must remain intact.

### Qualcomm LMH OPP references

The inspected 6.6 `drivers/thermal/qcom/msm_lmh_dcvs.c` still has four successful floor/ceil OPP lookup sites in the two limits paths and no `dev_pm_opp_put()` in that file. This supports retaining the guarded OPP-reference cleanup in the 5.10 candidate. The cleanup must not alter frequency selection, OPP tables, cooling states or thermal thresholds.

### Newer hardware thermal-pressure normalization — candidate, not yet portable

The 6.6 `drivers/cpufreq/qcom-cpufreq-hw.c` adds a more explicit LMH thermal-pressure path:

- Read the hardware throttle vote from the SoC-specific current-vote or domain-state register.
- Normalize the reported frequency to a registered OPP using floor/ceil lookup, then release the returned OPP reference.
- Compare the throttled frequency with the cpufreq-requested frequency.
- Track `last_non_boost_freq` so core-count boost limitations are not incorrectly reported as thermal pressure.
- Publish the resulting pressure to scheduler capacity tracking.

The pinned 5.10 donor already publishes thermal pressure from its EPSs domain-state register, but the inspected path does not contain the newer OPP normalization or `last_non_boost_freq` discrimination. This is a promising backport candidate because it may avoid overstating thermal pressure when a non-thermal boost limit is active; it is not evidence that the phone is currently misreporting pressure.

The modern EPSs data table uses `reg_domain_state = 0x20`, `reg_intr_clr = 0x308`, `reg_perf_state = 0x320` and `reg_cycle_cntr = 0x3c4`; the 5.10 donor's EPSs offset table has matching values. That similarity is not enough to enable the path: the modern driver also supports a separate `reg_current_vote` mapping, and the actual phone's active DT compatible, register resource, OPP table and boost rows must be established from its matching DTB/DTBO and runtime evidence. The 5.10 and 6.6 thermal-pressure APIs also differ (`arch_set_thermal_pressure` versus `arch_update_thermal_pressure`), so this is not a copy-paste backport.

**Decision:** retain as a research candidate only. Do not change the live LMH reporting path until the actual ingres device-tree binding and OPP table are verified.

## GPU and memory findings

### Adreno TZ

The inspected 6.6 `governor_msm_adreno_tz.c` retains the same extended-busy policy: after the vendor 50,000-microsecond threshold it requests the full jump to power level 0. It does not provide a newer step-limited algorithm. KGSL still applies its own power-level constraints. No burst-step cap or thermal-limit bypass is justified without matched GPU frequency, busy-time, thermal and frame-time traces.

### KGSL versus mainline DRM

The 6.6 ingres config explicitly says KGSL and vendor display are external modules and leaves `CONFIG_DRM_MSM` disabled. The repository contains a mainline DRM/MSM driver, but that is not the selected ingres graphics stack in this config and is not a drop-in replacement for the current Android vendor KGSL interface. The 5.10 donor contains the KGSL Adreno Gen7/GMU/HWSCHED/RPMh code paths; the saved device observation lists `msm_kgsl` as loaded. Preserve the matching KGSL/vendor ABI rather than transplanting the DRM driver or newer GPU firmware.

### Memlat and bandwidth governors

The 6.6 ingres tree does not contain `drivers/devfreq/governor_memlat.c`; the 5.10 Memlat counter-width correction is therefore not a direct file-level backport from this comparator. The 6.6 tree does retain Adreno TZ and GPU bandwidth monitoring, but no verified evidence from this source comparison demonstrates a better safe gaming policy. Keep the 5.10 Memlat correction isolated and retain current GPU bandwidth/thermal controls until measurements justify a change.

### Profile-guided optimization (AutoFDO)

The 6.6 ingres device configuration enables Clang AutoFDO for the built-in kernel and selected modules. Its checked-in `kernel.afdo` profile is 21,731,421 bytes (source object identity: `494aec11ae6c7ab0a033d4665c4226cee4ee962c`). The device configuration comments describe a CoreSight ETE profile recorded on the device under a mixed application/network/storage/process workload, plus module profiling for KGSL, display and ntsync. The same comments report improvements in kernel microbenchmarks and wakeup/exec instruction-cache metrics, but do not establish a gaming FPS or energy/frame improvement.

This profile is tied to a different kernel revision, configuration, compiler and workload. It must not be copied into the 5.10.269 candidate. AutoFDO remains a promising technology to evaluate only after an exact baseline/candidate toolchain and configuration are fixed and a fresh gaming-representative profile can be collected for that same source. The 6.6 configuration's `-mtune=cortex-a710` comment reports no result outside roughly 1–2% noise and about 2% image growth; do not adopt it as a claimed optimization. The same configuration reports that FullLTO with AutoFDO required roughly 40 GB RAM with expected gains within measurement noise, while ThinLTO is the normal perf profile. This reinforces that FullLTO is not automatically a performance win and should not be launched without resource authorization.

## Transfer decisions

| Area | Finding | Decision |
|---|---|---|
| schedutil limit recalculation | 6.6 already has the narrow guard | Keep 5.10 backport candidate |
| WALT stale out-of-range request | Still not fixed in inspected 6.6 WALT | Keep isolated 5.10 correction |
| LMH OPP reference lifecycle | 6.6 LMH file still lacks puts | Keep guarded cleanup |
| LMH thermal-pressure normalization / boost discrimination | Newer implementation exists; DT/OPP mapping unverified | Candidate only; blocked on DTB/DTBO and runtime evidence |
| Adreno TZ burst | Same full-burst policy in 6.6 | No change without traces |
| KGSL/DRM | 6.6 ingres config disables DRM_MSM and expects external KGSL | Preserve KGSL; no driver swap |
| Memlat | 6.6 comparator lacks the 5.10 governor file | No direct transplant |

## Device-tree evidence availability

The inspected public `Ingres-lab/android_device_xiaomi_ingres` device tree at `2ce6e6f1beb81658a760afed790b6edb61fae94d` provides Android board configuration and small Wi-Fi firmware files, but no actual DTB/DTBO image. Its 6.6 kernel source tree exposes generic SM8450 DTS files (HDK/QRD and `sm8450.dtsi`), not an ingres board DTS; the vendor DTS path is external to that repository. The 5.10 donor also lacks the phone-specific board DTS. A saved property snapshot reports boot-selected DTB/DTBO indices, but indices do not identify the register bindings or substitute for the selected blobs.

Therefore neither the public 6.6 source nor the current source inventory proves which CPUFreq compatible, LMH register resource, OPP rows or boost flags the owner's currently installed firmware selects. Do not infer the active mapping from the platform name or from a sibling board's DTS.

## Evidence still required

- Matching ingres DTB/DTBO and the actual active CPUFreq compatible/register resources.
- Actual CPU OPP and boost rows, including the last non-boost frequency.
- Read-only runtime CPU policy, KGSL/devfreq, thermal-zone and cooling-device capture from the current phone.
- Vendor module hashes and exact module ABI comparison.
- Matched baseline/candidate gaming traces before any governor or GPU burst policy changes.

No new clock, voltage, OPP, governor default, GPU firmware, thermal threshold or cooling policy has been changed. This document is a source comparison, not a hardware validation or release approval.
