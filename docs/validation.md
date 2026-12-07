# Baseline and acceptance

1. On the existing working ROM, record `adb shell sh /data/local/tmp/device-baseline.sh` after pushing the script with adb. Read-only; root is not required, but some nodes may be unavailable.
2. Keep the known-good boot image and recovery method locally, identify the active slot and confirm KMI/vendor modules. Do not publish device logs unreviewed.
3. Fetch candidate with `python3 tools/fetch-source.py`. Use the source's Android build environment and pinned Clang r416183b. First build unchanged baseline and compare KMI symbols and CRCs with the actual ROM, including all vendor modules. Config guard: `python3 tools/check-config.py out/.config`. A failure requires investigation, not overriding the check.
4. Do not treat config checks as proof of compatibility. Preserve vendor module load, DT/DTBO, boot image layout, root method, SELinux and thermal safety.
5. A/B test on the same ROM, ambient temperature, charging state, brightness, resolution, refresh rate and workload. Use at least three repeats of 30 minutes per build; cool device back to equivalent starting conditions. Collect CPU/GPU frequency residency, thermal zone trends, energy/frame, median FPS and p95/p99 frame times. Battery current alone is not precise energy metering.
6. Reject regression in device functionality, stability, thermal safety or sustained performance. Test calls, mobile data, Wi-Fi, Bluetooth, audio, cameras, gaming triggers, touch, charging, suspend/resume and reboot. Never flash both slots blindly.

No candidate is approved until the hardware and ABI checks pass.
