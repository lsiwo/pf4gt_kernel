# Re:Probe identity and ROM module inventory audit — 2026-12-11

## Evidence reviewed

Two owner-supplied read-only snapshots were reviewed:

- `ingres-rom-local-20261209-r3.json` (2026-12-09 19:25 UTC)
- `ingres-baseline.json` (2026-12-09 19:19 UTC)

Both identify the device as `ingres`, ARM64. The baseline snapshot identifies the SoC as SM8450 / platform taro, reports kernel `5.10.256-gki-BEPADAAN-kingD2N`, SELinux Enforcing and verified boot green. These are recorded observations, not a binary attestation.

## Identity consistency issue

The r3 snapshot reports:

- `ro.build.version.release`: `17`
- SDK: `37`
- system build fingerprint release segment: `14` (`.../ingres:14/...`)
- vendor fingerprint release segment: `14`

The system release and system fingerprint disagree. This may be stale/preserved build metadata or a collection/environment inconsistency; the available evidence does not determine which. Do not infer the installed ROM lineage, vendor compatibility or kernel compatibility from this combination alone.

The Re:Probe research branch adds a non-fatal, hash-bound `identity_warnings` entry when the numeric Android release in `ro.build.version.release` disagrees with the system fingerprint release segment. It deliberately warns rather than rejecting or rewriting the reported values. The vendor fingerprint is not compared to the system release because vendor and system versions can legitimately differ.

## Module inventory limitation and correction

The r3 snapshot reports `/vendor/lib/modules` and `/vendor_dlkm/lib/modules` as visible, ODM and other module roots unavailable, but its module file list is empty. It separately reports loaded module names.

The previous probe used non-recursive globs at the top level of each module root. Therefore an empty file list did not prove that there were no module files: nested module directories were not scanned. The probe now uses a read-only recursive `find` over the visible roots, hashes only regular `.ko`, `.ko.xz`, `.ko.zst` and `.ko.gz` files, and records normalized absolute paths. The corresponding path validators and local mirror/ABI audit now accept validated nested paths while rejecting traversal, unrelated roots and duplicate paths. The local mirror still copies only files whose hashes were observed and rechecks the connected ROM identity.

This correction has passed synthetic source checks in CI; it has not yet been run against the physical phone. No proprietary module bytes were pulled or uploaded by this work.

## Loaded control-path modules

The r3 loaded-name snapshot includes (among others):

- CPUFreq / hardware limits: `qcom_cpufreq_hw`, `msm_lmh_dcvs`, `qti_cpufreq_cdev`, `cpu_voltage_cooling`
- thermal: `qcom_tsens`, `qti_devfreq_cdev`, `thermal_pause`, `bcl_soc`
- scheduler / memory: `sched_walt`, `memlat`, `qcom_rimps`
- GPU: `msm_kgsl`

These names show that relevant driver modules are loaded, but do not reveal the active governor, frequency tables, cooling states, GPU frequency residency or sensor temperatures. A loaded module name is not a hash of the running module binary.

## Remaining device evidence

The baseline snapshot reports GPU driver state, thermal zones and battery telemetry as unavailable. The r3 snapshot does not provide actual CPUFreq policy files, thermal-zone readings, cooling-device states or KGSL devfreq values.

The read-only `tools/device-baseline.sh` collects those sysfs observations without changing tuning, voltage, thermal limits or device state. Its `readnode` helper now emits explicit `unavailable` records for unreadable nodes, and the property set includes system/vendor fingerprints, Android SDK, ABI and verified-boot state.

The new `tools/collect-device-baseline.py` sends that script to the one authorized ADB transport over standard input (`adb -t ID shell sh -s`); it does not push a file to the phone. It checks the ingres identity before and after collection, rejects transport/identity drift, caps output size, and writes the evidence JSON locally with an exclusive-create operation. It never writes tuning values or device files. The updated `tools/probe-rom.py` separately collects the identity/module inventory. Both collectors must still be run on the authorized physical ingres device before the KMI and thermal analysis can progress.

### Local Windows collection

From the repository root, with current Android platform-tools and Python available, connect and authorize only the Poco F4 GT, then run:

```powershell
python tools\probe-rom.py .\ingres-rom-local-r4.json
python tools\collect-device-baseline.py .\ingres-baseline-r4.json
```

The tools require exactly one online authorized ADB transport and pin every remote command to that transport. They create new local output files and refuse to overwrite existing files. The baseline script is sent over ADB standard input; it is not pushed onto the phone. Review the identity warning and generated evidence before sharing either JSON file. Do not flash or change tuning as part of this collection step.

## Scope and release status

- [x] Identify and document the system fingerprint/release inconsistency.
- [x] Add non-fatal system fingerprint consistency warnings to Re:Probe.
- [x] Expand module discovery to nested visible module directories.
- [x] Extend safe path validation, module ABI screening and mirror tests for nested paths.
- [ ] Run updated Re:Probe on the physical device and review the warning.
- [ ] Capture read-only CPUFreq, thermal, cooling, KGSL and battery observations.
- [ ] Hash and mirror actual vendor modules; compare module ABI/KMI against the exact candidate.
- [ ] Complete device-specific OPP, thermal trip and cooling-binding audit.

No kernel, voltage, GPU, thermal threshold, cooling state, boot image, partition, AVB policy or firmware was changed. No kernel build, device boot, KMI acceptance or release gate is claimed by this diagnostic work.

## Synthetic CI result

ReKernel source checks run 48665548151 completed successfully in both jobs:

- `source-check`: Python syntax, pinned upstream fetch, existing patch applicability, scheduler, WALT and GPU/Memlat checks.
- `budget-model`: all repository source/model tests, including 17 Re:Probe tests, 39 ROM module ABI audit tests, 10 local module mirror tests and the paired 5.10.269 comparator tests.

This verifies the synthetic and source-level paths only. It does not mean the updated probe was run against the physical phone, nor does it provide real module hashes, temperatures or KMI acceptance.


## Read-only baseline collector CI result

ReKernel source checks run 48666087449 completed successfully:

- `source-check`: success, including Python syntax, pinned source fetch, patch applicability, scheduler, WALT and GPU/Memlat checks.
- `budget-model`: success, including the seven new ADB baseline collector tests, `sh -n tools/device-baseline.sh`, Re:Probe, ROM module ABI audit and local mirror tests.

This is host-side synthetic validation. The physical-device collection remains pending; no actual CPU/GPU frequency, temperature, cooling-state or battery measurement has been obtained in this stage.
