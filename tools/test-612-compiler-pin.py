# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
spec = importlib.util.spec_from_file_location("pin", Path(__file__).with_name("pin-612-compilers.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def setUp(self):
        self.lock = json.loads(m.LOCK.read_text())
        self.root = ET.Element("manifest")
        for name, rev in m.expected(self.lock).items():
            ET.SubElement(self.root, "project", name=name, path=name.removeprefix("platform/"), revision=rev)
    def test_overlay(self):
        root = ET.fromstring(m.overlay(self.root, self.lock))
        self.assertEqual(len(root.findall("extend-project")), 2)
        m.verify(self.root, self.lock)
    def test_mismatch(self):
        self.root[0].set("revision", "main")
        with self.assertRaises(ValueError):
            m.verify(self.root, self.lock)
    def test_duplicate(self):
        self.root.append(self.root[0])
        with self.assertRaises(ValueError):
            m.overlay(self.root, self.lock)
    def test_path(self):
        self.root[0].set("path", "other")
        with self.assertRaises(ValueError):
            m.overlay(self.root, self.lock)

if __name__ == "__main__":
    unittest.main()
