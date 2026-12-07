# Recovery after reported bootloop

The 5.10.272 ThinLTO candidate failed to boot on the owner's existing ROM. Do not retry the v1 or v2 image. v2 only repaired unsigned AVB layout, not kernel compatibility. The original boot is the recovery reference, SHA256 821273cb137c82d878a50722d4460a2b591f0a216f20b409fa340a924c51ad35. Its Image identifies Linux 5.10.269-gki-gee20622327b8-dirty, Clang 22.0.2 build 15071444, FullLTO. The exact upstream commit exists, but dirty local changes are unknown. No promise of source identity or boot.

New independent lane pins the discovered source and a candidate AOSP Clang r596125 checkout, requires the full compiler version line and all 6250 canonical configuration values to match the supplied boot. It stops on any difference. For CI, reconstruct using donor fragments and the observed DEBUG_FS/PAGE_OWNER/PAGE_PINNER and FullLTO settings. For local builds, supply the original extracted config with --original-config; the original config is not committed. CI artifacts contain newly resolved configs only, not the uploaded boot.

One candidate change only: allow schedutil to honor pending frequency policy updates even when CPU remains busy, without altering public headers, structures, export definitions, vendor hook signatures or drivers. Baseline stays unmodified. Do not claim improved performance until measured; WALT, GPU and memlat changes deferred so vendor modules remain untouched. Compare actual baseline/candidate CRC tables and ROM modules before a boot test; original kernel release identity and module ABI need independent checks. No new flashable image produced by this lane.

If a failed test leaves the phone in a bootloop, recover the original boot on the same affected slot using the device's known recovery procedure. Do not erase data or flash both slots. Do not disable AVB/SELinux or thermal protection.

All ten R1 gates remain blocked. 

## Verified local extraction
Run `python3 tools/extract-269-config.py boot.img original-269.config` on the owner's build computer. It accepts only the pinned original boot and kernel hashes, extracts a single bounded IKCONFIG gzip stream, verifies its exact raw config hash and refuses to overwrite an existing output. Pass `--original-config original-269.config` to the recovery builder. Six synthetic tests passed locally and actual extraction from the supplied 192 MiB boot matched the pinned raw and canonical hashes (6250 settings). The image and full extracted config are not committed. CI run 47918258153 is in progress, with recovery builder tests passed; not restarted. This is a local extraction aid, not a proof of source identity, compiled config, KMI or device boot.
