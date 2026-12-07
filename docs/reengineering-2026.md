# Re:Kernel research and selection protocol (2026-12-07)

## Method
Do not merge tuning dumps or whole foreign kernels. Establish source/license provenance, pinned revision and exact hardware/firmware requirements. Compare implementations by tracing call paths and measuring CPU cycles, transition counts, latency, energy/frame and thermal response at matched game settings. Select by reproducible measurements, not recency or advertised benchmark gains. Independently reimplement documented or observed behavior when appropriate; preserve GPL notices, avoid copying proprietary firmware or bypassing signature checks. Analyze reference Image config, symbols where available, disassembly and on-device traces; not equivalent to obtaining original source.

## Observed in the pinned candidate
Inspected directory listings and WALT/parts of KGSL/memlat source at Ingres-Centre/android_kernel_xiaomi_sm8450@db5ba085d8220a0f1c7d5d27b1bebe38574a55b8.
- WALT: kernel/sched/walt/{cpufreq_walt.c,walt.c,boost.c,input-boost.c,core_ctl.c,walt_lb.c,walt_pause.c}; actual governor choice remains unknown.
- KGSL: drivers/gpu/msm/{adreno_a6xx_gmu.c,adreno_a6xx_hwsched.c,adreno_gen7_gmu.c,adreno_gen7_hwsched.c,kgsl_pwrctrl.c,kgsl_pwrscale.c,kgsl_bus.c}. Presence of Gen7 source does not prove Gen7 features work on A730.
- Power/DDR: drivers/interconnect/qcom/waipio.c, drivers/soc/qcom/{rpmh.c,rpmh-rsc.c,llcc-qcom.c}, drivers/devfreq/{governor_memlat.c,governor_bw_hwmon.c,governor_cache_hwmon.c}; inspect DT match tables and ROM modules before modifying.
- Thermal: drivers/thermal/qcom/{tsens.c,tsens-v2.c,qti_devfreq_cdev.c,thermal_pause.c}; safety and sensor calibration immutable absent verified fixes.
- Memory/storage: mm/vmscan.c, mm/zswap.c, block/blk-mq.c. Alternatives require memory pressure and storage traces.

## Technology transfer matrix
Official sources:
- https://www.qualcomm.com/news/releases/2021/11/qualcomm-announces-worlds-most-advanced-mobile-platform-snapdragon-8-gen-1
- https://www.qualcomm.com/smartphones/products/8-series/snapdragon-8s-gen-4-mobile-platform
- https://www.qualcomm.com/news/releases/2026/05/qualcomm-unveils-two-new-snapdragon-mobile-platforms--delivering
- https://www.qualcomm.com/smartphones/products/8-series/snapdragon-8-elite-gen-6-mobile-platform
- https://www.qualcomm.com/developer/blog/2026/09/introducing-adreno-neural-fusion-sdk-for-snapdragon-mobile-platforms
- https://www.qualcomm.com/news/onq/2026/08/oryon-cpu-5ghz-flexcache

| Technology | Re:Kernel research decision |
| --- | --- |
| Adaptive Performance Engine 4.0 | Study publicly described sustained gaming goal. Develop independent cooperative CPU/GPU/DDR control using measured frame demand and temperature; require ROM HAL integration for frame signals. Vendor implementation unknown. |
| Game Quick Touch 3.0 | Measure input IRQ to userspace and frame presentation, reduce avoidable scheduling delay; display/touch firmware limits remain. |
| Frame Motion Engine 1/2 | Gen1 advertised AFME. Audit userspace support; independent Vulkan/app layer prototype only, not a kernel-only feature. |
| VRS Pro | Gen1 feature; game/driver support needed, no forced global change. |
| Adreno Neural Fusion | Gen6 SDK supports Gen6 and later, requires GPU matrix cores/HPM. No native backport. Research independent compute-based alternatives in userspace only. |
| Sliced Adreno, HPM, tile memory, Oryon Flex Cache | Physical architecture cannot be transferred. Investigate existing A730 cache/bandwidth policy, without inventing registers. |
| X105 RF, next-gen Hexagon, ISP, Wi-Fi | Preserve existing HAL/firmware; no replacement with incompatible blobs. |

## First WALT experiment
0002 changes one decision in waltgov_update_next_freq: directional delay does not retain a previous nonzero request outside policy min/max. Normal in-range transitions and first request keep original hysteresis. Existing cpufreq core resolution and limits are unchanged. This is a source-derived hypothesis, not proof of a thermal bug in the user's ROM. Same-frequency early return and vendor fast/slow paths remain unchanged; test actual driver behavior before merge into a flashable build.

## Gates
1. Exact source patch application and static model checks.
2. Baseline/candidate compilation with appropriate Clang and Android KMI verification, root 40900 provenance.
3. Device traces: Perfetto sched/frequency/idle, KGSL and available WALT/DDR events, thermal surface measurements. Trace event names must be detected on device.
4. Controlled 180-minute gaming, target <=40 C outer surface at 22 +/-2 C ambient, matched quality/FPS and no external cooling; no promise of target attainment. Reject unsafe or unstable changes.

Current status: research matrix is initial, not exhaustive; no full reverse engineering of proprietary implementations, no hardware test and no flashable binary.
