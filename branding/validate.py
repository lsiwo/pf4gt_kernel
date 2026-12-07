#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Check Re:OS identity registry coverage and well-formed self-contained SVGs."""
import json
from pathlib import Path
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
NS="{http://www.w3.org/2000/svg}"
reg=json.loads((ROOT/"docs/technology-names.json").read_text())
components=reg["components"]
expected={e["id"]:e["name"] for e in components}
assert len(expected)==len(components), "duplicate component"
cards=ROOT/"branding/components"
actual={p.stem for p in cards.glob("*.svg")}
assert actual==set(expected), f"component artwork mismatch: {actual ^ set(expected)}"
files=list((ROOT/"branding").rglob("*.svg"))
allowed={NS+k for k in ("svg","title","desc","defs","linearGradient","stop","rect","path","g","text","circle","ellipse")}
masters={"reos-banner.svg","reos-logo-dark.svg","reos-logo-light.svg","reos-mark.svg","reos-mark-dark.svg","reos-mark-light.svg"}
assert masters=={p.name for p in (ROOT/"branding").glob("*.svg")}
for path in files:
    try:
        root=ET.parse(path).getroot()
    except ET.ParseError as exc:
        raise ValueError(f'{path}: {exc}') from exc
    assert root.tag==NS+"svg", path
    assert root.get("viewBox"), path
    title=root.find(NS+"title")
    desc=root.find(NS+"desc")
    assert title is not None and title.text and desc is not None and desc.text, path
    if path.parent==cards:
        assert title.text==expected[path.stem], path
    for node in root.iter():
        assert node.tag in allowed, (path,node.tag)
        for key,value in node.attrib.items():
            assert not key.lower().startswith("on") and "href" not in key.lower(), path
            assert "http:" not in value and "https:" not in value and "data:" not in value, path
print(f"Verified {len(files)} SVGs, including {len(expected)} registered component marks.")
