# Re:Kernel budget arbitration prototype

Design date: 2026-12-07. Independent research implementation, not a claim of world-first novelty.

## Architecture
Keep vendor control loops, Linux thermal safeguards and firmware in authority. Native WALT, KGSL and DDR regulators continue handling fast dynamics. A slow supervisory policy can recommend a measured joint CPU/GPU/memory profile instead of optimizing each clock independently. No uncalibrated frequency values and no kernel hot-path modifications here.

Five ordered operating-point domains: LITTLE, MID, PRIME, GPU, DDR. The index-to-frequency tables must be discovered and verified on the actual device; DDR vote may use bandwidth units rather than frequency. No assumption that indices correspond across drivers. A context identifier must encode ROM/build, device, game workload and visual settings, refresh, cooling/ambient, charge state and calibration version; mismatched contexts cannot share profiles.

Prototype in research/budget is a portable C shadow-mode selector. Inputs are supplied by a future telemetry/calibration adapter. A profile holds conservative estimates of p99 frame time, energy per presented frame, predicted maximum skin temperature and its valid starting-temperature range. Require at least 3 measurements and a prediction horizon of at least 3 minutes for admission; these are prototype gates, NOT release validation or statistical confidence guarantees. All estimates must be independently validated against held-out runs; 180-minute endurance remains mandatory. No hardware data is bundled, and no fabricated coefficients or profiles are presented as measured. Test values are synthetic.

Selection:
1. Reject invalid/stale data, non-normal vendor thermal condition, temperature at/above target, malformed/duplicate identity and invalid operating-point bounds. Return stock fallback, not an instruction to disable protections.
2. Reject mismatched profiles and every point outside current vendor/firmware-derived bounds or the calibrated temperature range. A profile's conservative projected peak may not exceed target (up to 40 C).
3. Among points meeting p99 deadline minimize estimated energy/frame. If none meets it but safe points exist, select fastest estimated point and explicitly report missed deadline. If no safe point, defer entirely to vendor.
4. Retain the current feasible profile only if both meet deadline and predicted energy savings do not exceed an explicit switching margin. This avoids small oscillations without delaying urgent constraint changes.

This is deterministic bounded work (max 256 profiles), integer arithmetic, no allocation, no sysfs writes, no root requirement. Duplicate-ID check is quadratic but intended for slow supervision only. Kernel integration would need separate adapters and locking/lifecycle review, hard bounds at each actuator, vendor arbitration, timeout and rollback. Shadow output has no authority over hardware.

## Compare existing mechanisms
- Android ADPF: https://developer.android.com/games/optimize/adpf — use actual/target work duration and thermal headroom only where available; thermal headroom is not degrees Celsius.
- Linux 5.10 Energy Model: https://origin.kernel.org/doc/html/v5.10/power/energy-model.html — reuse CPU model where calibrated, do not assume energy scale is physical watts.
- UCLAMP: https://kernel.org/doc/html/latest/scheduler/sched-util-clamp.html — existing performance constraint interface, not a replacement for frame telemetry.
- Qualcomm Adaptive Performance Engine: public concepts are research inspiration; proprietary implementation not reproduced or verified.

## Test
```sh
cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic research/budget/budget.c research/budget/test_budget.c -o /tmp/rk-budget-test
/tmp/rk-budget-test
```
Only synthetic policy tests. CI also runs address/undefined behavior sanitizers. No hardware writes or firmware replacement. SukiSU 40900 remains mandatory for any flashable release.

## Temporal shadow supervisor (Re:Power)
New tools/supervise_budget.py replays recorded, context-bound observations through the existing C selector. Exact bundle digest and ordered times required. Three consistent candidate observations, 2 s dwell, 3 s recovery, maximum 2 s sample gap; prototype constants, not measured optimum. Independently revalidate prior recommendation before holding it; immediate stock fallback on stale telemetry, vendor thermal rejection, invalid current profile or gap. No estimated deadline-feasible profile means fallback. Observed p99 miss removes switching margin and permits bypass of dwell but does not bypass confirmation or validation. Observed p99 is not evidence that any recommended state was applied. No actuators, no HAL replacement, no live scheduling. Nine synthetic tests against the compiled C library; previous Power HAL source audit CI 48097738962 and AOSP source CI 48097738912 passed. Physical calibration and full ROM build remain blocked.
