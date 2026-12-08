# Re:OS — staged in-place migration (ingres)

Owner requirement, 2026-12-08: transition from the existing ROM to Re:OS without an intentional data wipe; distribute separately built components when necessary. This extends the prior R1 kernel-only scope as a subsequent migration track, not a declaration that the ROM is ready.

## Available component
GitHub Actions run 47924290482: baseline, candidate and paired jobs all completed successfully. Unexpired artifacts at observation:
- ingres-269-recovery-baseline, 16111340479, 22368809 bytes
- ingres-269-recovery-candidate, 16109749878, 22366090 bytes
- ingres-269-paired-report, 16108089792, 1782 bytes

This is build and paired-check evidence only; inspect the actual report locally. Neither raw Image is a boot image. Original dirty changes, actual installed vendor KMI, external AVB and physical boot remain unverified. Do not retry rejected 5.10.272. No release gate closes solely from this run.

## Staging contract
1. Exact installed source identity: Android and vendor fingerprints, running kernel release, partition and slot layout, current boot and other relevant images from the authorized owner's trusted backups, update mechanism, encryption and signing compatibility. Use existing read-only probe and local module mirror; keep proprietary bytes and private identifiers local.
2. Kernel: verify same-run provenance and digests, original boot structure and actual ROM module ABI. Prepare device-specific image preserving required ramdisk and boot metadata only after review. Do not modify verified boot policy to pass a check.
3. System: produce matching target-files from authorized ROM sources with compatible framework, VINTF/HAL, SELinux, signing and data migration; keep working vendor/firmware unless a compatible change is independently demonstrated. Never reconstruct missing proprietary partitions from guesses.
4. Add optional Re:Adapt/Re:AI/Re:SU components only with their compatibility and rollback evidence. Existing thermal and charging protection must remain independent.
5. Produce one installer appropriate to the observed partition/update layout and trusted signing path. For incremental OTA, bind exact source and target builds. A data-preserving update is conditional on signing, encryption, framework and rollback compatibility. Refuse mismatches rather than formatting userdata or disabling security.
6. Verify full package and backups before hardware testing. Preserve a documented recovery route for the actual layout; do not assume A/B or a safe inactive slot. Slot rollback alone cannot reverse data schema changes. Release only after functional and recovery evidence and the applicable release gates.

Component archives are build inputs, not separately flashable ZIPs. If a single transport file is split, concatenate only the exact ordered chunks of that file, verify each chunk and the complete SHA-256 against a trusted manifest; never concatenate distinct partition images or independent ZIPs. Sign the final installer through the verified authorized signing path.

No completed ROM, production OTA, boot-tested candidate or guaranteed data-preserving upgrade is established by this document.

## Re:Boot local preparation for 5.10.269

Download and extract the baseline and candidate ZIPs from run 47924290482 into separate directories containing their SHA256SUMS and Image files. Obtain the exact original boot.img from the owner backup. From a current checkout of this repository, with Python 3.11+ and recent adb available in PATH, connect one authorized ingres device with USB debugging enabled. On Windows:

```powershell
py -3 tools/preflight-269-update.py --baseline baseline --candidate candidate --boot boot.img --work reboot-local
```

The work directory must be new. The tool rejects mismatched reference boot bytes, independently rechecks both artifact manifests and paired exports, obtains the read-only ROM/module observations and local mirror, and compares actual observed module hashes and imports to candidate exports. It reports exact release string mismatch rather than spoofing the dirty release. The report is reboot-local/reboot-preflight.json. Exit 0 is only a conservative offline screen, 1 indicates an observed check failed, 2 means invalid/unavailable inputs or collection failure. For reviewed existing evidence, --reuse-evidence avoids collecting again; it is marked as reused and can be stale. Review the report and share only necessary evidence, not the module mirror or proprietary images. This script has not been run on the owner's phone or end-to-end with these actual artifacts. It does not construct an image or sign/flash anything. No gate closes.

## Re:Boot component staging (2026-12-08)
A standalone owner-delivered ReBoot-02-staging.zip contains a Python preparation tool, six synthetic unit tests (all passed locally), and Russian instructions. ZIP SHA-256: 69086dc81f5a222677e08950bd12b25e7a834987470dcda2df0e7151be584c0b. The tool requires the pinned original boot SHA-256 821273cb137c82d878a50722d4460a2b591f0a216f20b409fa340a924c51ad35, checks v3/v4 layout bounds and the candidate Image digest against the trusted paired report from run 47924290482. Outputs original header, original ramdisk, candidate Image and a manifest as separate assembly inputs. Original header retains the old kernel length; do not concatenate or flash. No original boot or actual candidate bytes were available in the local staging environment, so actual-input execution, vendor KMI, signing/AVB and device boot remain unverified. Archive delivered separately in chat; not a GitHub release. No gate closes.

## Re:Vendor 03 offline preservation screen
Owner-delivered ReVendor-03-staging.zip SHA256 69cedd95e00fce599d0ae41174b49053b2aad400f6a53adcbed66a4a47760a63. Python tool compares selected hardware-facing IMAGES and flat RADIO entries in two authorized Android target-files ZIPs by streamed SHA256 without extraction. Requires vendor.img; additional observed partition names may be required explicitly. Missing on both is reported, not considered proof. Ten synthetic tests and ZIP integrity check passed locally. No actual source or target target-files were available. Byte identity is not VINTF, KMI, AVB or data-migration certification; differing sparse encodings can cause conservative rejection. Use the matching AOSP release tools for target-files VINTF checks (https://source.android.com/docs/core/architecture/vintf). No driver binaries, flashing, partition modifications or gate closure. The archive is delivered in chat, not a release. Re:System requires matching ROM sources/target-files and Android build environment.

## Re:System 04 source integration module
Owner-delivered ReSystem-04-source.zip SHA256 5e4cdc0dd7dd8a0c9132fc3740517f69b35e1283baf0cbb23c0e8f38c2cff832. Contains Android Soong android_app ReOSSystem, public SDK Java Activity showing device/Android identity, PowerManager thermal status and battery temperature, Russian UI, product make include, GPL-2.0-only source and host test. Intended system_ext placement; minimum SDK 34. No privileged permissions, root, network, thermal writes or device identity overrides. Java 21 host compilation and ten thermal-label assertions passed, XML parsed and ZIP integrity passed. Actual Android APK and Soong compilation, device behavior, ROM integration and OTA remain untested. Exact ROM source and target-files not found; direct Git transport in local environment failed DNS. No flashable package or gate closure. AOSP documentation: https://source.android.com/docs/core/ota/tools and https://source.android.com/docs/core/ota/sign_builds .

## Re:Adapt 05 native recommendation component
Owner-delivered ReAdapt-05-arm64.zip SHA256 a5a60e757e8f1c4ae733c90e17428972a15d2f13c7e223833ec2f63b9ce99ad4. Contains GPL-2.0-only C source/header, Soong static library definition, compiled AArch64 freestanding static archive and host tests. Clang --target=aarch64-linux-android34 compilation succeeded; ELF64 AArch64 and exported ra_step verified; no external undefined symbols observed. Fifteen synthetic scenario groups passed on host with UBSan; archive integrity passed. Chooses calibrated profiles by p95, estimated power and energy/frame within supplied budget, inhibits power increases at moderate thermal status, yields to platform at severe status, rejects stale samples and requires confirmation/dwell. Initial 1500 ms age, three observations and 5000 ms dwell are uncalibrated. No actual device profile data, Android linking, live actuator, thermal measurements, or hardware testing. This is a recommendation library, not a system daemon or flashable module. No gate closes.
