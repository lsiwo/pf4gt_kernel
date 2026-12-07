#!/usr/bin/env bash
# Research compile of common only. No privileged installation, packaging or flashing.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"
LOCK="$ROOT/sources/ingres-612-toolchain.lock.json"
get_lock() {
    python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]][sys.argv[3]])' "$LOCK" "$1" "$2"
}
fetch() {
    local key="$1" dir="$2" sparse="${3:-}"
    local rev url
    rev="$(get_lock "$key" revision)"
    url="$(get_lock "$key" repo)"
    [[ "$rev" =~ ^[0-9a-f]{40}$ ]]
    test ! -e "$dir"
    git init "$dir"
    git -C "$dir" remote add origin "$url"
    if [[ -n "$sparse" ]]; then
        git -C "$dir" sparse-checkout init --cone
        git -C "$dir" sparse-checkout set "$sparse"
        git -C "$dir" fetch --depth=1 --filter=blob:none origin "$rev"
    else
        git -C "$dir" fetch --depth=1 origin "$rev"
    fi
    git -C "$dir" checkout --detach FETCH_HEAD
    test "$(git -C "$dir" rev-parse HEAD)" = "$rev"
    test -z "$(git -C "$dir" status --porcelain)"
}
for d in common-612-src clang-612-src rust-612-src out-612; do
    test ! -e "$d"
done
fetch common common-612-src
fetch clang clang-612-src "$(get_lock clang directory)"
fetch rust rust-612-src "$(get_lock rust directory)"
CLANG="$ROOT/clang-612-src/$(get_lock clang directory)"
RUST="$ROOT/rust-612-src/$(get_lock rust directory)"
export PATH="$CLANG/bin:$RUST/bin:$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1
export KCFLAGS="-D__ANDROID_COMMON_KERNEL__"
export KBUILD_BUILD_USER=rekernel KBUILD_BUILD_HOST=ci
export RUSTC="$RUST/bin/rustc"
export RUSTDOC="$RUST/bin/rustdoc"
# Bindgen from host package, not the locked Kleaf toolchain; record actual version.
export BINDGEN="$(command -v bindgen)"
if compgen -G "$CLANG/lib/libclang.so*" >/dev/null; then
    export LIBCLANG_PATH="$CLANG/lib"
fi
clang --version
clang --version | grep -F r536225
"$RUSTC" --version
"$RUSTC" --version | grep -F '1.82.0'
"$BINDGEN" --version
pahole --version
# Probe the actual host compiler and linker before expensive target compilation.
# gendwarfksyms needs elfutils DWARF/ELF and zlib.
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/probe.c" <<'EOF'
#include <dwarf.h>
#include <elfutils/libdw.h>
#include <libelf.h>
#include <zlib.h>
int main(void)
{
    if (elf_version(EV_CURRENT) == EV_NONE)
        return 1;
    Dwarf *dw = dwarf_begin(-1, DWARF_C_READ);
    if (dw) {
        dwarf_end(dw);
        return 1;
    }
    return DW_TAG_compile_unit == 0 || !zlibVersion();
}
EOF
clang "$tmp/probe.c" -ldw -lelf -lz -o "$tmp/probe"
"$tmp/probe"
printf '%s\n' 'Host DWARF/ELF/zlib headers and linkage: passed'
df -h .
SRC="$ROOT/common-612-src"
OUT="$ROOT/out-612"
make -C "$SRC" O="$OUT" rustavailable
make -C "$SRC" O="$OUT" gki_defconfig
# The donor tree already contains an unreviewed root implementation. Do not compile it.
"$SRC/scripts/config" --file "$OUT/.config" --disable KSU
make -C "$SRC" O="$OUT" olddefconfig
for key in ARM64 MODULES MODVERSIONS SECURITY_SELINUX THERMAL RUST CFI_CLANG SHADOW_CALL_STACK; do
    grep -qx "CONFIG_${key}=y" "$OUT/.config"
done
grep -qx '# CONFIG_KSU is not set' "$OUT/.config"
make -C "$SRC" O="$OUT" -j"$(nproc)" Image modules
test -s "$OUT/arch/arm64/boot/Image"
test -s "$OUT/Module.symvers"
sha256sum "$OUT/arch/arm64/boot/Image"
echo 'Common diagnostic compile only. No hardware support, root integration or boot validation established.'
