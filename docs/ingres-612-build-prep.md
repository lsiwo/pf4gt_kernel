# Linux 6.12 build preparation (BASE-01 / BUILD-01)

Verified official AOSP manifest: https://android.googlesource.com/kernel/manifest/+/refs/heads/common-android16-6.12/default.xml
It has common and build/kernel projects and three Kleaf linkfiles. It also contains AOSP prebuilts, Rust, Clang, Bazel dependencies and external/dtc. Qualcomm BSP bazel.WORKSPACE explicitly references external/qcom-dtc, distinct from external/dtc: do not substitute blindly. Qualcomm msm_kernel_extensions.bzl verifies DT placement vendor/xiaomi/sm8450-devicetrees. waipio.bzl defines the platform and waipio_perf_abi; it also includes nosoftlockup in perf cmdline, which must be reviewed before release. No security/debug bypass flags added by our tools.

The new script creates a local manifest overlay with five exact source SHAs, retaining AOSP linkfiles. It is an experimental overlay, not a fully validated manifest. AOSP base branch is a discovery source, not a reproducible lock; identify a compatible pinned base and Qualcomm external repositories before full sync. The following is the intended process in a fresh dedicated Linux workspace after selecting that base; commands are not claimed executed:

1. repo init using compatible manifest (AOSP reference common-android16-6.12).
2. Generate local overlay with python3 tools/prepare-612-build.py overlay /workspace/.repo/local_manifests/rekernel-ingres.xml (create directory first). Review conflicts and Qualcomm dependencies before repo sync; never apply to a working ROM tree.
3. python3 tools/prepare-612-build.py check /workspace
4. python3 tools/prepare-612-build.py query /workspace --evidence-dir /new/query-evidence
5. python3 tools/prepare-612-build.py build /workspace --evidence-dir /new/build-evidence

Check validates selected files and clean locked checkouts, not all toolchain revisions. Query/build require a pinned snapshot from repo manifest -r and store it with logs. Query is a label/dependency discovery stage, not proof of configured graph completeness. Build executes Bazel build only; no dist run, artifact distribution, device writes, or flash. Successful build does not prove security, SukiSU version, ROM compatibility or performance.

Known blocker: precise compatible Qualcomm DTC revision and full workspace manifest still missing; actual command not started. Tests are synthetic overlay/filesystem checks. CI status of previous 6.12 workspace tests: success. Historical 5.10 baseline and candidate compile jobs reached compile step, no completion yet as of this audit.
