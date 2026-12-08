#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Compile Android executable only. No installation, model download or device writes.
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd)"
llama="$(realpath "$1")"
build="$(realpath -m "$2")"
out="$(realpath -m "$3")"
ndk="${ANDROID_HOME:?SDK required}/ndk/28.2.13676358"
test ! -e "$build"
test ! -e "$out"
test -f "$ndk/build/cmake/android.toolchain.cmake"
grep -Eq '^Pkg.Revision[[:space:]]*=[[:space:]]*28\.2\.13676358[[:space:]]*$' "$ndk/source.properties"
test "$(git -C "$llama" rev-parse HEAD)" = 1579b02545274244eb159d204218d8dfab37baf0
test -z "$(git -C "$llama" status --porcelain)"
cmake -S "$root" -B "$build" \
  -DLLAMA_SOURCE="$llama" \
  -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_TOOLCHAIN_FILE="$ndk/build/cmake/android.toolchain.cmake" \
  -DANDROID_ABI=arm64-v8a -DANDROID_PLATFORM=android-34 \
  -DANDROID_STL=c++_static -DANDROID_SUPPORT_FLEXIBLE_PAGE_SIZES=ON
cmake --build "$build" --target reassist -j 3
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
cp "$build/reassist" "$tmp/reassist"
tools="$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin"
"$tools/llvm-readelf" --file-header --program-headers --dynamic "$tmp/reassist" > "$tmp/readelf.txt"
python3 "$root/verify_android.py" "$tmp/reassist" "$tmp/readelf.txt" > "$tmp/verification.json"
git -C "$llama" rev-parse HEAD > "$tmp/runtime-commit.txt"
cp "$ndk/source.properties" "$tmp/ndk-source.properties"
cp "$llama/LICENSE" "$tmp/LLAMA-LICENSE"
cp "$root/runtime.lock.json" "$tmp/runtime.lock.json"
printf '%s\n' 'Research CLI only; no model packaged. No Android execution or ROM compatibility proven.' > "$tmp/STATUS.txt"
(cd "$tmp" && sha256sum reassist readelf.txt verification.json runtime-commit.txt ndk-source.properties LLAMA-LICENSE runtime.lock.json STATUS.txt > SHA256SUMS)
mkdir "$out"
cp -a "$tmp/." "$out/"
