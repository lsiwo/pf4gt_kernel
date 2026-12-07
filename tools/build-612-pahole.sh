#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Build the host tool locally, never install it into the system.
set -euo pipefail
if [[ $# != 3 ]]; then
    echo "usage: $0 PINNED_SOURCE NEW_BUILD_DIR EXPECTED_LIBBPF_SHA" >&2
    exit 2
fi
SRC="$(realpath "$1")"
OUT="$(realpath -m "$2")"
REV="$3"
[[ "$REV" =~ ^[0-9a-f]{40}$ ]]
test ! -e "$OUT"
test "$(git -C "$SRC" rev-parse HEAD:lib/bpf)" = "$REV"
test "$(git -C "$SRC" config -f .gitmodules --get submodule.lib/bpf.url)" = "https://github.com/libbpf/libbpf"
git -C "$SRC" submodule update --init --depth=1 -- lib/bpf
test "$(git -C "$SRC/lib/bpf" rev-parse HEAD)" = "$REV"
test -z "$(git -C "$SRC/lib/bpf" status --porcelain)"
test -z "$(git -C "$SRC" status --porcelain)"
cmake -S "$SRC" -B "$OUT" -DCMAKE_BUILD_TYPE=Release \
    -DBUILD_SHARED_LIBS=OFF -DLIBBPF_EMBEDDED=ON -DGIT_SUBMODULE=OFF
cmake --build "$OUT" --target pahole --parallel "$(nproc)"
test "$("$OUT/pahole" --version)" = v1.28
# Generate a small real DWARF-bearing ELF and verify detached BTF structure.
cat > "$OUT/probe.c" <<'EOF'
struct rk_probe { int member; unsigned long counter; };
volatile struct rk_probe sample = { 7, 42 };
int main(void) { return sample.member == 7 ? 0 : 1; }
EOF
cc -g -O0 "$OUT/probe.c" -o "$OUT/probe"
"$OUT/pahole" --btf_encode_detached="$OUT/probe.btf" "$OUT/probe"
python3 - "$OUT/probe.btf" <<'PY'
import struct
import sys
from pathlib import Path
data = Path(sys.argv[1]).read_bytes()
magic, version, flags, header, type_off, type_len, str_off, str_len = struct.unpack_from("<HBBIIIII", data)
assert magic == 0xeb9f and version == 1 and header >= 24
assert header <= len(data) and type_len > 0 and str_len > 0
assert header + type_off + type_len <= len(data)
assert header + str_off + str_len <= len(data)
assert b"rk_probe\x00" in data[header + str_off:header + str_off + str_len]
print("Pahole source-build DWARF to BTF smoke test passed")
PY
sha256sum "$OUT/pahole" "$OUT/probe.btf"
