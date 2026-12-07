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
for d in common-612-src clang-612-src rust-612-src clang-tools-612-src pahole-612-src pahole-612-build out-612; do
    test ! -e "$d"
done
fetch common common-612-src
fetch clang clang-612-src "$(get_lock clang directory)"
fetch rust rust-612-src "$(get_lock rust directory)"
fetch bindgen clang-tools-612-src "$(get_lock bindgen directory)"
fetch pahole pahole-612-src
CLANG="$ROOT/clang-612-src/$(get_lock clang directory)"
RUST="$ROOT/rust-612-src/$(get_lock rust directory)"
export PATH="$CLANG/bin:$RUST/bin:$(dirname "$ROOT/clang-tools-612-src/$(get_lock bindgen directory)/$(get_lock bindgen binary)"):$PATH"
export ARCH=arm64 LLVM=1 LLVM_IAS=1
export KCFLAGS="-D__ANDROID_COMMON_KERNEL__"
export KBUILD_BUILD_USER=rekernel KBUILD_BUILD_HOST=ci
export RUSTC="$RUST/bin/rustc"
export RUSTDOC="$RUST/bin/rustdoc"
# Use the Android toolchain candidate, never the incompatible distro bindgen.
export BINDGEN="$ROOT/clang-tools-612-src/$(get_lock bindgen directory)/$(get_lock bindgen binary)"
if [[ ! -x "$BINDGEN" ]]; then
    echo "Missing pinned Android bindgen: $BINDGEN" >&2
    find "$ROOT/clang-tools-612-src" -maxdepth 4 -iname '*bindgen*' -print >&2
    exit 1
fi
export LIBCLANG_PATH="$CLANG/lib"
if ! compgen -G "$LIBCLANG_PATH/libclang.so*" >/dev/null; then
    echo "Missing pinned libclang in $LIBCLANG_PATH" >&2
    exit 1
fi
sha256sum "$BINDGEN"
printf 'BINDGEN=%s\nLIBCLANG_PATH=%s\n' "$BINDGEN" "$LIBCLANG_PATH"
clang --version
clang --version | grep -F r536225
"$RUSTC" --version
"$RUSTC" --version | grep -F '1.82.0'
"$BINDGEN" --version
if "$BINDGEN" --version | grep -Eq '^bindgen 0\.66\.[01]([[:space:]]|$)'; then
    echo "Rejecting known problematic bindgen versions 0.66.0/0.66.1" >&2
    exit 1
fi
# Build a verified source revision with its pinned embedded libbpf.
bash "$ROOT/tools/build-612-pahole.sh" "$ROOT/pahole-612-src" "$ROOT/pahole-612-build" "$(get_lock pahole libbpf_revision)"
export PAHOLE="$ROOT/pahole-612-build/pahole"
test -x "$PAHOLE"
sha256sum "$PAHOLE"
pahole_version="$("$PAHOLE" --version)"
printf 'Pinned PAHOLE=%s version=%s\n' "$PAHOLE" "$pahole_version"
# v1.25 hit the fixed per-CPU array limit; require a newer generation.
if [[ ! "$pahole_version" =~ ^v([0-9]+)\.([0-9]+) ]]; then
    echo "Unexpected pahole version format" >&2
    exit 1
fi
if (( BASH_REMATCH[1] < 1 || (BASH_REMATCH[1] == 1 && BASH_REMATCH[2] < 26) )); then
    echo "Pinned pahole is older than v1.26; refusing known problematic generation" >&2
    exit 1
fi
export PATH="$(dirname "$PAHOLE"):$PATH"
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
source "$ROOT/tools/612-kbuild-tools.sh"
rk_make rustavailable
rk_make gki_defconfig
# The donor tree already contains an unreviewed root implementation. Do not compile it.
"$SRC/scripts/config" --file "$OUT/.config" --disable KSU
rk_make olddefconfig
for key in ARM64 MODULES MODVERSIONS SECURITY_SELINUX THERMAL RUST CFI_CLANG SHADOW_CALL_STACK DEBUG_INFO_BTF; do
    grep -qx "CONFIG_${key}=y" "$OUT/.config"
done
grep -qx '# CONFIG_KSU is not set' "$OUT/.config"
# Isolate preparation (including real kernel Rust bindings) from target compilation.
rk_make -j"$(nproc)" prepare
test -s "$OUT/rust/bindings/bindings_generated.rs"
test -s "$OUT/rust/uapi/uapi_generated.rs"
echo 'Actual kernel Rust bindings generated successfully'
rk_make -j"$(nproc)" Image modules
test -s "$OUT/arch/arm64/boot/Image"
test -s "$OUT/Module.symvers"
test -s "$OUT/vmlinux"
"$CLANG/bin/llvm-readelf" -SW "$OUT/vmlinux" > "$OUT/vmlinux.sections.txt"
grep -E '[[:space:]]\.BTF[[:space:]]' "$OUT/vmlinux.sections.txt"
sha256sum "$OUT/arch/arm64/boot/Image"
echo 'Common diagnostic compile only. No hardware support, root integration or boot validation established.'
