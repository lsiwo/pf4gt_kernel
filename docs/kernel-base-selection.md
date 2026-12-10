# BASE-01 — selection of a modern foundation
Date: 2026-12-07. Requirement revision 1.4 supersedes previous priority. R1 is current-ROM-compatible, no final production base selected.

## Verified source candidates
| Track | Repository and revision | Evidence | Role |
|---|---|---|---|
| 5.10.272 | Ingres-Centre/android_kernel_xiaomi_sm8450 @ db5ba085d8220a0f1c7d5d27b1bebe38574a55b8 | Existing pinned source and patch CI | Provisional same-series R1 candidate |
| 6.6.144 A | Ingres-lab/android_kernel_xiaomi_sm8450 @ bf2deaf45de549b6f4e954039d9ad9f0c4822da5 (lineage-24.0) | Makefile read at exact revision; repo last pushed Dec 5; Neo beta publicly reported | First modern port audit |
| 6.6.144 B | Ingres-Centre/android_kernel_xiaomi_sm8450-6.6 @ 947a907cfa702223016495aa562cbeab5caf9c10 (lineage-24.0-6.6) | Makefile read at exact revision; repo last pushed Nov 8; experimental ROM releases | Independent comparator (shared ancestry possible) |
| 6.12 | Android common android16-6.12 | Official ACK branch; no verified complete ingres port | Feasibility track |
| 6.18 | Android common android17-6.18; Linux stable LTS 6.18.67 on Dec 6 | Official ACK support to July 2030; no verified complete ingres port | Priority architectural feasibility track |
| 7.3.8 | Linux stable Dec 6 | Kernel.org; no verified complete ingres Android port | Upstream algorithms/security research |

Sources:
- https://github.com/Ingres-lab/ingres-docs
- https://github.com/Ingres-lab/releases/releases
- https://github.com/Ingres-Centre/LineageOS-6.6-Releases
- https://source.android.com/docs/core/architecture/kernel/android-common
- https://www.kernel.org/releases.html
- https://cdn.kernel.org/
- https://linux-msm.github.io/mainline-status/

## Selection procedure
1. Retrieve exact kernel, device/common tree, external modules and vendor manifest revisions from each ROM. Check licenses, upstream patch level, security history, configuration and reproducible build.
2. Compare 6.6 A/B source genealogy, SM8450 clock/interconnect/thermal/charging/display/touch/triggers/ISP/modem, KGSL and DRM paths, GKI ABI and firmware requirements. Public beta is not proof of full functionality or compatibility with current ROM.
3. Build unmodified modern device reference with its matching toolchain. Verify actual ROM boot, peripherals and recovery on device with user-controlled test procedure.
4. Evaluate migration to 6.12 and 6.18 from actual platform-specific deltas; enumerate driver APIs, DT bindings, KMI and module blockers. Check newest Qualcomm and mainline implementations, choose appropriate algorithms, not unsupported registers/firmware. Do not mix kernel branches or blindly apply existing 5.10 patches.
5. For each candidate evaluate mandatory R1 gates, maintenance lifetime, completeness, energy/latency under matched conditions. Prefer newest viable branch, with documented reasons for older choice. If 6.18 is not currently viable, continue the modern 6.6 port while retaining 6.18 migration track.
6. Re:SU on verified Nova base remains mandatory for R1; verify authentic source and compatibility separately.
7. Record decision and evidence in ADR, update build locks and revalidate each carried patch against selected source. Portable budget/calibration/thermal research survives independently.

Existing 5.10 workflow may finish as comparison only. No cancellation, branch deletion, force push or flash. No source migration, full build or device test is claimed in this decision.

## Update: 6.12 migration lead
A pinned Neo common device BoardConfig has a conditional 6.12 Kleaf path, separate module lists and platform target. Full manifest and boot evidence remain absent. See [modern ingres audit](modern-ingres-audit.md). Research track only; current Android 17 ROM compatibility has priority.

## R1 owner clarification
The supplied 5.10.256 archive is the functional reference; 5.10.272 is a provisional candidate, not identical corresponding source. Preserve existing Android 17 ROM. See [ROM compatibility contract](ingres-rom-compatibility.md). The modern port work continues independently and cannot substitute for the owner's first-release compatibility requirement.


## Cross-generation transfer findings

The pinned 6.6.144 A comparator has been inspected for schedutil, WALT, LMH, Adreno TZ, KGSL/DRM and memory paths. See [SM8450 cross-generation transfer audit](sm8450-cross-soc-transfer-audit.md). The 6.6 code corroborates the narrow schedutil correction and retains the WALT stale-request and LMH OPP-reference issues; its newer OPP-normalized, boost-aware thermal-pressure path is only a candidate pending the actual ingres DTB/DTBO and OPP table. Its ingres config leaves DRM_MSM disabled and expects external KGSL, so no graphics-driver swap is approved.
