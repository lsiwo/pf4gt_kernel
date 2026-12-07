# Re:Kernel / first scheduler experiment

Source: Ingres-Centre/android_kernel_xiaomi_sm8450 at db5ba085d8220a0f1c7d5d27b1bebe38574a55b8. The patch is checked against the exact upstream file content before publication. It has not been compiled or run on hardware.

- Restore frequency-limit updates on the single-CPU schedutil path when the busy heuristic would otherwise retain an older frequency. Related upstream implementation: https://code.googlesource.com/linux/torvalds/linux/+/b8910630c967ffee582289451ddb5f9f19c26872/kernel/sched/cpufreq_schedutil.c
- Add `iowait_boost_cap` to schedutil tunables. Default 1024 preserves original boost behaviour; cap only the synthetic I/O boost, not CFS/RT/DL utilization, policy frequency limits or hardware thermal protections. Writes use READ_ONCE/WRITE_ONCE for the shared tunable.
- This is experimental and may reduce I/O performance at lower settings. Do not prescribe values until traces prove a benefit. The vendor WALT governor may not use this path; verify the active governor first.
- Candidate build is not a flashable release and does not yet include SukiSU 40900. A plain make GKI build is a compile smoke test, not the full Android KMI-enforced vendor build. No installer is generated.

## Build
```sh
python3 tools/fetch-source.py
python3 tools/build-candidate.py --clang-bin /path/to/clang-r416183b/bin --variant baseline --out out-baseline
python3 tools/build-candidate.py --clang-bin /path/to/clang-r416183b/bin --variant candidate --out out-candidate
```
The second command leaves the source patched; use a new clean checkout for another run. Android Clang and its host dependencies must be available. Compare ABI before considering device tests.
