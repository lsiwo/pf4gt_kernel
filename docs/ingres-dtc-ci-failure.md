# DTC CI failure analysis

Run 47790713426, job 146531952718: exact checkout succeeded; host compile failed on three -Werror=sign-compare diagnostics in libfdt/fdt_overlay.c at lines 1424, 1441, 1687 of pinned LineageOS source. Overlay tests skipped. Source check workflow 47790713451 succeeded.

The first two sites compare signed path lengths against sizeof; third compares signed property length against buffer size. Negative or malformed lengths need dedicated review; do not change signedness or cast blindly. Existing Qualcomm Bazel rule explicitly uses -Wno-sign-compare for the libfdt library, so a native host smoke test may demote only this warning via EXTRA_CFLAGS=-Wno-error=sign-compare. Warnings remain visible and all other -Werror diagnostics remain fatal. This is a diagnostic build, not a correctness fix or approval. No change to production source, compiler hardening, device protection or runtime configuration.

Next require synthetic merge test success, review all three bounds checks and malformed DT input handling, compare actual Qualcomm Bazel rule and DTC version header, and test real ingres overlays. Build and compatibility remain unverified. Historical 5.10 compile was still running when checked.
