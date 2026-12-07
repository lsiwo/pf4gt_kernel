# Re:SU — owner-controlled privilege architecture
Status: design, working name; not integrated. Specification 1.2 supersedes 40900 in older notes, which are historical records, not current requirements.

SukiSU Ultra announced rebranding to SukiSU Nova on November 15, 2026. Latest published release observed Dec 7: v3.0.0 (c60f21b9e00e35e898f8d21e0612465b76b9beec); main 1439545f12bffe0263690ba862139b70ee5f20cf; builtin and builtin-new snapshots in sources/resu.lock.json. Latest stable release is not necessarily the best integration branch. Select only after review, reproducible build and compatibility tests against selected ingres ACK/BSP. No remote setup.sh execution or unreviewed privilege patches.

## Architecture
- Kernel privilege enforcement: narrow interface, explicit per-application policy, deny by default, verified manager identity, revocation and cleanup.
- User-space service: versioned UAPI, authenticated request lifecycle, root grant audit, fail closed on missing/corrupt policies. No automatic universal root. Avoid expanding kernel trusted code.
- Re:SU Manager: own UI and identity, per-app explicit owner approval, grant scope/duration, revoke, audit visibility, module management, recovery mode. No inherited manager signing keys; establish own signing and release process. Optional compatibility adapters only after ABI and authentication review.
- Modules: signed/provenance-checked packages, explicit approval, rollback and safe mode; no arbitrary kernel patch modules enabled by default. KPM is a separate high-risk capability; no root-hiding, integrity/DRM bypass or unauthorized access objectives.
- OS evolution: abstract privilege API from Android backend; later Linux/other platform backends use native OS authorization, not Android kernel hooks transplanted across systems.

## Source findings
At main and release kernel/Kconfig: KSU depends on KPROBES and EXT4_FS, KPM default n, policy and manager disabling options default n. Keep policy and manager enforcement; review hooks, authorization, manager identity, supercall interface, SELinux integration, preinit, userspace and module lifecycle. Audit built-in branches individually before choosing. Main tree kernel/LICENSE contains GPL v2 text while repository metadata reports GPL-3.0. Verify per-file SPDX, dependencies, corresponding source and redistribution obligations separately for kernel, manager and userspace. Preserve upstream attribution; no claim of original authorship for inherited code.

## Acceptance
ROOT-01: actual integrated driver and matching signed manager, authentic version and API identity, deny unauthorized requests, owner-confirmed grants, scope enforcement, revocation, restart, corrupted-policy recovery, module safe mode, no unauthorized privilege escalation or weakened SELinux/AVB; test alongside kernel boot/ABI/stability. No release without successful physical-device validation. Root feature availability does not imply access granted. 6.12 remains primary research track, 6.18 future feasibility. No code integration or build in this commit.

References:
https://github.com/SukiSU-Nova/SukiSU-Nova/releases/tag/v3.0.0
https://github.com/SukiSU-Nova/SukiSU-Nova/tree/1439545f12bffe0263690ba862139b70ee5f20cf
https://sukisu.org/guide/how-to-integrate

[Initial source selection audit](resu-source-audit.md): prefer release/main for comparative review; do not inherit unmodified built-in profiles.

[Executable host-only authorization policy model](resu-policy-model.md): first unprivileged prototype; ROOT-01 remains blocked.
