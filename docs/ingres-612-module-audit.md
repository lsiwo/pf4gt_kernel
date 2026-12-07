# Ingres 6.12 module packaging audit (ABI-01 / BUILD-01)

Exact device source Ingres-lab/android_device_xiaomi_sm8450-common @ 8a38c57a1bf3589ed08aec65c9ee112ea3ade007, files modules.list.first_stage.612 (84), modules.list.second_stage.612 (179), modules.list.vendor_dlkm.612 (44), modules.list.boot_deps.612 (14). 321 entries, 320 distinct filenames: qrng_dlkm.ko appears in both first and second stages. This overlap is recorded, not silently deleted. List availability is not compiled module availability.

New offline checker reads actual pinned clean source lists and inventories uncompressed .ko files with host kmod modinfo, hashes, vermagic release, built-in list and declared hard dependencies. Early inventory must satisfy dependencies independently of late-only modules. Full inventory is deduplicated union of all packaged modules, early copies must match. Never edits module lists, packages or images. Use actual staging inventory, not arbitrary build output. A first-stage module in a late partition is not accepted. No automatic changes to source, security or device.

Example after actual build:
python3 tools/audit-612-modules.py --device-source /path/to/sm8450-common --early /path/to/early --full /path/to/full --builtin /path/to/modules.builtin --kernelrelease ACTUAL_KERNEL_RELEASE

This is a strict conservative packaging preflight; actual Android loader sequencing, softdep, compressed modules, signature validation, modversions CRCs, firmware, KMI and boot require separate checks. Builtins list must match candidate build. Requires modinfo on host. Eight synthetic tests cover absence, mismatch, dependency closure and duplicate names. No actual 6.12 modules have been produced or inspected. Historical 5.10 candidate run 47787001857 job 146519582367 reached LTO vmlinux.o; runner shutdown signal exit 143 interrupted it, no compiler error shown in available log. 6.12 common run 47792644446 still in progress at inspection. No retry or cancel in this commit.

## Re:ABI CRC extension
See [recorded symbol CRC audit](reabi-crc-audit.md) for the separate 6.12 basic/extended modversion experiment. Packaging success alone does not establish symbol compatibility.
