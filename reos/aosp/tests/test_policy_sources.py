# SPDX-License-Identifier: Apache-2.0
import sys
import json
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import policy_sources as m
class Tests(unittest.TestCase):
    def setUp(self): self.lock=json.loads(m.LOCK.read_text())
    def test_manifest(self):
        root=ET.fromstring(m.manifest(self.lock))
        self.assertEqual(len(root.findall("project")),3)
        link=root.find("project/linkfile")
        self.assertEqual(link.attrib,{"src":"SEPolicy.mk","dest":"device/qcom/sepolicy_vndr/SEPolicy.mk"})
    def test_missing(self):
        self.lock["policy_sources"].pop()
        with self.assertRaisesRegex(ValueError,"incomplete"): m.manifest(self.lock)
    def test_floating(self):
        self.lock["policy_sources"][0]["revision"]="main"
        with self.assertRaisesRegex(ValueError,"unpinned"): m.manifest(self.lock)
    def test_wrong_repo(self):
        self.lock["policy_sources"][0]["repository"]="Other/unknown"
        with self.assertRaisesRegex(ValueError,"unexpected"): m.manifest(self.lock)
    def test_wrong_link(self):
        self.lock["board_include"]["src"]="other.mk"
        with self.assertRaisesRegex(ValueError,"policy link"): m.manifest(self.lock)
if __name__=="__main__": unittest.main()
