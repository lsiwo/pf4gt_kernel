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
