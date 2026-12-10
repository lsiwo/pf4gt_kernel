# SM8450 control-path error audit — 2026-12-11

## Scope and provenance

This audit is against the exact 5.10.269 donor source pinned by `sources/ingres-boot-recovery.lock.json`:

- `Ingres-Centre/android_kernel_xiaomi_sm8450@ee20622327b849e6c915746daf54d88617331e50`
- The paired build uses the pinned AOSP Clang r596125 toolchain and the canonical 6,250-setting configuration check.
- This is not proof that the donor source is identical to the owner's running 5.10.256 kernel. The original kernel identifies as `5.10.256-gki-BEPADAAN-kingD2N`; its dirty local source changes and vendor KMI remain unknown.

The available read-only device snapshot identifies ingres / SM8450 and reports the Qualcomm CPUFreq, WALT scheduler, Memlat, KGSL and TSENS-related modules as loaded. It does not capture the active CPUFreq governor, GPU driver state, thermal-zone sensors/trips or a complete vendor-module inventory. Therefore this audit does not attribute the phone's observed heating to any one governor or driver.

## Confirmed source-level defects and corrections

### CPUFreq schedutil — policy-limit update can be suppressed

In `sugov_should_update_freq()`, a policy-limit change sets `need_freq_update` and forces a recalculation. `get_next_freq()` resolves the requested frequency against the current policy limits. In the single-CPU path, however, the busy-CPU heuristic can replace that newly resolved value with the previous `sg_policy->next_freq`. `sugov_update_next_freq()` then clears `need_freq_update` and can conclude that no update is needed because the stale value was restored. This can retain a request that is no longer inside the policy's new min/max bounds.

The existing 5.10.269 recovery candidate adds `!sg_policy->need_freq_update` to the busy-CPU downscale guard. The same-run baseline/candidate FullLTO build completed in CI run 47924290482 for that one-file candidate. This is compile evidence only; no device runtime or thermal result is claimed.

### WALT — directional rate limit can retain an out-of-range previous request

The WALT limits path marks the policy for recalculation and resolves a new frequency against the current cpufreq bounds. `waltgov_update_next_freq()` then applies up/down rate limiting relative to the previous `wg_policy->next_freq` without first checking whether that previous value is still within the current policy min/max. After a limit reduction, the old value can therefore delay the correction.

The research candidate changes this so directional rate limiting remains in force during ordinary load changes, but is bypassed when the previous stored request is outside the current policy bounds. The hunk's old context matches the pinned 5.10.269 source. It has not yet been compiled or run on hardware.

### Memlat — 64-bit counter is narrowed before division

`struct dev_stats` stores `inst_count` and `mem_count` as `unsigned long`. The existing code assigns `inst_count` to an `unsigned int ratio` before dividing by `mem_count`. On ARM64, a counter above `UINT_MAX` is truncated before the division, which can materially distort the instructions-per-access ratio used by the memory-latency vote logic.

The research candidate now divides at `unsigned long` width and saturates the resulting ratio to `UINT_MAX` only when narrowing for the existing trace/threshold ABI. The source hunk matches the pinned 5.10.269 tree. This is a correctness/robustness correction; it is not evidence of a measured FPS or temperature gain. It has not yet been compiled or run on hardware.

## Deferred experiments and incompatible patches

- The Adreno TZ busy-time path requests the highest performance level after its vendor busy-time threshold. A configurable burst-step cap exists as an experimental patch, but it changes performance policy and may worsen frame deadlines or energy per frame. It is deliberately excluded until trace-based gaming measurements exist.

### Adreno TZ burst remains subject to KGSL thermal limits

In the pinned `governor_msm_adreno_tz.c`, the extended-busy path requests a jump to power level 0 when accumulated GPU busy time exceeds the vendor `CEILING` (50,000 microseconds). This is a governor request, not a direct clock write. `kgsl_devfreq_target()` maps the requested frequency to a KGSL power level and calls `kgsl_pwrctrl_pwrlevel_change()`; that path calls `kgsl_pwrctrl_adjust_pwrlevel()` and `_adjust_pwrlevel()`, which clamp the result against the active thermal power-level bounds and configured min/max limits before programming the GPU clock.

