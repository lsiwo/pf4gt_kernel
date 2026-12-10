# Legacy 5.10 Qualcomm LMH thermal-pressure adapter

Date: 2026-12-11. Research-only compatibility design. This document does not modify the kernel driver, Device Tree, frequency tables, thermal trips or cooling policy.

## Pinned source evidence

- Legacy donor: `Ingres-Centre/android_kernel_xiaomi_sm8450@ee20622327b849e6c915746daf54d88617331e50`.
- Modern comparator: `Ingres-lab/android_kernel_xiaomi_sm8450@bf2deaf45de549b6f4e954039d9ad9f0c4822da5`.
- The exact source files inspected are `drivers/cpufreq/qcom-cpufreq-hw.c`, `drivers/base/arch_topology.c`, `arch/arm64/include/asm/topology.h`, `include/linux/pm_opp.h` and `drivers/opp/core.c`.

## API semantic difference

### 5.10

The ARM64 header maps `arch_set_thermal_pressure` to `topology_set_thermal_pressure`. That setter stores the supplied value directly as per-CPU thermal pressure. The existing Qualcomm 5.10 driver therefore computes capacity loss itself:

`capacity = capped_freq_khz * max_capacity / policy->cpuinfo.max_freq`

`pressure = max(0, max_capacity - capacity)`

and passes `pressure` to `arch_set_thermal_pressure()`.

### 6.6

The ARM64 header maps `arch_update_thermal_pressure` to `topology_update_thermal_pressure`. The latter accepts a capped frequency in kHz and performs the capacity conversion internally using `arch_scale_cpu_capacity()` and `arch_scale_freq_ref()`. The inspected 6.6 arch-topology code updates `capacity_freq_ref` from `policy->cpuinfo.max_freq` when the cpufreq policy is initialized.

**Port rule:** do not call the 6.6 API from 5.10, and do not pass a frequency value to the 5.10 setter. The 5.10 adapter must continue to pass a capacity-loss value.

## Proposed 5.10 adapter design

The candidate must preserve the existing 5.10 IRQ and polling lifecycle and change only how the reported scheduler pressure is calculated.

1. **Read the existing hardware field.** Continue using the donor's already-selected `offsets[REG_DOMAIN_STATE]` and its EPSs layout. Do not copy the modern `reg_current_vote = 0x704` mapping into an EPSs device. The old driver selects offsets through its own OF match data; its EPSs compatible is `qcom,cpufreq-hw-epss`, while the inspected 6.6 driver names its EPSs compatibles `qcom,cpufreq-epss` and `qcom,cpufreq-epss-pdmem`. No compatible string or register offset should be changed without the active ingres DT evidence.

2. **Normalize in the OPP domain.** Convert the raw hardware L-value to Hz (`raw_lval * xo_rate`), then call `dev_pm_opp_find_freq_floor()`. If and only if floor lookup returns `-ERANGE`, try `dev_pm_opp_find_freq_ceil()`. On success, use the updated `freq_hz` and always call `dev_pm_opp_put()`. If the OPP table is unavailable or lookup otherwise fails, retain the raw hardware-derived frequency and record a diagnostic; do not fabricate an OPP or silently replace the register reading. Convert the final value to kHz before comparing it with cpufreq frequencies. The 5.10 OPP API explicitly documents that floor/ceil update the input frequency and that callers must put successful OPP references.

3. **Derive the non-boost boundary from the existing LUT.** The 5.10 donor already flags LUT rows as `CPUFREQ_BOOST_FREQ` when `core_count != max_cores`. The 6.6 implementation records the last non-boost row before the first boost-flagged row. A 5.10 candidate may mirror that walk using its existing `c->table` flags, but it must leave the value zero if no valid non-boost row exists. Do not infer the boundary from an assumed Snapdragon frequency or a copied table.

4. **Separate scheduler pressure from polling state.** Keep returning the normalized hardware capped frequency to the existing poll loop. Do not replace that return value with `policy->cpuinfo.max_freq` merely to clear scheduler pressure; the poll loop needs the real cap to decide whether to keep polling or re-enable the interrupt. For the scheduler update, start with full capacity. Only compute a capacity loss when a valid policy exists and both conditions hold: the hardware cap is below the current requested frequency, and the cap is below the valid highest non-boost frequency. Otherwise report zero thermal pressure. This mirrors the modern Qualcomm distinction between a real thermal cap and a core-count boost limit without changing the underlying hardware throttle.

5. **Keep the 5.10 scaling reference.** For a valid policy, use the donor's `policy->cpuinfo.max_freq` as the capacity reference, as the existing 5.10 code does and as the inspected 6.6 topology initialization supplies to `capacity_freq_ref`. Guard against a missing policy or zero maximum frequency and clear stale pressure rather than dividing by zero.

6. **Do not change safety controls.** Do not change LMH IRQ handling, poll interval, thermal trips, cooling-device registration, OPP voltage/frequency values, boost enablement, voltage, clocks, or GPU thermal limits. This adapter only changes scheduler accounting; it must never disable or relax hardware throttling.

## Host-only model checks

`tools/test-lmh-thermal-pressure-model.py` is a small reference model for the proposed arithmetic and decision boundaries. It covers OPP floor/ceil/raw fallback, LUT boost boundary selection, requested-frequency equality, non-boost boundary equality, normal capacity loss, missing policy and over-maximum values. All 16 host-only cases passed in CI run `48674280089`; both `source-check` and `budget-model` jobs completed successfully.

Passing this model does **not** prove that the kernel C implementation compiles, that the actual DT selects the EPSs mapping, or that LMH telemetry is accurate on the phone.

## Current installed-baseline evidence

A saved read-only probe dated 2026-12-09 records the currently running kernel as `5.10.256-gki-BEPADAAN-kingD2N`. The recovery donor is a different source revision, 5.10.269. The ROM probe sees the vendor and vendor_dlkm module roots and lists loaded module names including `qcom_cpufreq_hw` and `msm_lmh_dcvs`, but its module-file inventory is empty: no module binaries, hashes, symbol CRCs or complete KMI comparison are available. Therefore the 5.10.269 source candidate is not yet demonstrated compatible with the current 5.10.256 kernel/vendor module set.

The saved property snapshot reports `ro.boot.dtb_idx=2` and `ro.boot.dtbo_idx=3`, but it does not contain the selected DTB/DTBO binaries or their decoded nodes. Indices alone cannot establish the active CPUFreq compatible, register map or OPP data. The available project/library search did not surface the corresponding DTB/DTBO images or vendor module files.

## Required gates before writing or enabling the C patch

- Exact active ingres DTB/DTBO and active CPUFreq compatible, register resource and interrupt mapping.
- Actual OPP table and CPUFreq LUT, including boost flags and their ordering.
- Runtime read-only capture of requested frequency, LMH cap, thermal pressure, thermal zones and cooling state under the same workload.
- A paired baseline/candidate kernel build and static ABI/module checks.
- Controlled device testing confirming that hardware thermal caps and emergency protections remain effective.

Until these inputs exist, the C backport remains **blocked**. The design and host model are research artifacts only; no kernel driver patch has been applied.
