#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("build_modules",Path(__file__).resolve().parents[1]/"build-modules.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
BASE=b"0x12345678\tmodule_layout\tvmlinux\tEXPORT_SYMBOL\t\n"
PROVIDER=b"0xabcdef01\tmmrm_request\t/path/driver/msm-mmrm\tEXPORT_SYMBOL_GPL\t\n"
class Tests(unittest.TestCase):
    def test_merge(self):
        combined,n=m.combined_exports(BASE,[(PROVIDER,"msm_mmrm")])
        self.assertEqual(n,1)
        self.assertEqual(m.audit.sym.parse(combined)["mmrm_request"]["crc"],"0xabcdef01")
    def test_no_provider(self): self.assertEqual(m.combined_exports(BASE,[]),(BASE,0))
    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,"duplicate export"): m.combined_exports(BASE,[(PROVIDER,"msm_mmrm"),(PROVIDER,"msm_mmrm")])
    def test_wrong_owner(self):
        with self.assertRaisesRegex(ValueError,"owner"): m.combined_exports(BASE,[(PROVIDER,"another")])
    def test_invalid_crc(self):
        with self.assertRaisesRegex(ValueError,"invalid export"): m.combined_exports(BASE,[(PROVIDER.replace(b"0xabcdef01",b"bad"),"msm_mmrm")])
    def test_empty(self):
        with self.assertRaisesRegex(ValueError,"size"): m.combined_exports(BASE,[(b"","msm_mmrm")])
if __name__=="__main__": unittest.main()
