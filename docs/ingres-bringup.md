# R1 ingres bring-up: first real device-specific compile attempt

BUILD-01 / ABI-01 / STAB-01 / ROOT-01. Pinned upstream includes:
- arch/arm64/configs/vendor/waipio_GKI.config (Qualcomm platform, KGSL/WALT, RPMh, TSENS, LLCC, memlat)
- arch/arm64/configs/vendor/xiaomi_GKI.config (Xiaomi device family, touchscreen, thermal interface)
- arch/arm64/configs/vendor/ingres_GKI.config (gaming keys, LEDs, BQ fuel gauge, M81 charger, multi-charge thermal support, disables Cape/Diwali architecture flags).

Selected provisional sequence: gki_defconfig -> waipio -> xiaomi -> ingres -> olddefconfig. Verify against actual ROM BoardConfig and its device tree/external modules before release. check-ingres-config.py audits selected expected symbols after dependency resolution; never override a failed check blindly. Baseline/candidate built separately with same settings and original toolchain revision r416183b, per upstream build.config.common. AOSP source: https://android.googlesource.com/platform/prebuilts/clang/host/linux-x86/+/3f17560d9bd078537f29294c2bcf80b591821a09/clang-r416183b/

This is a non-hermetic compile smoke test, not the full Android KMI-enforced build. CI retains logs/config/symbols and image SHA only; no flashable artifact or automatic installer. Actual compile success, vendor modules, external trees, firmware, boot image packing and SukiSU 40900 remain separate gates. Host package versions and runtime dependencies not yet locked. Investigate logs before changing toolchain. Candidate includes experimental patches with original defaults where applicable.

Alternative source track: Ingres-lab has a reported Linux 6.6 port for ingres (https://github.com/Ingres-lab/ingres-docs). Evaluate in parallel as a research candidate only; it uses different ROM/vendor integration and is not a drop-in replacement for the existing 5.10 boot image. Do not migrate without matched hardware/ABI/feature validation.
