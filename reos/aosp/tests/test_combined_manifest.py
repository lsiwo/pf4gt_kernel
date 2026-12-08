# SPDX-License-Identifier: Apache-2.0
import sys
from pathlib import Path
import unittest
import xml.etree.ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import combined_manifest as m
REV="1"*40
def base(path="frameworks/base",extra="",revision=REV):
    return f'<manifest><remote name="aosp" fetch="https://example.invalid/"/><project name="platform/base" path="{path}" revision="{revision}"/>{extra}</manifest>'.encode()
class Tests(unittest.TestCase):
    def test_default(self):
        raw,r=m.combine(base())
        self.assertEqual(len(ET.fromstring(raw).findall("project")),27)
        self.assertEqual(len(ET.fromstring(raw).findall("project/linkfile")),2)
        self.assertFalse(r["vendor_donors_included"])
        self.assertFalse(r["build_ready"])
    def test_optional_vendor(self):
        raw,r=m.combine(base(),True)
        self.assertEqual(len(ET.fromstring(raw).findall("project")),29)
        self.assertTrue(r["vendor_donors_included"])
        self.assertFalse(r["release_ready"])
    def test_exact_collision(self):
        with self.assertRaisesRegex(ValueError,"collision"): m.combine(base("hardware/xiaomi"))
    def test_ancestor_collision(self):
        with self.assertRaisesRegex(ValueError,"collision"): m.combine(base("hardware/qcom-caf/sm8450"))
    def test_descendant_collision(self):
        with self.assertRaisesRegex(ValueError,"collision"): m.combine(base("hardware/xiaomi/child"))
    def test_unresolved(self):
        with self.assertRaisesRegex(ValueError,"flattened"): m.combine(base(extra='<include name="other.xml"/>'))
    def test_floating(self):
        with self.assertRaisesRegex(ValueError,"not pinned"): m.combine(base(revision="main"))
    def test_link_collision(self):
        with self.assertRaisesRegex(ValueError,"collision"): m.combine(base("hardware/qcom-caf/sm8450/Android.bp"))
    def test_remote_collision(self):
        with self.assertRaisesRegex(ValueError,"remote name conflict"): m.combine(base(extra='<remote name="reos-hal-research" fetch="https://example.invalid/"/>'))
    def test_policy_project_collision(self):
        with self.assertRaisesRegex(ValueError,"collision"): m.combine(base("device/qcom/sepolicy"))
    def test_policy_link_collision(self):
        with self.assertRaisesRegex(ValueError,"collision"): m.combine(base("device/qcom/sepolicy_vndr/SEPolicy.mk"))
    def test_policy_link_lock(self):
        p=m.read_json(m.policy_sources.LOCK)
        p["board_include"]["dest"]="device/qcom/other.mk"
        with self.assertRaisesRegex(ValueError,"policy link"): m.combine(base(),policy_lock=p)
    def test_vendor_lock_drift(self):
        v=m.read_json(m.vendor.LOCK)
        v["donors"][0]["device_revision"]="0"*40
        with self.assertRaisesRegex(ValueError,"lock drift"): m.combine(base(),vendor_lock=v)
if __name__=="__main__": unittest.main()
