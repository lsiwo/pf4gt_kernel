#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
source "$ROOT/tools/612-kbuild-tools.sh"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
SRC="$tmp/src"
OUT="$tmp/out"
CLANG="$tmp/pinned-clang"
export RUSTC="$tmp/pinned-rustc" RUSTDOC="$tmp/pinned-rustdoc" BINDGEN="$tmp/pinned-bindgen"
mkdir -p "$SRC" "$OUT"
cat > "$SRC/Makefile" <<'EOF'
RUSTC = rustc
RUSTDOC = rustdoc
BINDGEN = bindgen
LLVM = host
ARCH = x86
.PHONY: all recursive inspect
all: inspect recursive
recursive:
	@$(MAKE) inspect
inspect:
	@printf '%s\n' '$(RUSTC)|$(RUSTDOC)|$(BINDGEN)|$(LLVM)|$(ARCH)|$(origin BINDGEN)'
EOF
actual="$(rk_make --no-print-directory all)"
expected="$RUSTC|$RUSTDOC|$BINDGEN|$CLANG/bin/|arm64|command line"
test "$actual" = "$(printf '%s\n%s' "$expected" "$expected")"
echo 'Kbuild explicit tool overrides survive direct and recursive make.'
