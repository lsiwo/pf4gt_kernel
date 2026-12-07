# BASE-01: concrete Linux 6.12 research stack
Date: 2026-12-07. Research candidate, not an approved production base.

Repository discovery found five public Ingres-lab neo-6.12 projects. Their exact branch heads were read individually and locked in sources/ingres-612.lock.json; this is not a coherent release manifest. Common Makefile confirms 6.12.81. Common build.config.constants declares android16-6.12, KMI generation 6, Clang r536225, Rust 1.82.0.p2; BSP declares the same Clang and Rust 1.81.0.u1. Resolve actual Kleaf toolchain rather than mixing Rust versions.

BSP BUILD.bazel calls define_waipio and loads Kleaf rules; soc_repo_path.bzl explicitly names vendor/xiaomi/sm8450-modules. build.config.msm.waipio specifies perf/consolidate, boot header v4, vendor_dlkm/system_dlkm, overlay and 4096 boot image page size. None prove a resolved build. DT repository includes ingres-sm8450-boot-overlay.dtso, ingres-sm8450-full-overlay.dtso, ingres-sm8450.dtsi, ingres-pinctrl.dtsi and ingres-wl2866d.dtsi. DT checkout placement in our lock is provisional; verify against actual Bazel labels.

External qcom/opensource directory includes graphics-kernel, display-drivers, camera-kernel, dsp-kernel, audio-kernel, video-driver, eva-kernel, wlan, bt-kernel, fingerprint, touch-drivers, data-kernel, dataipa, datarmnet, datarmnet-ext, mm-drivers, mmrm-driver, securemsm-kernel, spu-kernel, synx-kernel. Presence is source availability only, not hardware support or AI execution. Audit KGSL, firmware interfaces and accelerator userspace SDK separately.

Preliminary decision: make 6.12 the primary modern bring-up research track. Keep 6.6 as comparator and source of known hardware adaptation, 6.18 as future feasibility track, 5.10 as historical baseline. Before any release validate complete manifest, toolchain, module list and DT, security, ABI, SukiSU 40900, and physical device. No blanket port of old patches. No downloading or flashing from this change.

Run python3 tools/check-612-workspace.py /path/to/kleaf-workspace to verify source identities and selected layout markers; build_ready is always false until separate integration. Synthetic filesystem tests via python3 tools/test-612-workspace.py. Neither tool certifies build or licenses.
