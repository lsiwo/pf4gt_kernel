#!/usr/bin/env python3
"""Generate a local repo overlay and preflight a pinned 6.12 research workspace."""
import argparse
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "sources/ingres-612.lock.json"
TARGET = "//vendor/xiaomi/sm8450:waipio_perf_dist"
LINKS = (
    ("kleaf/bazel.sh", "tools/bazel"),
    ("kleaf/bzlmod/bazel.MODULE.bazel", "MODULE.bazel"),
    ("kleaf/bzlmod/bazel.WORKSPACE.bzlmod", "WORKSPACE.bzlmod"),
)
spec = importlib.util.spec_from_file_location("preflight", ROOT / "tools/check-612-workspace.py")
preflight = importlib.util.module_from_spec(spec)
spec.loader.exec_module(preflight)

def overlay(lock):
    root = ET.Element("manifest")
    ET.SubElement(root, "remote", name="rekernel-ingres", fetch="https://github.com/")
    # Replacing projects by path is intentional; preserve the verified AOSP linkfiles.
    for path in ("common", "build/kernel"):
        ET.SubElement(root, "remove-project", path=path)
    seen = set()
    for entry in lock["projects"]:
        path, repo, revision = (entry[k] for k in ("path", "repo", "revision"))
        if (path in seen or not re.fullmatch(r"[a-zA-Z0-9_./-]+", path)
            or path.startswith("/") or ".." in path.split("/")
            or not re.fullmatch(r"(?:Ingres-lab/[a-zA-Z0-9_.-]+|LineageOS/android_external_dtc)", repo)
            or not re.fullmatch(r"[0-9a-f]{40}", revision)):
            raise ValueError("invalid or duplicate project")
        seen.add(path)
        project = ET.SubElement(root, "project", path=path, name=repo,
                                remote="rekernel-ingres", revision=revision)
        if path == "build/kernel":
            for src,dest in LINKS:
                ET.SubElement(project, "linkfile", src=src, dest=dest)
    if not {"common", "build/kernel", "vendor/xiaomi/sm8450",
            "vendor/xiaomi/sm8450-modules",
            "vendor/xiaomi/sm8450-devicetrees", "external/qcom-dtc"} == seen:
        raise ValueError("unexpected project set")
    ET.indent(root, space="  ")
    return ET.tostring(root, encoding="unicode", xml_declaration=True) + "\n"

def dependencies(root):
    paths = ["tools/bazel", "MODULE.bazel", "WORKSPACE.bzlmod",
             "prebuilts/clang/host/linux-x86/clang-r536225/bin/clang",
             "prebuilts/kernel-build-tools/bazel/linux-x86_64/bazel",
             "prebuilts/build-tools/linux_musl-x86/bin/py3-cmd",
             "build/qcom_build_extensions/BUILD.bazel", "build/msm_kernel_extensions.bzl",
             "soc-repo/BUILD.bazel",
             "external/qcom-dtc/libfdt/fdt.h", "external/qcom-dtc/dtc.c",
             "external/qcom-dtc/fdtoverlaymerge.c",
             "vendor/xiaomi/sm8450-devicetrees/qcom/platform_map.bzl"]
    missing = [p for p in paths if not (root/p).is_file()]
    for path in ("external/bazelbuild-bazel-central-registry", "external/libcap",
                 "external/libcap-ng", "external/lz4", "external/toybox",
                 "external/zlib", "external/zopfli", "external/pigz",
                 "external/python/absl-py", "external/bazel-contrib-bazel_features",
                 "external/bazel-skylib", "external/bazelbuild-platforms",
                 "external/bazelbuild-rules_cc", "external/bazelbuild-rules_license",
                 "external/bazelbuild-rules_pkg", "external/bazelbuild-rules_python",
                 "external/bazelbuild-rules_shell", "bootable/libbootloader/gbl"):
        if not (root/path).is_dir():
            missing.append(path + "/")
    if not any((root/p).is_dir() for p in ("prebuilts/ndk-r27", "prebuilts/ndk-r26")):
        missing.append("prebuilts/ndk-r27 OR prebuilts/ndk-r26/")
    return missing

def validate_pinned_manifest(raw, lock):
    tree = ET.fromstring(raw)
    if tree.tag != "manifest" or tree.findall("include"):
        raise ValueError("expected resolved manifest")
    projects = {}
    for p in tree.findall("project"):
        path = p.get("path", p.get("name", ""))
        rev = p.get("revision", "")
        if (not path or path.startswith("/") or ".." in path.split("/")
                or path in projects or not re.fullmatch(r"[0-9a-f]{40}", rev)):
            raise ValueError("invalid or unpinned project in resolved manifest")
        projects[path] = rev
    if not projects:
        raise ValueError("empty manifest")
    for p in lock["projects"]:
        if projects.get(p["path"]) != p["revision"]:
            raise ValueError("manifest differs from source lock: " + p["path"])

def pinned_manifest(root, lock):
    """Record actual resolved revisions, including the six required locks."""
    raw = subprocess.check_output(["repo", "manifest", "-r"], cwd=root, text=True)
    validate_pinned_manifest(raw, lock)
    return raw

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["overlay","check","query","build"])
    p.add_argument("path", type=Path, help="new XML file for overlay; workspace for other actions")
    p.add_argument("--evidence-dir", type=Path)
    a = p.parse_args()
    lock = json.loads(LOCK.read_text())
    if a.action == "overlay":
        with a.path.open("x") as f:
            f.write(overlay(lock))
        return 0
    root = a.path.resolve()
    rows = preflight.audit.inspect(root, lock)
    markers = preflight.markers(root)
    missing = dependencies(root)
    ready = all(r["status"]=="match" for r in rows) and all(m["present"] for m in markers) and not missing
    print(json.dumps(dict(projects=rows, markers=markers, missing=missing,
                          preflight_pass=ready, release_ready=False), indent=2))
    if not ready:
        return 1
    if a.action == "check":
        return 0
    if not a.evidence_dir:
        p.error("--evidence-dir required for query/build")
    evidence = a.evidence_dir.resolve()
    if evidence.is_relative_to(root):
        p.error("evidence directory must be outside workspace")
    # No implicit sync, checkout, security overrides or flashing.
    manifest = pinned_manifest(root, lock)
    evidence.mkdir(parents=True, exist_ok=False)
    (evidence/"manifest-pinned.xml").write_text(manifest)
    commands = [["tools/bazel", "query", "deps(" + TARGET + ")"]]
    if a.action == "build":
        commands.append(["tools/bazel", "build", TARGET])
    for i, command in enumerate(commands):
        with (evidence/f"command-{i}.log").open("x") as log:
            log.write(repr(command)+"\n")
            log.flush()
            result = subprocess.run(command, cwd=root, stdout=log, stderr=subprocess.STDOUT)
        if result.returncode:
            return result.returncode
    print("Bazel command completed; this is research only, no flashable release.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
