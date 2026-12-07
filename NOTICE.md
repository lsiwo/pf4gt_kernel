# Third-party notices and provenance

All upstream authors retain their rights. This repository contains four patches with upstream kernel context, not complete external kernel, Android or Nova source trees.

## Distributed kernel patch context

All four patches are based on [Ingres-Centre/android_kernel_xiaomi_sm8450 @ db5ba085d8220a0f1c7d5d27b1bebe38574a55b8](https://github.com/Ingres-Centre/android_kernel_xiaomi_sm8450/tree/db5ba085d8220a0f1c7d5d27b1bebe38574a55b8). Exact source file headers inspected:

| Patch | Original file / SPDX | Copyright and attribution in source |
| --- | --- | --- |
| 0001 | [cpufreq_schedutil.c](https://github.com/Ingres-Centre/android_kernel_xiaomi_sm8450/blob/db5ba085d8220a0f1c7d5d27b1bebe38574a55b8/kernel/sched/cpufreq_schedutil.c) — GPL-2.0 (legacy identifier) | Copyright (C) 2016, Intel Corporation; Author: Rafael J. Wysocki |
| 0002 | [cpufreq_walt.c](https://github.com/Ingres-Centre/android_kernel_xiaomi_sm8450/blob/db5ba085d8220a0f1c7d5d27b1bebe38574a55b8/kernel/sched/walt/cpufreq_walt.c) — GPL-2.0-only | Copyright (C) 2016, Intel Corporation; Copyright (c) 2020-2021, The Linux Foundation. All rights reserved. |
| 0003 | [governor_msm_adreno_tz.c](https://github.com/Ingres-Centre/android_kernel_xiaomi_sm8450/blob/db5ba085d8220a0f1c7d5d27b1bebe38574a55b8/drivers/gpu/msm/governor_msm_adreno_tz.c) — GPL-2.0-only | Copyright (c) 2010-2021, The Linux Foundation. All rights reserved. Copyright (c) 2022-2024, Qualcomm Innovation Center, Inc. All rights reserved. |
| 0004 | [governor_memlat.c](https://github.com/Ingres-Centre/android_kernel_xiaomi_sm8450/blob/db5ba085d8220a0f1c7d5d27b1bebe38574a55b8/drivers/devfreq/governor_memlat.c) — GPL-2.0-only | Copyright (c) 2015-2021, The Linux Foundation. All rights reserved. |

[Original kernel COPYING](https://github.com/Ingres-Centre/android_kernel_xiaomi_sm8450/blob/db5ba085d8220a0f1c7d5d27b1bebe38574a55b8/COPYING) and [GPLv2](LICENSE). Original project patch additions are GPL-2.0-only. Retain all notices in full corresponding source; this is not a comprehensive upstream author list.

## Referenced external components (not vendored)

| Component | Observed license evidence | Distribution status |
| --- | --- | --- |
| Linux / ACK 6.12 | [Common COPYING](https://github.com/Ingres-lab/android_kernel_common/blob/fe0df6af9e8abef8bc5706f7dab808dbbe6fdda1/COPYING): GPLv2, syscall exception and per-file licenses | Audit complete tree, including inherited root code |
| Qualcomm BSP | [BSP COPYING](https://github.com/Ingres-lab/kernel_xiaomi_ingres-6.12/blob/b99d699a87601e0238128e3f8d405ecf86f41274/COPYING): GPLv2 and per-file licenses | External modules and DT need separate review |
| Kleaf | [LICENSE](https://github.com/Ingres-lab/android_build_kernel/blob/7cc82bb665d799bcb36a9a06aee8c169af98725d/LICENSE): Apache-2.0 | Build dependency |
| DTC/libfdt | [README.license](https://github.com/LineageOS/android_external_dtc/blob/c1197f56b8f468effbbf5e79feae353c4280e2ea/README.license): GPL and dual licensing for libfdt | Native CI dependency |
| SukiSU Nova | [Release LICENSE](https://github.com/SukiSU-Nova/SukiSU-Nova/blob/c60f21b9e00e35e898f8d21e0612465b76b9beec/LICENSE): GPLv3; [kernel/LICENSE](https://github.com/SukiSU-Nova/SukiSU-Nova/blob/c60f21b9e00e35e898f8d21e0612465b76b9beec/kernel/LICENSE): GPLv2 text | Research only; per-file review pending |
| Android/AOSP | [AOSP licensing](https://source.android.com/docs/setup/contribute/licenses): generally Apache-2.0, with other licenses | Future userspace |
| Xiaomi/Qualcomm vendor firmware and blobs | Separate owner-specific terms; no blanket redistribution permission established | Not approved for redistribution |
| Pahole / libbpf | [Pahole pinned source](https://github.com/acmel/dwarves/tree/1cb4202ed2cbd591734f6b7fb1d2b8aa8eb5a1c3), [embedded libbpf source](https://github.com/libbpf/libbpf/tree/09b9e83102eb8ab9e540d36b4559c55f3bcdb95d); retain their applicable file-level terms and notices | Host build dependency, not vendored or distributed |
| LLVM/Clang, Rust, GitHub Actions, host libraries/tools | Separate upstream licenses and notices | Build dependencies; full inventory pending |

Exact candidates and revisions: [sources/](sources/). Public source availability is not itself a license. Verify permission for each component before copying or distributing. Preserve required license and NOTICE files.

## Credits and names

Thanks to the Linux kernel community, AOSP, LineageOS, Intel, The Linux Foundation, Qualcomm Innovation Center, Sony Open Devices, Ingres-Centre, Ingres-lab, SukiSU/KernelSU contributors and other upstream maintainers. Android, Linux, Windows, POCO, Redmi, Xiaomi, Snapdragon, Qualcomm, Adreno, SukiSU and other names belong to their respective owners where protected. Use is descriptive. No endorsement, sponsorship or affiliation is claimed.

Re:OS, Re:Kernel and Re:SU are working names; trademark clearance has not been performed. No third-party logo or trademark license is asserted.

For corrections, open an issue identifying the affected paths and provenance or request a private contact channel for sensitive details. Do not attach confidential or proprietary files to public issues.
