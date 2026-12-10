# Historical technical index

Snapshot of the former README, preserved for technical links and historical context. The current README and specification govern; dates and statuses in this snapshot may be stale. Links below adjusted for this directory.

# Re:Kernel

*by lsiwo*

**Normative project specification:** [Генеральное ТЗ Re:Kernel v1.3](TECHNICAL_SPECIFICATION.md). Re:OS is the umbrella operating system; Re:Kernel and Re:SU are its foundational components. Kernel R1 first. All compatibility claims require per-feature evidence; research is not release readiness.

Target: POCO F4 GT / Redmi K50 Gaming (ingres), Qualcomm SM8450. Optimize sustained performance per watt, frame pacing and temperature while preserving hardware features, vendor ABI and safety mechanisms.

## Status
Source bring-up only. No kernel has been built or validated on hardware. Do not flash any development artifact.

Reference archive: Kernel_BEPADAAN_ReSukiSU_20260720_1348.zip
SHA256: 0141d6a13315db99068a3432fdb59c8e4221fd59cb77c5a9700220799f78209a
Embedded release: 5.10.256-gki-BEPADAAN-kingD2N, arm64, 4 KiB pages.
The ZIP contains a compiled Image and AnyKernel3 installer, not corresponding kernel sources. Installer device checking is disabled. Embedded config has MODVERSIONS, full Clang LTO, schedutil, thermal framework, WALT module and KernelSU enabled. Exact KMI and source revision remain unverified.

## Historical comparison source (5.10, not the mandated foundation)
https://github.com/Ingres-Centre/android_kernel_xiaomi_sm8450
Pinned commit db5ba085d8220a0f1c7d5d27b1bebe38574a55b8 (5.10.272, android12-5.10 KMI generation 9 per build.config.common). Check against actual ROM/vendor modules before adopting. No automatic migration: the new BASE-01 requirement prioritizes newer supported candidates after audit.

## Rules
- Preserve thermal trips, emergency shutdown, charging safety, stock voltage/OPP tables, SELinux, AVB and ABI. Never disable thermal protection for benchmarks.
- Preserve camera, modem, Wi-Fi, Bluetooth, audio, display, touch, gaming triggers, charging, suspend and root compatibility as applicable.
- Build unchanged baseline first; isolate each change, compare stock and candidate under matched conditions. No production release without rollback image, boot tests, module compatibility and sustained-load testing.
- Optimize schedutil/WALT and CPU idle, KGSL/devfreq, memory reclaim and I/O in separate reviewed changes. No blind frequency caps, forced boosts or unsupported undervolting.
- Prefer sustained FPS, p95/p99 frame times and energy/frame over peak benchmark scores.

Original kernel source must be obtained or independently establish a compatible source baseline; do not redistribute the reference binary without verifying corresponding source and licensing.

## Mandatory release targets
Integrated Re:SU (working name), based on a validated current SukiSU Nova revision, Qualcomm SM8450 feature audit and 180-minute sustained gaming target at <=40 C measured surface temperature under controlled conditions. See [engineering requirements](sm8450-target.md). These are acceptance targets, not measured results. Specification v1.3 retains the v1.2 decision that supersedes the obsolete 40900 requirement in older research notes.

## Modern foundation selection
[BASE-01: comparative source selection](kernel-base-selection.md). Linux 6.12 is the primary modern bring-up research track; 6.6 is a comparator; Android 17 / 6.18 is the architectural target for feasibility study. Existing 5.10 CI remains a comparison experiment, not a release commitment.

[SM8450 cross-generation transfer audit](sm8450-cross-soc-transfer-audit.md): read-only 5.10.269 versus 6.6.144 CPU/GPU comparison; newer LMH thermal-pressure logic remains blocked on exact DTB/DTBO and OPP evidence.
[Legacy LMH thermal-pressure adapter](lmh-thermal-pressure-portability.md): 5.10 API adaptation design, OPP/boost handling and host-only boundary model; C patch blocked on active ingres DTB/DTBO and runtime evidence.

## Development
First scheduler patch: [experiment details](scheduler-experiment.md). Non-flashable build entry point: `tools/build-candidate.py`.

## Reengineering research
[2026 technology transfer and selection protocol](reengineering-2026.md). WALT policy-limit experiment: `patches/0002-walt-policy-limits.patch`.

GPU and memory audit: [experiments 0003–0004](gpu-memory-audit.md).

## Adaptive budget architecture
[Independent five-domain shadow selector](budget-architecture.md) in `research/budget/`. Not integrated into the kernel; synthetic tests only.

[Measurement calibration and C shadow replay](calibration-replay.md): provisional observed bounds, holdout checks and context matching; no hardware control.

[Thermal prediction research](thermal-prediction.md): offline fitted thermal response and independent holdout checks; no device control.

[R1 ingres compile bring-up](ingres-bringup.md): device-specific fragments and baseline/candidate experimental CI compilation, no flashable artifact.

[Modern ingres source audit](modern-ingres-audit.md) and partial source lock: discovered 6.12 Kleaf migration path; no verified 6.12 boot or complete manifest.

[Linux 6.12 research stack](ingres-612-bringup.md): five pinned repositories and workspace preflight; primary modern bring-up investigation, not a release base.

[6.12 build preparation](ingres-612-build-prep.md): pinned local overlay, preflight and explicit query/build commands; Qualcomm dependency resolution pending.

[DTC candidate audit](ingres-dtc-audit.md): sixth pinned source and native overlay smoke-test CI; Kleaf compatibility unresolved.

[Re:SU architecture and source candidates](resu-architecture.md): owner-authorized root subsystem; no implementation or integration claimed yet.

[Re:SU Kconfig audit](resu-source-audit.md) and [DTC diagnostic build correction](ingres-dtc-ci-failure.md).

[Re:OS architecture](reos-architecture.md) and [initial ingres capability registry](../reos/platforms/ingres.json): host-only research foundation, not a bootable ROM.

[Re:OS read-only ingres baseline probe](reos-ingres-baseline.md): host ADB inventory, no automatic capability certification.

[6.12 common kernel diagnostic compile](common-612-compile.md): pinned Clang/Rust, inherited root disabled in diagnostic config, no flashable output; DTC synthetic test passed.

[Ingres 6.12 module packaging audit](ingres-612-module-audit.md): offline checks of staged modules and early dependencies; synthetic tests only.
