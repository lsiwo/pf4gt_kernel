# Adreno and memory bandwidth audit

Pinned source: Ingres-Centre/android_kernel_xiaomi_sm8450@db5ba085d8220a0f1c7d5d27b1bebe38574a55b8. Read governor_msm_adreno_tz.c, kgsl_pwrscale.c, governor_memlat.c and governor_memlat.h.

## Observations
- Adreno TZ governor accumulates GPU busy time and, if its vendor burst flag permits and busy time exceeds 50,000 microseconds, requests power level zero (highest performance). Normal decisions use qcom_scm_dcvs_update variants. The device QoS path enforces existing limits; do not rewrite opaque firmware.
- The 50 ms number is accumulated busy time, not necessarily a continuous wall-clock interval. Actual device governor, firmware mode and use of burst are unverified.
- memlat combines instructions/access ratio, stall percentage and writeback percentage with a CPU-to-device vote table. Counters are unsigned long but original ratio is unsigned int before division. On ARM64 narrowing can misclassify unusually large counter samples.
- KGSL already feeds GPU and bus status. Preserve firmware calls, power levels, thermal caps, interconnect topology and DT bindings.

## Experimental patches
0003: optional privileged module parameter burst_max_steps. Default zero exactly retains the vendor burst path. Positive values request at most that many upward power-level steps, preserving the normal SCM path and existing QoS. The parameter is global to this governor, not per-GPU; actual module parameter visibility depends on the build. Do not prescribe a tuned value yet. A limited burst can reduce rapid power excursions but can also harm frame deadlines or extend work, increasing total energy.
0004: divide full-width counters then saturate to UINT_MAX, preserving trace argument width and normal samples. This is robustness, not a measured performance gain. Does not change thresholds or votes for samples within original range.

## Evaluation
Use tools/device-gpu-inventory.sh read-only to discover governors, available trace events and parameter paths; actual trace capture requires appropriate privileges and separately controlled test runs. Compare vendor burst, opt-in step limits and vendor disable-burst behavior only if supported. Measure p95/p99 frame times, sustained FPS, GPU frequency residence, transition count, memory stalls and energy/frame. Require unchanged vendor QoS and thermal constraints. Keep baseline if no measured improvement. No experimental image approved for flashing.
