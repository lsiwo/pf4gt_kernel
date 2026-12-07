# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("pair",Path(__file__).with_name("compare-510-builds.py"))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

BASE=b"0x12345678\tmodule_layout\tvmlinux\tEXPORT_SYMBOL\t\n"
FOO=b"0xabcdef01\tfoo\tdrivers/test\tEXPORT_SYMBOL_GPL\tTEST\n"

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old=Path(self.tmp.name)/"baseline"
        self.new=Path(self.tmp.name)/"candidate"
        self.old.mkdir()
        self.new.mkdir()
        self.write(self.old,"a","b",BASE+FOO)
        self.write(self.new,"a","c",BASE+FOO)

    def write(self,root,cfg,img,table):
        (root/"rom-config-comparison.json").write_text(json.dumps({
            "candidate_config_sha256":cfg*64,"release_ready":False}))
        (root/"image.sha256").write_text(img*64+"  /tmp/out/arch/arm64/boot/Image\n")
        (root/"Module.symvers").write_bytes(table)

    def test_equal_config_exports(self):
        r=m.compare(self.old,self.new)
        self.assertTrue(r["screen_passed"])
        self.assertTrue(r["image_hashes_differ"])
        self.assertFalse(r["release_ready"])

    def test_config_changed(self):
        self.write(self.new,"d","c",BASE+FOO)
        self.assertFalse(m.compare(self.old,self.new)["screen_passed"])

    def test_removed_export(self):
        self.write(self.new,"a","c",BASE)
        r=m.compare(self.old,self.new)
        self.assertFalse(r["screen_passed"])
        self.assertEqual(r["exports"]["removed"],["foo"])

    def test_crc_changed(self):
        self.write(self.new,"a","c",BASE+FOO.replace(b"abcdef01",b"abcdef02"))
        self.assertFalse(m.compare(self.old,self.new)["screen_passed"])

    def test_missing_image_digest(self):
        (self.new/"image.sha256").unlink()
        with self.assertRaises(ValueError): m.compare(self.old,self.new)

    def test_bad_image_digest(self):
        (self.new/"image.sha256").write_text("bad  Image\n")
        with self.assertRaises(ValueError): m.compare(self.old,self.new)

    def test_bad_config_digest(self):
        self.write(self.new,"z","c",BASE+FOO)
        with self.assertRaises(ValueError): m.compare(self.old,self.new)

    def test_symlink_evidence(self):
        p=self.new/"Module.symvers"
        p.unlink()
        p.symlink_to(self.old/"Module.symvers")
        with self.assertRaises(ValueError): m.compare(self.old,self.new)

    def test_same_directory(self):
        with self.assertRaises(ValueError): m.compare(self.old,self.old)

if __name__=="__main__":
    unittest.main()
