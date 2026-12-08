# SPDX-License-Identifier: Apache-2.0
import pathlib
import unittest
import xml.etree.ElementTree as ET
ROOT=pathlib.Path(__file__).resolve().parents[1]/"overlay"
NS="{http://schemas.android.com/apk/res/android}"
class Tests(unittest.TestCase):
    def test_device_layout(self):
        rows=[l.split() for l in (ROOT/"keylayout/xm_gamekey.kl").read_text().splitlines() if l.startswith("key ")]
        self.assertEqual(rows,[["key",str(58+i),"F"+str(i)] for i in range(1,7)])
    def test_product(self):
        text=(ROOT/"reos_ingres.mk").read_text()
        self.assertIn("PRODUCT_PACKAGES += ReDevice",text)
        self.assertIn("$(TARGET_COPY_OUT_VENDOR)/usr/keylayout/xm_gamekey.kl",text)
    def test_manifest_no_privileges(self):
        doc=ET.parse(ROOT/"apps/ReDevice/AndroidManifest.xml").getroot()
        self.assertEqual(doc.findall("uses-permission"),[])
        self.assertEqual(doc.findall("application/service"),[])
        self.assertEqual(doc.findall("application/receiver"),[])
        self.assertEqual(doc.find("application").attrib[NS+"allowBackup"],"false")
if __name__=="__main__": unittest.main()
