# SM8450 performance-per-watt target

Mandatory: integrated SukiSU Ultra 4.2.0, driver version 40900, with matching manager. Reference Image embeds v4.1.0-930f61a6@ReSukiSU and CONFIG_KSU=y, not proof of 40900. The former upstream repository redirects to SukiSU-Nova; the old tag/release is unavailable. Integration is blocked until an authentic archived commit and its licensing/provenance are established. Do not patch version strings to imitate compatibility. Never use a floating setup script. Keep root authorization and manager signature checks enabled. KPM/SUSFS are separate compatibility work, not assumed necessary.

## Qualcomm feature matrix
- SM8450 CPU: WALT/EAS, schedutil and thermal pressure; evaluate scheduler and cpufreq vendor hooks, UCLAMP, OPP residency. Retain all thermal and firmware limits.
- Adreno 730: audit KGSL/devfreq, GMU power states, GPU busy time, interconnect bandwidth, memory coherency. Do not transplant newer GPU firmware or drivers without matching hardware and ABI.
- Platform power: validate CPU idle, Qualcomm LPM, RPMh, interconnect, LLCC and DDR votes; optimize redundant requests only after traces. TSENS/QTI thermal limits remain active.
- Elite Gaming / VRS Pro: supported platform features, but actual availability depends on graphics userspace and game integration. Kernel changes cannot guarantee application support.
- Qualcomm AI/DSP, camera ISP, modem, Wi-Fi and Quick Charge: preserve vendor firmware and HAL compatibility. Newer silicon-only features (e.g. hardware RT absent on Adreno 730) cannot be added as software kernel patches.
- Memory / storage: benchmark reclaim, PSI, zram, UFS and writeback under gaming and app-switching; avoid blindly switching governors, allocators or disabling reclaim.
- Upstream security/stability: backport only reviewed patches compatible with SM8450 vendor KMI. Preserve boot, modules and protection.

## Endurance acceptance
User target: three hours gaming, no more than 40 C measured outer surface, maximum sustainable FPS at matched visual settings. Surface temperature is a chosen interpretation, not a CPU junction target. Test at 22 +/- 2 C ambient, same game scene, resolution, quality, FPS limit, refresh rate, brightness, case and network; no charging or external cooling for primary test. Three repeats per candidate and baseline. Record the full run including peak, median FPS and p95/p99 frame times. Verify temperature with external calibrated instrument; internal skin sensor is only a proxy. Battery and die temperatures are separate metrics. Stop if device warnings, instability or excessive heating occur; do not override safety protections. Do not claim a target met unless hardware measurements confirm it. If target conflicts with FPS, report tradeoff and choose the best measured sustainable point.

Read-only logger:
```sh
python3 tools/endurance.py --list
python3 tools/endurance.py --skin-zone /sys/class/thermal/thermal_zoneN --output trial.csv
```
Replace N with the confirmed skin zone; verify units. Use adb over Wi-Fi if practical so USB charging does not bias the test. The script does not launch a game, tune hardware, measure FPS or validate ambient temperature. If no skin zone exists, use a calibrated external thermometer.
