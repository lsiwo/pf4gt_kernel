# Re:Probe — read-only physical layout screen

Run only on the owner's authorized device, with Android booted normally and recent platform-tools. From repository root:

    python3 reos/aosp/probe_layout.py ingres-layout-local.json

One authorized ADB transport required. The collector reads fixed Android properties and Linux sysfs partition sizes (512-byte sectors). It does not read raw partitions, use root, reboot, change slots, format, flash, write device files, or change protection settings. No serial retained. The report stays local; review firmware fingerprints before sharing. USB debugging must already be authorized by the owner. Missing access remains unobserved, never assumed compatible. Compare boot/dtbo/recovery/vendor_boot A/B and super against pinned donor declarations. Duplicate block identifiers, missing observations, and size differences block further qualification. No size reference for vbmeta; only observation. Actual logical partition metadata, AVB signing trust, rollback index, vendor provenance, KMI, DT and physical tests remain unverified even if all sizes match. Never use this report as permission to flash. Eight synthetic tests; CI pending. No new ROM or boot image.
