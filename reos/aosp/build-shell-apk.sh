#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
# Public SDK smoke build, not a platform-signed AOSP product.
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd)"
: "${ANDROID_HOME:?Android SDK is required}"
sdk="$ANDROID_HOME/platforms/android-36/android.jar"
bt="$ANDROID_HOME/build-tools/36.0.0"
src="$root/overlay/apps/ReShell"
out="${1:?output directory required}"
mkdir -p "$out"
out="$(cd "$out" && pwd)"
test ! -e "$out/ReShell-debug.apk"
test -f "$sdk"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/classes" "$tmp/dex"
mapfile -d '' sources < <(find "$src/src" -name '*.java' -print0)
test "${#sources[@]}" -gt 0
javac -source 8 -target 8 -bootclasspath "$sdk" -d "$tmp/classes" "${sources[@]}"
jar cf "$tmp/classes.jar" -C "$tmp/classes" .
"$bt/d8" --min-api 34 --lib "$sdk" --output "$tmp/dex" "$tmp/classes.jar"
"$bt/aapt2" link -I "$sdk" --manifest "$src/AndroidManifest.xml" --min-sdk-version 34 --target-sdk-version 36 --version-code 1 --version-name 0.1-preview -o "$tmp/unsigned.apk"
(cd "$tmp/dex" && zip -q "$tmp/unsigned.apk" classes*.dex)
"$bt/zipalign" -f 4 "$tmp/unsigned.apk" "$tmp/aligned.apk"
keytool -genkeypair -keystore "$tmp/test.jks" -storepass android -keypass android -alias reshell-test -keyalg RSA -keysize 2048 -validity 365 -dname "CN=ReShell CI Test" >/dev/null 2>&1
"$bt/apksigner" sign --ks "$tmp/test.jks" --ks-pass pass:android --key-pass pass:android --out "$out/ReShell-debug.apk" "$tmp/aligned.apk"
"$bt/apksigner" verify --verbose --print-certs "$out/ReShell-debug.apk" > "$out/signature-check.txt"
"$bt/zipalign" -c 4 "$out/ReShell-debug.apk"
unzip -t "$out/ReShell-debug.apk"
unzip -l "$out/ReShell-debug.apk" | grep -E '[[:space:]]classes\.dex
"$bt/aapt2" dump badging "$out/ReShell-debug.apk" > "$out/package-info.txt"
(cd "$out" && sha256sum ReShell-debug.apk > SHA256SUMS)

"$bt/aapt2" dump badging "$out/ReShell-debug.apk" > "$out/package-info.txt"
(cd "$out" && sha256sum ReShell-debug.apk > SHA256SUMS)
