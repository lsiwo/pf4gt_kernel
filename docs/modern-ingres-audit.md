# BASE-01 / modern ingres audit, 2026-12-07

## 6.6 reference: real source findings
Pinned kernel bf2deaf45de549b6f4e954039d9ad9f0c4822da5: 6.6.144, Android15-6.6 KMI generation 8, build.config.constants r510928 (not proof of actual ROM compiler; ROM release reports Clang 22). WALT present. KGSL is not in drivers/gpu/msm in the core tree; device fragment explicitly says GPU and vendor display use external modules. Do not copy 5.10 KGSL patch paths. Boot header v4 and 4096-byte boot image pagesize in common BoardConfig. Boot page size is not proof of kernel MM page size.

Neo documentation reports 120 Hz, touch, Wi-Fi, LTE, GPS, fingerprint and USB operation, but camera/video/call tests incomplete, GPU AHB errors and panel ESD recovery disabled. Release notes also report a trusted maintainer ADB key; do not inherit it. Perf profile reportedly disables CFI, SCS and other hardening; audit actual resolved configuration and preserve protections rather than importing perf/debug wholesale. KernelSU-Next 33355 reported, not required SukiSU 40900. These are upstream reports, not our hardware tests.
NTSync, NTFS3, CIFS, BBR, namespaces, checkpoint/restore, AutoFDO and ThinLTO are concrete research leads; validate semantics, security, compiler compatibility and measured gains. Do not assume Wine microbenchmarks represent gaming performance. Keep device tree and module dependencies together.

## Newly found 6.12 path
Exact common device source: https://github.com/Ingres-lab/android_device_xiaomi_sm8450-common/blob/8a38c57a1bf3589ed08aec65c9ee112ea3ade007/BoardConfigCommon.mk
Conditional NEO_KERNEL_612=true selects TARGET_KERNEL_VERSION=6.12, TARGET_KERNEL_SOURCE=vendor/xiaomi/sm8450, TARGET_KERNEL_PLATFORM_TARGET=waipio_perf, TARGET_KERNEL_UNSAFE_DDK_HEADERS=true. Comments reference kernel/platform/kernel-6.12, Kleaf target //vendor/xiaomi/sm8450:waipio_perf_dist and mapped module lists. This is stronger evidence of active migration than a generic upstream branch; not evidence of boot or complete source availability. Unsafe DDK headers flag needs review, not automatic inheritance. Device-specific BoardConfig may override common variables: inspect full build evaluation, do not claim switch alone builds 6.12. The pinned local manifest only defines the 6.6 stack and lacks 6.12 platform projects.

## 6.18 architecture target
Official ACK android17-6.18 and release builds exist: https://source.android.com/docs/core/architecture/kernel/gki-android17-6_18-release-builds . No complete ingres 6.18 BSP verified. Need full platform sources, external techpacks, DT and vendor ABI before adoption. Keep 6.12 as higher-priority feasibility investigation than direct 6.6 -> 6.18 driver transplant.

## Reproducible research snapshot
sources/ingres-modern.lock.json records eight separately fetched branch HEADs and exact local manifest source. This is not a full pinned AOSP manifest and branch HEADs are not proven a coherent released build. Vendor repos only referenced, not copied. Use tools/audit-modern-source.py /path/to/rom-workspace to verify exact clean local checkout identities. It does not fetch, build, alter, flash, or certify licenses. Only after resolving missing platform manifest/toolchain and reviewing device-specific issues may an unmodified baseline be built. No automatic 5.10 patch migration. No production base selection or hardware test yet.
