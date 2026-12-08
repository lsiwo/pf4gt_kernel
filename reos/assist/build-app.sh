#!/usr/bin/env bash
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
root="$(cd "$(dirname "$0")" && pwd)"
lib="$(realpath "$1")"
out="$(realpath -m "$2")"
: "${ANDROID_HOME:?SDK required}"
sdk="$ANDROID_HOME/platforms/android-36/android.jar"
bt="$ANDROID_HOME/build-tools/36.0.0"
ndk="$ANDROID_HOME/ndk/28.2.13676358"
test ! -e "$out"
test -f "$lib"
tmp="$(mktemp -d)"
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/classes" "$tmp/dex" "$tmp/payload/lib/arm64-v8a" "$tmp/result"
"$ndk/toolchains/llvm/prebuilt/linux-x86_64/bin/llvm-readelf" --file-header --program-headers --dynamic --dyn-syms --wide "$lib" > "$tmp/result/native-readelf.txt"
grep -F 'Java_org_lsiwo_reos_assist_AssistActivity_nativeGenerate' "$tmp/result/native-readelf.txt"
grep -E 'Machine:.*AArch64' "$tmp/result/native-readelf.txt"
cp "$lib" "$tmp/payload/lib/arm64-v8a/libreassist_jni.so"
mapfile -d '' sources < <(find "$root/android-app/src" -name '*.java' -print0)
javac --release 8 -classpath "$sdk" -d "$tmp/classes" "${sources[@]}"
jar cf "$tmp/classes.jar" -C "$tmp/classes" .
"$bt/d8" --min-api 34 --lib "$sdk" --output "$tmp/dex" "$tmp/classes.jar"
"$bt/aapt2" link -I "$sdk" --manifest "$root/android-app/AndroidManifest.xml" --min-sdk-version 34 --target-sdk-version 36 --version-code 1 --version-name 0.1-preview -o "$tmp/unsigned.apk"
(cd "$tmp/dex" && zip -q "$tmp/unsigned.apk" classes*.dex)
(cd "$tmp/payload" && zip -0 -q "$tmp/unsigned.apk" lib/arm64-v8a/libreassist_jni.so)
"$bt/zipalign" -P 16 -f 4 "$tmp/unsigned.apk" "$tmp/aligned.apk"
keytool -genkeypair -keystore "$tmp/test.jks" -storepass android -keypass android -alias reassist-test -keyalg RSA -keysize 2048 -validity 365 -dname "CN=ReAssist CI Test" >/dev/null 2>&1
"$bt/apksigner" sign --ks "$tmp/test.jks" --ks-pass pass:android --key-pass pass:android --out "$tmp/result/ReAssist-debug.apk" "$tmp/aligned.apk"
"$bt/apksigner" verify --verbose --print-certs "$tmp/result/ReAssist-debug.apk" > "$tmp/result/signature-check.txt"
"$bt/zipalign" -c -P 16 4 "$tmp/result/ReAssist-debug.apk"
unzip -t "$tmp/result/ReAssist-debug.apk"
unzip -Z1 "$tmp/result/ReAssist-debug.apk" | grep -Fx classes.dex
unzip -Z1 "$tmp/result/ReAssist-debug.apk" | grep -Fx lib/arm64-v8a/libreassist_jni.so
"$bt/aapt2" dump badging "$tmp/result/ReAssist-debug.apk" > "$tmp/result/package-info.txt"
cp "$3" "$tmp/result/LLAMA-LICENSE"
cp "$root/runtime.lock.json" "$tmp/result/runtime.lock.json"
(cd "$tmp/result" && sha256sum ReAssist-debug.apk > SHA256SUMS)
mkdir "$out"
cp -a "$tmp/result/." "$out/"
