#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Pin two known compiler revisions in the repo manifest; verify resolved heads."""
import argparse
import json
from pathlib import Path
import re
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
LOCK = ROOT / "sources/ingres-612-toolchain.lock.json"

def expected(lock):
    pairs = {}
    for key in ("clang", "rust"):
        item = lock[key]
        name = item["repo"].removeprefix("https://android.googlesource.com/")
        if not name.startswith("platform/prebuilts/") or not re.fullmatch(r"[0-9a-f]{40}", item["revision"]):
            raise ValueError("unexpected toolchain lock")
        pairs[name] = item["revision"]
    return pairs

def select(tree, lock):
    if tree.tag != "manifest" or tree.findall("include"):
        raise ValueError("expected repo-resolved manifest")
    selected = []
    for name, revision in expected(lock).items():
        matches = [p for p in tree.findall("project") if p.get("name") == name]
        if len(matches) != 1:
            raise ValueError("expected unique project: " + name)
        p = matches[0]
        path = p.get("path", name)
        if path != name.removeprefix("platform/"):
            raise ValueError("unexpected compiler path: " + path)
        selected.append((p, path, revision))
    return selected

def overlay(tree, lock):
    result = ET.Element("manifest")
    for p, path, revision in select(tree, lock):
        ET.SubElement(result, "extend-project", name=p.get("name"), path=path, revision=revision)
    ET.indent(result, space="  ")
    return ET.tostring(result, encoding="unicode", xml_declaration=True) + "\n"

def verify(tree, lock):
    for p, path, revision in select(tree, lock):
        if p.get("revision") != revision:
            raise ValueError("resolved compiler revision differs: " + path)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("output", type=Path, nargs="?")
    parser.add_argument("--verify", action="store_true")
    args = parser.parse_args()
    tree = ET.parse(args.manifest).getroot()
    lock = json.loads(LOCK.read_text())
    if args.verify:
        if args.output:
            parser.error("--verify takes no output")
        verify(tree, lock)
    else:
        if not args.output:
            parser.error("output required")
        with args.output.open("x") as f:
            f.write(overlay(tree, lock))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
