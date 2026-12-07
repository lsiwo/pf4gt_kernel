#!/usr/bin/env python3
"""Inventory direct paths in a pinned base manifest before fetching a full workspace.

This is not repo's manifest resolver. Includes are expanded for discovery; other
manifest transformations are explicitly flagged, never treated as proof of readiness.
"""
import argparse
import json
from pathlib import Path
import xml.etree.ElementTree as ET

REQUIRED = (
    "common", "build/kernel", "prebuilts/kernel-build-tools",
    "prebuilts/build-tools", "prebuilts/clang/host/linux-x86",
    "external/bazelbuild-bazel-central-registry", "external/libcap",
    "external/libcap-ng", "external/lz4", "external/toybox", "external/zlib",
    "external/zopfli", "external/pigz", "external/python/absl-py",
    "external/bazel-contrib-bazel_features", "external/bazel-skylib",
    "external/bazelbuild-platforms", "external/bazelbuild-rules_cc",
    "external/bazelbuild-rules_license", "external/bazelbuild-rules_pkg",
    "external/bazelbuild-rules_python", "external/bazelbuild-rules_shell",
    "bootable/libbootloader/gbl",
)
QCOM = ("external/qcom-dtc", "build/qcom_build_extensions",
        "bootable/bootloader/edk2", "vendor/xiaomi/sm8450",
        "vendor/xiaomi/sm8450-modules", "vendor/xiaomi/sm8450-devicetrees")

def discover(root, entry="default.xml"):
    root = root.resolve()
    seen, active, projects, transformations = set(), set(), {}, []
    def visit(name):
        p = (root/name).resolve()
        if not p.is_relative_to(root) or p in active:
            raise ValueError("unsafe or cyclic manifest include")
        if p in seen:
            return
        active.add(p)
        tree = ET.parse(p).getroot()
        if tree.tag != "manifest":
            raise ValueError("not a manifest")
        for node in tree:
            if node.tag == "include":
                visit(node.attrib["name"])
            elif node.tag == "project":
                path = node.get("path", node.attrib.get("name", ""))
                if not path or path.startswith("/") or ".." in path.split("/"):
                    raise ValueError("invalid manifest path")
                projects.setdefault(path, []).append({
                    "name": node.get("name"), "revision": node.get("revision"),
                    "remote": node.get("remote"), "file": str(p.relative_to(root))})
                if node.findall("project"):
                    transformations.append("nested projects: " + path)
            elif node.tag in ("remove-project", "extend-project", "submanifest"):
                transformations.append(node.tag + ": " + str(node.attrib))
        active.remove(p)
        seen.add(p)
    visit(entry)
    return projects, transformations

def report(root, lock):
    projects, transformations = discover(root)
    overlay = {p["path"] for p in lock["projects"]}
    def find(path):
        # A parent checkout may supply the requested subdirectory, not proof.
        if path in overlay:
            return "overlay_locked"
        if path in projects:
            return "base_declared"
        if any(path.startswith(p + "/") for p in projects):
            return "parent_checkout_possible"
        return "not_declared"
    return {
        "scope": "static path discovery only, no sync, no inherited revision resolution",
        "base_projects": projects,
        "manifest_transformations": transformations,
        "kleaf": {p:find(p) for p in REQUIRED},
        "ndk_alternatives": {p:find(p) for p in ("prebuilts/ndk-r26","prebuilts/ndk-r27")},
        "qualcomm_review": {p:find(p) for p in QCOM},
        "build_ready": False,
    }

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest_checkout", type=Path)
    p.add_argument("--lock", type=Path, default=Path(__file__).resolve().parents[1]/"sources/ingres-612.lock.json")
    a = p.parse_args()
    print(json.dumps(report(a.manifest_checkout,json.loads(a.lock.read_text())),indent=2))
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