Therefore the burst request does not, in the inspected path, bypass KGSL's thermal power-level clamp. No change to the burst threshold or a step cap is justified without matched GPU busy/frequency, thermal and frame-time traces. The actual ingres GPU OPP table and thermal binding still require the matching device tree and runtime evidence.
- The historical schedutil I/O-boost-cap patch has at least one hunk whose old context does not match the pinned 5.10.269 source. It must not be applied blindly.
- The four historical patches were originally based on a different 5.10 source revision. A line-context match is not equivalent to a full patch-application test, compile or runtime validation.

## Configuration facts versus runtime facts

The donor ARM64 Kconfig defaults to schedutil unless a build configuration overrides it. The waipio vendor fragment includes WALT, Memlat, KGSL and Adreno TZ as modules. The device snapshot shows WALT and Memlat-related modules loaded, but does not identify which governor is currently active. Vendor userspace may switch governors after boot; the active value must be read from the running device before attributing behavior.

No CPU voltage/OPP table, per-policy runtime limits, GPU frequency residence, thermal trip table, skin-temperature trace, battery power trace or controlled gaming run is available in the current evidence. No voltage, frequency table, thermal threshold, cooling state or firmware behavior has been changed.

### Existing read-only runtime capture

The repository already contains `tools/probe-glacier.py`; a duplicate collector is not needed. It selects exactly one authorized ADB transport, checks that ingres identity and transport remain stable, and records the board platform (`ro.board.platform`) and SoC model (`ro.soc.model`) when the ROM exposes them, along with CPUFreq policy/governor/frequency nodes, KGSL GPU/devfreq state, thermal-zone type/temp/mode/trip points, cooling-device state, and hashes of allowlisted vendor/ODM thermal and power-hint configuration files. Missing platform properties remain unknown; they are not silently inferred from the device codename. It does not write sysfs/tracefs or change device settings. Configuration contents are excluded unless the operator explicitly supplies `--include-configs`; hashes and node values are still local diagnostic data and should be reviewed before sharing.

On the owner's computer, after connecting and authorizing only the Poco F4 GT, the read-only capture command is:

```sh
python3 tools/probe-glacier.py ingres-runtime.json
```

The optional parser self-check is `python3 tools/probe-glacier.py --self-test`. A successful local capture is not itself hardware validation: it does not measure calibrated surface temperature, battery energy, sustained FPS or input-to-display latency.

## Thermal and hardware-limit path — preserved, not bypassed

Static inspection of the pinned donor shows several independent limit/protection paths:

- `qcom-cpufreq-hw` reads the hardware DCVSH frequency limit, publishes thermal pressure to the scheduler and polls until the hardware frequency is no longer above the limit.
- `msm_lmh_dcvs` maps the hardware OSM limit to a CPU OPP using floor/ceil lookup.
- `qti_cpufreq_cdev` applies CPU maximum-frequency constraints through `FREQ_QOS_MAX`; `qti_devfreq_cdev` applies device-frequency constraints through `DEV_PM_QOS_MAX_FREQUENCY`.
- TSENS threshold interrupts trigger thermal-zone updates.

No safe basis was found to weaken or remove any of these mechanisms. The donor tree does not contain an ingres/SM8450 board DTS under its Qualcomm DTS directory, so the actual phone's OPP tables, thermal trips, sensor mapping and cooling bindings cannot be verified from this source alone. Those values require the owner's matching vendor device tree/DTB/DTBO and read-only runtime observations.

### LMH OPP lookup reference lifecycle

The pinned `drivers/thermal/qcom/msm_lmh_dcvs.c` performs four OPP lookups: floor and ceil in `limits_dcvs_get_freq_limits()`, and floor plus an optional ceil fallback in `limits_mitigation_notify()`. All are `dev_pm_opp_find_freq_floor/ceil()` calls. The same pinned tree's `drivers/opp/core.c` explicitly requires callers to invoke `dev_pm_opp_put()` for each successfully returned OPP; `linux/pm_opp.h` is already included by the LMH driver.

The four-file research candidate adds guarded releases for the two lookups in the first function and for whichever lookup succeeds in the second function. Failed `ERR_PTR` results are not released; when floor returns `-ERANGE`, the optional ceil fallback is the only result eligible for release. The frequency values are consumed before release. This is a reference-lifecycle cleanup only: it does not change frequency selection, OPP tables, thermal thresholds, cooling states or hardware limits.

