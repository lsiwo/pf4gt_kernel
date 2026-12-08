# SPDX-License-Identifier: Apache-2.0
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import audit_load_layout as m
COMMON=b"""first_stage_modules := $(strip $(shell cat $(TARGET_KERNEL_SOURCE)/modules.list.msm.waipio))
second_stage_modules := $(strip $(shell cat $(COMMON_PATH)/modules.list.second_stage))
vendor_dlkm_exclusive_modules := $(strip $(shell cat $(COMMON_PATH)/modules.list.vendor_dlkm))
BOARD_VENDOR_RAMDISK_KERNEL_MODULES_LOAD += $(first_stage_modules)
BOARD_VENDOR_RAMDISK_RECOVERY_KERNEL_MODULES_LOAD += $(first_stage_modules) $(second_stage_modules)
BOARD_VENDOR_KERNEL_MODULES_LOAD += $(second_stage_modules) $(vendor_dlkm_exclusive_modules)
BOARD_VENDOR_KERNEL_MODULES_BLOCKLIST_FILE := $(TARGET_KERNEL_SOURCE)/modules.vendor_blocklist.msm.waipio
BOARD_VENDOR_RAMDISK_KERNEL_MODULES_BLOCKLIST_FILE := $(BOARD_VENDOR_KERNEL_MODULES_BLOCKLIST_FILE)
"""
DEVICE=b"""vendor_dlkm_exclusive_modules_ingres := $(strip $(shell cat $(DEVICE_PATH)/modules.list.vendor_dlkm))
BOARD_VENDOR_KERNEL_MODULES_LOAD += $(vendor_dlkm_exclusive_modules_ingres)
"""
class Tests(unittest.TestCase):
    def setUp(self):
        self.files=dict(first=b"a.ko\na.ko\n",second=b"b-c.ko\n",common_dlkm=b"d.ko\n",device_dlkm=b"xm_gamekey.ko\n",blocklist=b"blocklist b_c\nblocklist b_c\n",common_board=COMMON,device_board=DEVICE)
        self.lock=dict(schema=1,device="ingres",expected_counts=dict(first=2,second=1,common_dlkm=1,device_dlkm=1,blocklist=2),scope="fixture")
        self.plan=dict(device="ingres",modules=[dict(id="gamekeys",output="xm_gamekeys.ko"),dict(id="driver",output="sub/d.ko")],wlan_profiles_research=[])
    def audit(self): return m.audit(self.files,self.lock,self.plan)
    def test_exact(self):
        r=self.audit()
        self.assertEqual(r["declared_unique"],4)
        self.assertEqual(r["planned_exact_matches"],1)
        self.assertTrue(r["gamekeys_name_conflict"])
        self.assertFalse(r["release_ready"])
    def test_duplicate_preserved(self):
        r=self.audit()
        self.assertEqual(r["stages"]["first"]["duplicates"],{"a.ko":2})
        self.assertEqual(r["declared_load_lists"]["recovery_vendor_ramdisk"],["a.ko","a.ko","b-c.ko"])
    def test_blocklist(self):
        r=self.audit()
        self.assertEqual(r["explicit_load_blocklist_overlap"],["b-c.ko"])
        self.assertEqual(r["blocklist_duplicates"],{"b_c":2})
    def test_board_drift(self):
        self.files["common_board"]=b""
        with self.assertRaisesRegex(ValueError,"contract"): self.audit()
    def test_count(self):
        self.files["first"]=b"a.ko\n"
        with self.assertRaisesRegex(ValueError,"count"): self.audit()
    def test_invalid_module(self):
        self.files["first"]=b"../a.ko\n"
        with self.assertRaisesRegex(ValueError,"invalid module"): self.audit()
    def test_overlap(self):
        self.files["second"]=b"a.ko\n"
        self.assertEqual(self.audit()["cross_stage_overlap"],{"first:second":["a.ko"]})
    def test_in_tree_plan(self):
        self.plan["modules"]=[dict(id="driver",output="sub/d.ko")]
        self.plan["in_tree_modules"]=[dict(id="gamekeys",output="drivers/input/misc/xm_gamekey.ko")]
        r=self.audit()
        self.assertEqual(r["planned_exact_matches"],2)
        self.assertEqual(r["planned_in_tree_outputs"],1)
        self.assertFalse(r["gamekeys_name_conflict"])
if __name__=="__main__": unittest.main()
