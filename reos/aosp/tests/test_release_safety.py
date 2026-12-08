# SPDX-License-Identifier: Apache-2.0
import pathlib
import tempfile
import unittest
import sys
ROOT=pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import release_safety as s
class Tests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root=pathlib.Path(self.temp.name)
        for f in s.BOARD_FILES:
            p=self.root/f
            p.parent.mkdir(parents=True,exist_ok=True)
            p.write_text("")
        self.board=self.root/s.BOARD_FILES[1]
    def codes(self,content):
        self.board.write_text(content)
        return {f["code"] for f in s.inspect(self.root)["findings"]}
    def test_exact_donor_risks(self):
        codes=self.codes("BOARD_AVB_ENABLE := true\nBOARD_AVB_KEY_PATH := external/avb/test/data/testkey_rsa2048.pem\nBOARD_AVB_MAKE_VBMETA_IMAGE_ARGS += --flags 3\n")
        self.assertIn("avb_test_key",codes)
        self.assertIn("avb_flags_nonzero_or_unresolved",codes)
    def test_flags_continuation(self):
        self.assertIn("avb_flags_nonzero_or_unresolved",self.codes("BOARD_AVB_MAKE_VBMETA_IMAGE_ARGS += \\\n --flags=0x3\n"))
    def test_unresolved_flags(self):
        self.assertIn("avb_flags_nonzero_or_unresolved",self.codes("BOARD_AVB_MAKE_VBMETA_IMAGE_ARGS += --flags $(FLAGS)\n"))
    def test_disable(self):
        self.assertIn("avb_disable_argument",self.codes("BOARD_AVB_MAKE_VBMETA_IMAGE_ARGS += --disable-verification\n"))
    def test_selinux(self):
        self.assertIn("selinux_disabled_or_permissive",self.codes("BOARD_KERNEL_CMDLINE := androidboot.selinux=permissive\n"))
    def test_no_findings_is_not_release(self):
        self.assertEqual(self.codes("# --flags 3\nBOARD_AVB_ENABLE := true\nBOARD_AVB_MAKE_VBMETA_IMAGE_ARGS += --flags 0\n"),set())
        self.assertFalse(s.inspect(self.root)["release_ready"])
    def test_missing_board(self):
        self.board.unlink()
        self.assertIn("board_source_missing",{x["code"] for x in s.inspect(self.root)["findings"]})
if __name__=="__main__": unittest.main()
