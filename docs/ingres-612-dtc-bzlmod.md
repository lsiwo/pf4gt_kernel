# DTC Bzlmod adapter experiment (BUILD-01)

Pinned inputs: LineageOS/android_external_dtc c1197f56b8f468effbbf5e79feae353c4280e2ea; Ingres-lab/android_build_kernel 7cc82bb665d799bcb36a9a06aee8c169af98725d; Qualcomm BSP b99d699a87601e0238128e3f8d405ecf86f41274. Reviewed BUILD.bazel, BUILD.dtc, kleaf-scripts/msm_dtc.bzl, Kleaf MODULE and local_repository.bzl, DTC util.c and lexer includes. Qualcomm distribution references six binary labels, two library labels and three header labels under @dtc. The LineageOS candidate lacks dtc_gen and fdtoverlaymerge Bazel rules and exports; its util.c uses generated version_gen.h. Preserve real upstream generation of version, lexer and parser; do not fabricate version_non_gen.h. Use an isolated local repository with symlinked inputs to avoid overlaying the donor's existing BUILD.bazel. Narrow target visibility changes only in adapter, not global --check_visibility=false. The new dtc_gen archive is a candidate; actual configured dependencies and linking remain unverified.

After a complete, dedicated source workspace is synced:
    python3 tools/prepare-612-dtc.py stage /workspace
    python3 tools/prepare-612-dtc.py activate /workspace
    cd /workspace
    tools/bazel query '@dtc//:*'
    tools/bazel build @dtc//:dtc @dtc//:fdtoverlaymerge @dtc//:fdtoverlay @dtc//:fdtget @dtc//:dtc_gen
    # run existing overlay smoke test against the actual Bazel-built tools after locating outputs
    # restore original root MODULE link when finished:
    python3 /path/to/project/tools/prepare-612-dtc.py restore /workspace

Staging creates a separate directory and does not change original checkouts. Activate/restore atomically replace only the known root MODULE symlink, validate expected source identities and generated contents. Restore leaves staging files for review. Use trusted, exclusive workspaces only; not a sandbox against malicious sources. Absolute input symlinks are local and not a distributable artifact. Original upstream license notices remain in original files and generated module; adapter code GPL-2.0-only, review generated mixed-source build metadata before redistribution. No new donor source copies committed. CI tests the transformation on actual pinned source files and synthetic lifecycle, not actual Bazel compilation; full workspace still unresolved. Common kernel compile retry 47796384746 in progress and source checks 47796384778 passed at inspection. No device or bootloader changes.
