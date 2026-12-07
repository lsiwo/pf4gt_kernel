# Qualcomm workspace layout audit

2026-12-07: AOSP manifest discovery CI 47795521125 succeeded. Local registry and listed Kleaf dependencies are declared, NDK r26 declared, GBL potentially from parent checkout. This proves declaration, not installed or compatible contents. Original report marked build/qcom_build_extensions absent as a project. Exact BSP b99d699a87601e0238128e3f8d405ecf86f41274 actually contains qcom_build_extensions/BUILD.bazel (qtisocrepo string flag and config settings), so it is a candidate workspace alias, not necessarily a missing separate repository. The BSP wrapper build_with_bazel.py expects a top-level soc-repo and build/msm_kernel_extensions.bzl linking to its kleaf-scripts file. Its workspace detection assumes a top-level checkout; running it directly from vendor/xiaomi/sm8450 would select the wrong parent. New explicit layout tool uses the already pinned nested BSP and validates exact clean revision before any link is created.

Usage after syncing the partial overlay:
    python3 tools/prepare-612-layout.py /workspace
    python3 tools/prepare-612-layout.py /workspace --apply

Plan only by default; apply refuses conflicts and missing sources, creates relative aliases, leaves existing correct links alone. No edits to checkout files, no root privileges, no build or flash. Preflight checks alias files; full Bazel query remains required. The alias design is inferred from exact upstream labels and has not been exercised against a real synced workspace. No automatic application of donor device.bazelrc, visibility overrides, or unsafe headers.

ABL: BSP kleaf-scripts/android_build.bzl defines separate ABL and DTC distribution rules; ordinary waipio_perf_dist has its own dist_data. bootable/bootloader/edk2 is not declared in the AOSP base; do not assume it is needed for the kernel target until query proves a dependency. Do not compile, replace or flash the existing device bootloader. If Bazel package analysis requires ABL extension, resolve upstream source and licensing separately.

DTC: actual LineageOS candidate BUILD.bazel generates version_gen.h using its METADATA, hermetic tools and version_gen.h.in. Qualcomm BUILD.dtc and bazel.WORKSPACE expect version_non_gen.h, and donor wrapper uses --noenable_workspace. Need a Bzlmod adapter using the existing candidate generation rules plus real Qualcomm merge targets; do not fabricate version headers. Native smoke test passed but Bazel compatibility remains open.

Common compilation retry 47794743156 was in progress at inspection. All hardware and release gates remain blocked.
