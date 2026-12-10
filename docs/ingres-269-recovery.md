# Recovery after reported bootloop

The 5.10.272 ThinLTO candidate failed to boot on the owner's existing ROM. Do not retry the v1 or v2 image. v2 only repaired unsigned AVB layout, not kernel compatibility. The original boot is the recovery reference, SHA256 821273cb137c82d878a50722d4460a2b591f0a216f20b409fa340a924c51ad35. Its Image identifies Linux 5.10.269-gki-gee20622327b8-dirty, Clang 22.0.2 build 15071444, FullLTO. The exact upstream commit exists, but dirty local changes are unknown. No promise of source identity or boot.

New independent lane pins the discovered source and a candidate AOSP Clang r596125 checkout, requires the full compiler version line and all 6250 canonical configuration values to match the supplied boot. It stops on any difference. For CI, reconstruct using donor fragments and the observed DEBUG_FS/PAGE_OWNER/PAGE_PINNER and FullLTO settings. For local builds, supply the original extracted config with --original-config; the original config is not committed. CI artifacts contain newly resolved configs only, not the uploaded boot.

The first strict candidate built in CI 47924290482 contained one schedutil correction only. A separate research candidate on branch `research/269-walt-memlat-fixes` adds two narrowly scoped corrections: WALT bypasses directional rate limiting only when its previous requested frequency is outside the current policy bounds; memlat divides the full-width instruction/access counters before saturating the trace ratio to 32 bits. The baseline remains unmodified. The Adreno busy-time burst policy is deliberately not changed: its step cap is a performance experiment, not a confirmed defect. A fourth, isolated correction now releases OPP references returned by both floor/ceil lookups in `limits_dcvs_get_freq_limits()` and the successful floor/ceil lookup in `limits_mitigation_notify()`. The pinned OPP core explicitly requires callers to invoke `dev_pm_opp_put()` after use. This cleanup does not change frequency selection, OPP tables, cooling states or thermal thresholds. The expanded four-file candidate has not yet been compiled by FullLTO CI. Do not claim improved performance until measured; compare actual baseline/candidate CRC tables and ROM modules before any boot test; original kernel release identity and module ABI need independent checks. No new flashable image produced by this lane.

If a failed test leaves the phone in a bootloop, recover the original boot on the same affected slot using the device's known recovery procedure. Do not erase data or flash both slots. Do not disable AVB/SELinux or thermal protection.

## Next read-only device evidence

The four-file research lane must not be flashed. Before changing any CPU/GPU policy, collect the current runtime state with the existing read-only probe on the owner's computer (one authorized ADB device connected):

```sh
python3 tools/probe-glacier.py ingres-runtime.json
```

The probe records `ro.board.platform` and `ro.soc.model` when exposed by the ROM, plus CPUFreq policy/governor and frequency nodes, KGSL GPU/devfreq state, thermal-zone temperatures/trips, cooling-device states and hashes of allowlisted thermal/power-hint configs. Missing SoC properties remain unknown; compare observed values with the ingres/SM8450 target rather than inferring them from the codename. It does not tune the phone. Review the JSON locally before sharing; do not use `--include-configs` unless the actual config text is specifically needed. This capture still does not replace calibrated surface-temperature, energy, FPS or latency trials.

All ten R1 gates remain blocked. 

## Verified local extraction
Run `python3 tools/extract-269-config.py boot.img original-269.config` on the owner's build computer. It accepts only the pinned original boot and kernel hashes, extracts a single bounded IKCONFIG gzip stream, verifies its exact raw config hash and refuses to overwrite an existing output. Pass `--original-config original-269.config` to the recovery builder. Six synthetic tests passed locally and actual extraction from the supplied 192 MiB boot matched the pinned raw and canonical hashes (6250 settings). The image and full extracted config are not committed. CI run 47918258153 is in progress, with recovery builder tests passed; not restarted. This is a local extraction aid, not a proof of source identity, compiled config, KMI or device boot.

