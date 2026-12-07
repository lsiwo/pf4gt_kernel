#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
# Actual Kleaf DTC build and read-only BSP graph query; no boot images.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
if [[ $# != 2 ]]; then
    echo "usage: $0 NEW_WORKSPACE NEW_EVIDENCE_DIRECTORY" >&2
    exit 2
fi
WORK="$(realpath -m "$1")"
EVIDENCE="$(realpath -m "$2")"
case "$EVIDENCE/" in "$WORK/"*) echo "evidence inside workspace" >&2; exit 2;; esac
case "$WORK/" in "$EVIDENCE/"*) echo "workspace inside evidence" >&2; exit 2;; esac
test ! -e "$WORK"
test ! -e "$EVIDENCE"
mkdir -p "$WORK" "$EVIDENCE"
export GIT_TERMINAL_PROMPT=0
cd "$WORK"
BASE=1e6983be370c1baf010f37ca80f93abb419ebc39
repo init -u https://android.googlesource.com/kernel/manifest \
    -b "$BASE" \
    --depth=1 --no-clone-bundle --no-use-superproject
test "$(git -C .repo/manifests rev-parse HEAD)" = "$BASE"
mkdir -p .repo/local_manifests
repo manifest -o "$EVIDENCE/base-manifest.xml"
python3 "$ROOT/tools/prepare-612-build.py" overlay .repo/local_manifests/rekernel-ingres.xml
python3 "$ROOT/tools/pin-612-compilers.py" "$EVIDENCE/base-manifest.xml" .repo/local_manifests/rekernel-toolchain.xml
cp .repo/local_manifests/rekernel-*.xml "$EVIDENCE/"
repo manifest -o "$EVIDENCE/combined-manifest.xml"
df -h .
# Full dependency checkout is intentional for the first real Bazel experiment.
# Project refs not explicitly overridden are resolved by repo and recorded below.
repo sync -c -j2 --fail-fast --no-clone-bundle --no-use-superproject
repo manifest -r -o "$EVIDENCE/resolved-manifest.xml"
python3 "$ROOT/tools/pin-612-compilers.py" --verify "$EVIDENCE/resolved-manifest.xml"
python3 "$ROOT/tools/prepare-612-layout.py" "$WORK" --apply
python3 "$ROOT/tools/prepare-612-dtc.py" stage "$WORK"
python3 "$ROOT/tools/prepare-612-dtc.py" activate "$WORK"
# Restore the known root symlink even after a failed Bazel command.
trap 'python3 "$ROOT/tools/prepare-612-dtc.py" restore "$WORK" || true' EXIT
df -h .
tools/bazel version
tools/bazel query '@dtc//:*' > "$EVIDENCE/dtc-targets.txt"
for label in dtc fdtget fdtput fdtdump fdtoverlay fdtoverlaymerge dtc_gen libfdt; do
    grep -Fx "@dtc//:$label" "$EVIDENCE/dtc-targets.txt"
done
tools/bazel build --jobs=2 @dtc//:dtc @dtc//:fdtget @dtc//:fdtput \
    @dtc//:fdtdump @dtc//:fdtoverlay @dtc//:fdtoverlaymerge \
    @dtc//:dtc_gen @dtc//:libfdt
EXECROOT="$(tools/bazel info execution_root)"
mkdir "$EVIDENCE/dtc-bin"
for name in dtc fdtget fdtoverlay fdtoverlaymerge; do
    tools/bazel cquery --output=files "@dtc//:$name" > "$EVIDENCE/$name.outputs.txt"
    python3 - "$EXECROOT" "$name" "$EVIDENCE" <<'PY'
import os
from pathlib import Path
import sys
root, name, evidence = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
paths = [root / line.strip() for line in (evidence / (name + ".outputs.txt")).read_text().splitlines()
         if line.strip() and Path(line.strip()).name == name]
paths = [p for p in paths if p.is_file() and os.access(p, os.X_OK)]
if len(paths) != 1:
    raise SystemExit("expected one executable for " + name)
(evidence / "dtc-bin" / name).symlink_to(paths[0].resolve())
PY
done
python3 "$ROOT/tools/test-dtc-overlay.py" "$EVIDENCE/dtc-bin"
sha256sum "$EVIDENCE/dtc-bin/"* > "$EVIDENCE/dtc-binaries.sha256"
printf '%s\n' 'Bazel DTC compiled and synthetic overlay checks passed' > "$EVIDENCE/dtc-result.txt"
# Unconfigured graph, followed by analysis-only configured build. No BSP actions.
tools/bazel query 'deps(//vendor/xiaomi/sm8450:waipio_perf_dist)' > "$EVIDENCE/waipio-deps.txt"
test -s "$EVIDENCE/waipio-deps.txt"
wc -l "$EVIDENCE/waipio-deps.txt"
printf '%s\n' 'Unconfigured dependency graph queried; no kernel build or device validation' > "$EVIDENCE/waipio-result.txt"
# Analyze the actual configured target without running build actions.
# Do not apply donor flags that disable visibility or unsafe-header checks.
tools/bazel build --nobuild --jobs=2 //vendor/xiaomi/sm8450:waipio_perf_dist
printf '%s\n' 'Configured Waipio target analyzed; no BSP build actions requested' > "$EVIDENCE/waipio-analysis-result.txt"
