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