## Toolchain correction after first strict build
Run 47918258153 stopped in both variants before configuration: AOSP checkout c85766b30cc6996057b3414cb30a8b2f0f98f75c reported build 15682573, not original 15071444. The official AOSP commit [9b144befdfd93b90e02c663504fb9f4b95f9faf8](https://android.googlesource.com/platform/prebuilts/clang/host/linux-x86/+/9b144befdfd93b90e02c663504fb9f4b95f9faf8), committed 2026-03-24, explicitly identifies Clang 22.0.2 r596125 build 15071444. Both lock and CI checkout corrected. Exact compiler version and original canonical config checks remain unchanged. Actual toolchain execution and resolved configuration remain pending. Local config extraction tests passed source CI 47919468389. No claim that this explains the device bootloop.

## FullLTO host retry and same-run output
Both jobs in 47920098714 passed the exact Clang build 15071444 and canonical 6250-key config screen, reached `LTO vmlinux.o`, then runner shutdown SIGTERM/143. Cause not proven; memory pressure is a hypothesis, not a diagnosis. Retry uses one linker thread, runner-only extra swap when workspace permits, memory logging and elapsed resource statistics. No target Kconfig or LTO mode changes. Successful jobs preserve actual Image, config, symbol table, source patch and provenance with checksums. A dependent same-run comparison independently checks both packages and requires exact export preservation, including no additions; it reports the actual kernel release without spoofing the original dirty version. New comparison code and host retry pending CI. No flashable boot image or release approval.

## Recovery comparison regression tests
Ten synthetic regression cases cover equal exports, changed CRC, added/removed exports, damaged Image, resealed incorrect layout/config, mixed project revisions, unexpected patch files and kernel release mismatch reporting. Source-checks runs these without triggering a fresh FullLTO build. The active 47924290482 run stays pinned to its original commit; no build restart. A passing synthetic fixture is not vendor KMI or device compatibility. Test execution pending.

## Four-file candidate source CI

The isolated schedutil + WALT + Memlat candidate's transformation tests and the updated same-run comparator regression suite passed ReKernel source checks CI 48664749302 and 48664756804. Both `source-check` and `budget-model` jobs completed successfully for those earlier three-file revisions. A further review confirmed the schedutil candidate preserves its busy-CPU downscale guard for ordinary updates and bypasses it only while a policy-limit recalculation is pending. The WALT candidate preserves normal directional rate limiting when the previous request is within policy bounds, bypasses it only for stale out-of-range requests, and preserves the initial-zero case. Memlat boundary tests cover 32-bit overflow, zero denominator, saturation and ordinary ratios.

The expanded four-file candidate also adds guarded `dev_pm_opp_put()` calls for the OPP references acquired in the Qualcomm LMH limits path. The pinned OPP core explicitly documents that callers must release returned OPP references. The LMH transformation regression passed in budget-model CI 48667510585. The four-file candidate builder, exact four-file paired comparator fixture and source-checks both passed in CI 48667758120. The additional cross-check that keeps the candidate builder, comparator and synthetic artifact fixture in sync passed both `source-check` and `budget-model` in CI 48667937530. A queued workflow for an earlier revision (48668147851) failed because its synthetic comparator fixture still listed only three files; the corrected four-file fixture and subsequent checks passed. A read-only follow-up also checked adjacent Qualcomm limit paths: qti_devfreq_cdev releases its successful OPP lookup, qcom-cpufreq-hw only queries the OPP count in the inspected path, and qti_cpufreq_cdev has no OPP lookup. No further patch was warranted there. These are host-side tests and source inspection, not execution of the kernel C code. The separate `Ingres 5.10.269 strict recovery` FullLTO workflow has not been dispatched for this branch; no four-file Image, paired binary report, device boot or vendor KMI validation exists.


## SoC identity evidence

The ReProbe identity payload now includes `ro.board.platform` and `ro.soc.model` when available. These are optional read-only properties; a missing value is unknown, not confirmation of the target SoC. The tests for present and absent SoC properties passed both CI jobs in run 48669881222. The actual values on the owner's phone still need to be observed before any device-specific compatibility conclusion.


## Exact donor applicability CI

The historical patch-stack source job fetches the provisional `db5ba085...` tree; its success is not evidence that the recovery candidate applies to the locked 5.10.269 donor. The added `tools/check-269-source.py` separately fetches the exact locked revision `ee20622327b849e6c915746daf54d88617331e50`, applies the four recovery transformations in a temporary clean checkout, verifies that only the four intended source files changed, and runs `git diff --check`. The check and both CI jobs passed in run 48670539837. It does not compile the kernel or validate vendor KMI, ROM compatibility or boot.