The transformation and exact four-file comparator tests passed source CI (runs 48667510585, 48667758120 and 48667937530). These are host-side patch/source checks, not a compiled kernel or runtime result. The four-file FullLTO paired build and same-run binary/export comparison remain unrun.

Adjacent Qualcomm limit paths were checked for the same ownership issue. `qti_devfreq_cdev.c` checks the result of `dev_pm_opp_find_freq_floor()` and calls `dev_pm_opp_put()` on success; `qcom-cpufreq-hw.c` only queries `dev_pm_opp_get_opp_count()` in the inspected path; `qti_cpufreq_cdev.c` contains no OPP lookup. No additional reference-release patch is justified in those three files by this review. This is a scoped inspection of the pinned files, not a repository-wide proof that every OPP reference is balanced.

## Current status and next gates

- [x] Static source analysis of schedutil, WALT, Memlat, Adreno control paths and LMH OPP lookup lifecycle.
- [x] Preserve the existing one-file schedutil candidate and its recorded CI result.
- [x] Prepare the isolated four-file research candidate for schedutil + WALT + Memlat + LMH reference cleanup.
- [x] Pass host-side patch transformation, boundary-model and exact four-file comparator source checks (latest code revision CI 48667937530).
- [ ] Run the strict paired baseline/candidate FullLTO build for the four-file candidate; not launched pending resource authorization.
- [ ] Compare same-run Image, configuration and Module.symvers; require unchanged exports.
- [ ] Owner runs the existing read-only `tools/probe-glacier.py` capture on the authorized ingres device and reviews the local JSON before sharing.
- [ ] Verify exact vendor module/KMI compatibility against the owner's original boot and ROM.
- [ ] Only then consider controlled device testing; retain all vendor thermal protections.

This branch is research-only. It does not produce a flashable release, approve installation, or establish that the 40 °C / three-hour gaming target has been met.

## Follow-up source CI evidence

The three-file recovery transformation, WALT policy and GPU/Memlat decision checks, and paired-comparator regression tests completed successfully in CI runs 48664749302 and 48664756804.

The four-file candidate adds guarded OPP reference releases in the Qualcomm LMH limits path. Its LMH transformation passed budget-model CI 48667510585. The exact four-file candidate/comparator fixture passed both jobs in CI 48667758120. A further builder/comparator/fixture consistency test passed both `source-check` and `budget-model` in CI 48667937530. A queued workflow on an earlier revision (48668147851) failed because its synthetic fixture still described the three-file diff; the corrected four-file fixture and follow-up checks passed. This does not include a FullLTO baseline/candidate build for the four-file branch. Actual paired Image/Module.symvers comparison, vendor KMI and physical-device validation remain open.


### ReProbe SoC identity coverage

The read-only identity inventory now also records `ro.board.platform` and `ro.soc.model` when exposed by the ROM. They remain optional: absent properties are reported as unknown rather than inferred or treated as proof of the SM8450 board. Regression tests cover both observed values and an unavailable SoC model. Both jobs passed on the updated revision in CI run 48669881222; the ReGlacier parser self-check was also integrated and passed in CI run 48669572871. This validates host-side evidence collection logic only; no physical phone identity has yet been captured.


### Exact 5.10.269 candidate applicability check

The general historical patch workflow still fetches `db5ba085d8220a0f1c7d5d27b1bebe38574a55b8`; its historical patch-stack pass must not be interpreted as validation of the 5.10.269 recovery candidate. A separate `tools/check-269-source.py` now fetches the exact recovery lock revision `ee20622327b849e6c915746daf54d88617331e50`, applies the four builder transformations in a temporary clean tree, requires exactly the four intended changed paths, and runs `git diff --check`. The new exact-source check and both workflow jobs passed in CI run 48670539837. This is source applicability evidence only: no kernel compile, binary comparison, device test or release approval.


## Cross-generation transfer research

The pinned 6.6.144 A comparison and its transfer decisions are recorded in [the SM8450 cross-generation audit](sm8450-cross-soc-transfer-audit.md). No 6.6 driver or firmware has been transplanted. The only new CPU-side idea retained for further review is OPP-normalized, boost-aware LMH thermal-pressure reporting, blocked until the phone's actual DTB/DTBO, active cpufreq compatible and OPP table are available.
