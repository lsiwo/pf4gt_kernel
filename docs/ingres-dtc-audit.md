# BASE-01 / BUILD-01: DTC dependency experiment

Candidate: LineageOS/android_external_dtc at c1197f56b8f468effbbf5e79feae353c4280e2ea (lineage-24.0). Exact revision and source verified via GitHub. Contains GPL-2.0-only fdtoverlaymerge.c, the corresponding fdt_overlay_merge() declaration in libfdt/libfdt.h, Makefile host target, standard DTC tools. This is a plausible Qualcomm-derived implementation, not a verified exact match to the original BSP version.

BSP bazel.WORKSPACE at b99d699a87601e0238128e3f8d405ecf86f41274 requests external/qcom-dtc and fdtoverlaymerge.c. AOSP external/dtc alone must not be substituted without checking semantics. Lock now includes the candidate as sixth project, local overlay generator includes it, preflight validates the pinned checkout and required source. Previous five-project overlay tests updated.

Independent native-host CI builds real binaries, creates a base with a labeled node, compiles two independent overlays, merges then applies them, compares properties against sequential application. Synthetic only, does not verify production DT semantics or Qualcomm Kleaf integration. Next verify actual ingres overlays, phandle and fixup handling, board IDs and compiled DTB/DTBO structure, negative cases and original tool comparison. The Qualcomm Bazel source list expects version_non_gen.h while candidate generates version_gen.h; resolve exact header/rule generation in the complete workspace, do not fabricate compatibility. Native Makefile success will not prove Bazel build.

Full AOSP/Qualcomm workspace lock, Rust and actual toolchain, root 40900, kernel compilation and hardware validation remain open. No new flashable output. Historical 5.10 jobs still running at start of this work; prior preparation CI succeeded.
