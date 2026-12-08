# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("preflight", ROOT/"preflight.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def setUp(self):
        self.lock=json.loads((ROOT/"sources.lock.json").read_text())
    def test_missing_tree(self):
        with tempfile.TemporaryDirectory() as d:
            r=m.report(Path(d),1,1,self.lock)
            self.assertFalse(r["build_ready"])
            self.assertIn("device/xiaomi/ingres/BoardConfig.mk",r["missing_paths"])
    def test_paths_not_proof(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            for path in ["build/envsetup.sh","build/soong/soong_ui.bash",".repo/manifest.xml"]+self.lock["required_paths"]:
                p=root/path
                p.parent.mkdir(parents=True,exist_ok=True)
                p.touch()
            r=m.report(root,m.MIN_DISK,m.RECOMMENDED_RAM,self.lock)
            self.assertEqual(r["missing_paths"],[])
            self.assertFalse(r["release_ready"])
            self.assertFalse(r["build_ready"])
    def test_home_manifest(self):
        manifest=ET.parse(ROOT/"overlay/apps/ReShell/AndroidManifest.xml").getroot()
        ns="{http://schemas.android.com/apk/res/android}"
        self.assertEqual(manifest.findall("uses-permission"),[])
        self.assertIn("android.intent.category.HOME",[x.attrib[ns+"name"] for x in manifest.findall(".//category")])
    def test_product_declares_shell(self):
        product=(ROOT/"overlay/reos_ingres.mk").read_text()
        self.assertIn("PRODUCT_PACKAGES += ReShell",product)
        self.assertIn("PRODUCT_DEVICE := ingres",product)
    def test_kernel_candidate_identity(self):
        self.assertEqual(self.lock["kernel"]["matching_exports"],16572)
        self.assertEqual(len(self.lock["kernel"]["image_sha256"]),64)
        self.assertEqual(self.lock["kernel"]["status"],"built_vendor_kmi_unverified")

if __name__=="__main__": unittest.main()
