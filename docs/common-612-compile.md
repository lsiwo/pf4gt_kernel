# First Linux 6.12 common kernel diagnostic compile

On 2026-12-07, DTC candidate run 47792125381 completed successfully (native compiler and synthetic overlay application). Previous Re:OS capability CI run 47791827305 passed. New ADB baseline tests were still in progress at inspection. This does not certify real ingres overlays.

The pinned common source fe0df6af9e8abef8bc5706f7dab808dbbe6fdda1 contains drivers/kernelsu and Kconfig/Makefile integration; KSU defaults y when dependencies hold. The original gki_defconfig also requests Rust, CFI, SCS, MODVERSIONS, SELinux and thermal protection. Do not mistake this donor root for Re:SU. New diagnostic Kbuild workflow disables only inherited KSU in the generated config and verifies the listed protective and Rust settings remain enabled. This is not a verified root-free source tree (other donor patches may remain); a full source/privilege audit remains necessary.

Pinned Clang r536225 from AOSP commit 5273fdf6dd3b2590f3e63cf2c5061ae8594ee4aa and Rust 1.82.0.p2 from AOSP commit 5c78b1e636b2bf68d46a6980437590fddca64147; exact source and paths verified in public source listing, not executed before this CI. Android common uses p2 compiler to address unwind table defect; do not silently substitute older BSP Rust. Host bindgen and pahole are diagnostic dependencies; actual versions logged, not hermetic. Full Kleaf integration remains unresolved. Do not change settings to silence missing dependencies.

New workflow builds common Image and modules if configuration/tool checks pass; archives logs, config, symbols and Image hash only, never a flashable artifact. Not Qualcomm BSP, not Device Tree, not external techpacks, not ABI/boot validation, not Re:SU. Workflow is an actual compile attempt rather than a source-only check. Success will isolate common core from vendor integration; failure will identify concrete dependency or compile blockers.

Sources:
- https://android.googlesource.com/kernel/manifest/+/1e6983be370c1baf010f37ca80f93abb419ebc39/default.xml
- https://android.googlesource.com/platform/prebuilts/clang/host/linux-x86/+/5273fdf6dd3b2590f3e63cf2c5061ae8594ee4aa/
- https://android.googlesource.com/platform/prebuilts/rust/+/5c78b1e636b2bf68d46a6980437590fddca64147
- https://android.googlesource.com/kernel/common/+/462d48e979df3e9060afff2590f07fe919b399ce

## First real compile result and correction (2026-12-07)

[Run 47792644446](https://github.com/lsiwo/pf4gt_kernel/actions/runs/47792644446), job 146538461409: exact common, Clang and Rust checkouts completed. Clang 19.0.1 (r536225), Android rustc 1.82.0-dev build 15545352, bindgen 0.66.1, pahole 1.25 were observed in the actual CI log. The script passed rustavailable, gki_defconfig, olddefconfig and its required configuration guards, then reached kernel build preparation. The first fatal diagnostic was scripts/gendwarfksyms/gendwarfksyms.h:6:10: 'dwarf.h' file not found. The exact upstream scripts/gendwarfksyms/Makefile links -ldw -lelf -lz. This is a missing host development dependency, not an observed ARM64 source failure.

Correction: install libdw-dev and zlib1g-dev alongside libelf-dev; compile/link/run a small host probe with the pinned Clang and the required headers/libraries before attempting kernel build. Keep MODVERSIONS, Rust and security configuration unchanged. Save resolved .config as kernel.config in diagnostics because upload-artifact excludes hidden files by default. The original failed artifact contained only log/status. No Image or module build completion claimed. The correction needs a new CI run; full Kleaf and device build remain blocked.

## Second compile result (2026-12-07)

[Run 47794743156](https://github.com/lsiwo/pf4gt_kernel/actions/runs/47794743156), job 146545568175: host DWARF/ELF/zlib probe passed, build reached Rust binding generation. Both rust/uapi/uapi_generated.rs and rust/bindings/bindings_generated.rs failed with panic in distro bindgen 0.66.1, codegen/mod.rs:717:71, FromBytesWithNulError { kind: InteriorNul(6) }, exit 101. The run produced no completed Image. This is a bindgen failure; exact underlying interaction with libclang remains unproven.

Correction: request bin/bindgen from the already pinned Android Rust 1.82.0.p2 checkout and libclang from pinned Clang r536225, fail explicitly if absent, log bindgen SHA256 and version, reject 0.66.0/0.66.1, and isolate real Kbuild prepare plus nonempty generated binding checks before Image/modules. The bindgen binary's expected path is not yet verified (direct public listing unavailable); CI must verify it, and if absent use the exact manifest toolchain source rather than guess or silently fall back. Remove distro bindgen/libclang packages from this diagnostic workflow. No modification of Rust or protective configuration to avoid the failure. Host DWARF fix confirmed. Full Kleaf build, DTC Bzlmod adapter, Qualcomm modules and physical validation remain outstanding.

## Third compile result and corrected Bindgen source

Run 47796384746 job 146551068061 failed early with Missing pinned Android bindgen: rust-612-src/linux-x86/1.82.0.p2/bin/bindgen. The earlier expected path was incorrect. The pinned Kleaf BUILD.bazel explicitly aliases //prebuilts/clang-tools:bindgen. AOSP historical Kleaf kernel_env.bzl refers to //prebuilts/clang-tools:linux-x86/bin/bindgen. Separate Android 16 release candidate a458ad6d605a441cb65afb123df014696d5c17d4 (2025-03-14) now pinned in the Kbuild toolchain lock. Public source root and commit verified; binary listing at this exact revision not accessible via web, so actual presence, version, linkage and compatibility must be confirmed by CI. No fallback to distro bindgen. No change to Rust or security settings. The independently running real Kleaf DTC query uses its previously committed Clang/Rust pins and records all other resolved refs; this Kbuild candidate does not retroactively change that experiment.

References: https://github.com/Ingres-lab/android_build_kernel/blob/7cc82bb665d799bcb36a9a06aee8c169af98725d/BUILD.bazel ; https://android.googlesource.com/platform/prebuilts/clang-tools/+/a458ad6d605a441cb65afb123df014696d5c17d4 ; https://android.googlesource.com/kernel/build/+/refs/heads/main-kernel-build-2024/kleaf/impl/kernel_env.bzl
