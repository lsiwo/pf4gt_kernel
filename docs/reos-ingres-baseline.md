# Re:OS ingres baseline observation

Host-only ADB tool, no root, device writes, bootloader operations, installation or flash. Requires Python 3 and authorized ADB connection to a single POCO F4 GT. It checks product/vendor codename and ABI before probing. Run:
    python3 reos/probe_ingres.py ingres-baseline.json

Observes Android release/SDK, security patch, kernel release, SoC, platform, SELinux, verified boot state, online CPU list, total RAM, KGSL governor, accessible thermal zone labels, charging status, Binder and NTSync device node presence. Missing or inaccessible means unavailable/not observed, not unsupported. No serial, IMEI, account, installed application list or full logs requested. Review report before sharing. ADB permission and vendor sysfs visibility vary. No evidence of actual camera/graphics/AI support from device-node presence; no automatic change to capability registry. SHA256 binds observation content only, does not authenticate device or tester. Baseline describes currently running ROM, not Re:OS. Real functional testing and ROM-specific compatibility remain mandatory.

DTC update: run 47791492267 job 146534564213 completed native compilation; overlay test stopped at fdtoverlay with loader exit 127 (libfdt.so.1 missing). Workflow supplies the built library directory to the test process. No change to source or device security. Re-run required; not proof of actual ingres DT validity.
