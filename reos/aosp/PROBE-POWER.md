# Re:Probe power observation
From repository root, with one authorized ADB device and current platform-tools:
```
python reos/aosp/probe_power.py ingres-power-local.json --samples 30 --interval 2
```
Run on the currently working ROM during an ordinary workload. Collects CPU policy CPU membership, available/current/min/max frequencies (kHz), KGSL frequencies (Hz), raw gpubusy pair, raw thermal zone type and temperature values. No root, no sysfs writes, no automatic stress test. Missing nodes are explicit; no inference of unavailable readings. CPU/GPU availability compared to original vendor_boot DT evidence, not used as a voltage or frequency prescription. Thermal sensor units and meaning must be verified; raw values are not skin measurements. Sequential polling is not a synchronized frame/energy trace. Local report includes ROM fingerprint; review before sharing. Eight synthetic tests; CI pending. No new flashable output. Re:Assist thermal budget host job 147567268702 passed; native builds pending at inspection.
