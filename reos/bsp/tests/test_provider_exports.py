#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import unittest
import tempfile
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
    def test_group_owners(self):
        p=PROVIDER+b"0x00000001\tother_request\t/path/other\tEXPORT_SYMBOL\t\n"
        self.assertEqual(m.combined_exports(BASE,[(p,["msm_mmrm","other"])])[1],2)
        with self.assertRaisesRegex(ValueError,"owner"): m.combined_exports(BASE,[(p,["msm_mmrm"])])
    def test_group_outputs(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"a.ko").write_bytes(b"fixture")
            self.assertEqual(set(m.module_outputs(root,["a.ko"])),{"a.ko"})
            with self.assertRaisesRegex(ValueError,"missing group"): m.module_outputs(root,["b.ko"])
            (root/"sub").mkdir()
            (root/"sub/a.ko").write_bytes(b"fixture")
            with self.assertRaisesRegex(ValueError,"duplicate group"): m.module_outputs(root,["a.ko"])
    def test_group_symlink(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            (root/"file").write_bytes(b"fixture")
            (root/"a.ko").symlink_to(root/"file")
            with self.assertRaisesRegex(ValueError,"invalid group"): m.module_outputs(root,["a.ko"])
    def test_display_parent(self):
        args=m.build_arguments({"root_variable":"DISPLAY_ROOT","build_options":"display"},Path("/modules/display/msm"),Path("/kernel"))
        self.assertIn("DISPLAY_ROOT=/modules/display",args)
        self.assertIn("KERNEL_ROOT=/kernel",args)
    def test_audio_options(self):
        args=m.build_arguments({"root_variable":"AUDIO_ROOT","build_options":"audio"},Path("/audio"),Path("/kernel"))
        self.assertIn("MODNAME=audio_dlkm",args)
        self.assertIn("TARGET_PRODUCT=ingres",args)
if __name__=="__main__": unittest.main()
