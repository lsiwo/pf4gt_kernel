#!/bin/bash
# SPDX-License-Identifier: GPL-2.0-only
# Build-host resource bound only; no target compiler/config policy changes.
set -euo pipefail
: "$REKERNEL_REAL_LD" "$REKERNEL_LINK_JOBS"
[[ "$REKERNEL_REAL_LD" = /* && -x "$REKERNEL_REAL_LD" ]]
[[ "$REKERNEL_LINK_JOBS" =~ ^[1-8]$ ]]
# Version and help probes must be byte-for-byte identical to the real linker.
if [[ $# == 1 && ( "$1" == "--version" || "$1" == "-v" || "$1" == "--help" ) ]]; then
    exec "$REKERNEL_REAL_LD" "$@"
fi
# Do not replace KBUILD_LDFLAGS: keep all of the donor's flags.
for arg in "$@"; do
    case "$arg" in
        --threads|--threads=*|--thinlto-jobs|--thinlto-jobs=*)
            echo "Conflicting linker concurrency option: $arg" >&2
            exit 2;;
    esac
done
exec "$REKERNEL_REAL_LD" --threads="$REKERNEL_LINK_JOBS" --thinlto-jobs="$REKERNEL_LINK_JOBS" "$@"
