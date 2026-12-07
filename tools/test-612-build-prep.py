#!/usr/bin/env python3
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET
p = Path(__file__).with_name("prepare-612-build.py")
spec = importlib.util.spec_from_file_location("prep", p)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def test_overlay(self):
        lock = json.loads(m.LOCK.read_text())
        root = ET.fromstring(m.overlay(lock))
        self.assertEqual(len(root.findall("project")), 6)
        self.assertEqual(len(root.findall("remove-project")), 2)
        dtc = root.find("./project[@path='external/qcom-dtc']")
        self.assertEqual(dtc.get("name"), "LineageOS/android_external_dtc")
        self.assertEqual(dtc.get("revision"), lock["projects"][-1]["revision"])
        build = root.find("./project[@path='build/kernel']")
        self.assertEqual(len(build.findall("linkfile")), 3)
        self.assertEqual(build.get("revision"), lock["projects"][1]["revision"])
    def test_duplicate(self):
        lock = json.loads(m.LOCK.read_text())
        lock["projects"].append(lock["projects"][0])
        with self.assertRaises(ValueError): m.overlay(lock)
    def test_invalid_revision(self):
        lock = json.loads(m.LOCK.read_text())
        lock["projects"][0]["revision"] = "main"
        with self.assertRaises(ValueError): m.overlay(lock)
    def test_missing_dependency(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.assertIn("external/qcom-dtc/dtc.c", m.dependencies(root))
            missing = m.dependencies(root)
            for rel in missing:
                if " OR " in rel:
                    (root/"prebuilts/ndk-r27").mkdir(parents=True, exist_ok=True)
                    continue
                p = root/rel
                if rel.endswith("/"):
                    p.mkdir(parents=True, exist_ok=True)
                else:
                    p.parent.mkdir(parents=True, exist_ok=True)
                    p.touch()
            self.assertEqual(m.dependencies(root), [])

    def test_resolved_manifest(self):
        lock = json.loads(m.LOCK.read_text())
        root = ET.Element("manifest")
        for item in lock["projects"]:
            ET.SubElement(root, "project", path=item["path"], revision=item["revision"])
        m.validate_pinned_manifest(ET.tostring(root), lock)
        root[0].set("revision", "b"*40)
        with self.assertRaises(ValueError):
            m.validate_pinned_manifest(ET.tostring(root), lock)

    def test_unpinned_extra(self):
        lock = json.loads(m.LOCK.read_text())
        root = ET.Element("manifest")
        for item in lock["projects"]:
            ET.SubElement(root, "project", path=item["path"], revision=item["revision"])
        ET.SubElement(root, "project", path="external/extra", revision="main")
        with self.assertRaises(ValueError):
            m.validate_pinned_manifest(ET.tostring(root), lock)

if __name__ == "__main__":
    unittest.main()
