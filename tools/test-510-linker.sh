#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/ld" <<'EOF'
#!/bin/bash
printf '%s\n' "$@"
EOF
chmod +x "$tmp/ld"
export REKERNEL_REAL_LD="$tmp/ld" REKERNEL_LINK_JOBS=2
run() { bash "$root/tools/510-linker.sh" "$@"; }
test "$(run --version)" = "--version"
test "$(run --help)" = "--help"
test "$(run -r -o 'object with spaces.o' --whole-archive a.o)" = "$(printf '%s\n' --threads=2 --thinlto-jobs=2 -r -o 'object with spaces.o' --whole-archive a.o)"
if run --threads=4 -r >/dev/null 2>&1; then exit 1; fi
if run --thinlto-jobs=4 -r >/dev/null 2>&1; then exit 1; fi
if REKERNEL_LINK_JOBS=0 run -r >/dev/null 2>&1; then exit 1; fi
if REKERNEL_LINK_JOBS=9 run -r >/dev/null 2>&1; then exit 1; fi
echo 'Linker argument preservation and concurrency bounds passed.'
