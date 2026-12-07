#!/usr/bin/env python3
"""Check the known 6.12 layout; never builds or changes source files."""
import argparse
import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "sources/ingres-612.lock.json"
spec = importlib.util.spec_from_file_location("audit", ROOT / "tools/audit-modern-source.py")
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

MARKERS = {
    "common/Makefile": ["VERSION = 6", "PATCHLEVEL = 12", "SUBLEVEL = 81"],
    "common/build.config.constants": ["BRANCH=android16-6.12", "KMI_GENERATION=6",
                                     "CLANG_VERSION=r536225"],
    "vendor/xiaomi/sm8450/BUILD.bazel": ["define_waipio"],
    "vendor/xiaomi/sm8450/soc_repo_path.bzl": ['SOC_MODULES_REPO_PATH="vendor/xiaomi/sm8450-modules"'],
    "vendor/xiaomi/sm8450/build.config.msm.waipio": ["MSM_ARCH=waipio", "BOOT_IMAGE_HEADER_VERSION=4"],
}
DIRS = [
    "build/kernel/kleaf",
    "vendor/xiaomi/sm8450-modules/qcom/opensource/graphics-kernel",
    "vendor/xiaomi/sm8450-modules/qcom/opensource/display-drivers",
    "vendor/xiaomi/sm8450-modules/qcom/opensource/camera-kernel",
    "vendor/xiaomi/sm8450-devicetrees/qcom",
]

def markers(root):
    checks = []
    for rel, expected in MARKERS.items():
        p = root / rel
        try:
            content = p.read_text()
            ok = all(marker in content for marker in expected)
        except (OSError, UnicodeError):
            ok = False
        checks.append(dict(path=rel, present=ok))
    for rel in DIRS:
        checks.append(dict(path=rel, present=(root / rel).is_dir()))
    return checks

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("workspace", type=Path)
    a = p.parse_args()
    lock = json.loads(LOCK.read_text())
    rows = audit.inspect(a.workspace, lock)
    checks = markers(a.workspace)
    ok = all(r["status"] == "match" for r in rows) and all(c["present"] for c in checks)
    print(json.dumps(dict(snapshot_matches=ok, projects=rows, markers=checks,
                          build_ready=False, unresolved=lock["unresolved"]), indent=2))
    return 0 if ok else 1

if __name__ == "__main__":
    raise SystemExit(main())
