# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("thinpair", Path(__file__).with_name("compare-510-thin.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old = Path(self.tmp.name) / "baseline"
        self.new = Path(self.tmp.name) / "candidate"
        for root, variant in ((self.old, "baseline"), (self.new, "candidate")):
            root.mkdir()
            (root/"rom-config-comparison.json").write_text(json.dumps(
                {"candidate_config_sha256":"a"*64,"release_ready":False}))
            (root/"image.sha256").write_text("c"*64+"  out-thin/arch/arm64/boot/Image\n")
            (root/"Module.symvers").write_bytes(b"0x12345678\tmodule_layout\tvmlinux\tEXPORT_SYMBOL\t\n")
            (root/"lto-delta.json").write_text(json.dumps({"schema":1,"variant":variant,
                "release_ready":False,"full_sha256":"b"*64,"thin_sha256":"a"*64,"delta":m.DELTA}))

    def edit(self, **kw):
        path=self.new/"lto-delta.json"
        value=json.loads(path.read_text())
        value.update(kw)
        path.write_text(json.dumps(value))

    def test_pass(self):
        r=m.compare(self.old,self.new)
        self.assertTrue(r["screen_passed"])
        self.assertFalse(r["release_ready"])

    def test_variant(self):
        self.edit(variant="baseline")
        with self.assertRaises(ValueError): m.compare(self.old,self.new)

    def test_config_binding(self):
        self.edit(thin_sha256="d"*64)
        with self.assertRaises(ValueError): m.compare(self.old,self.new)

    def test_extra_delta(self):
        self.edit(delta={**m.DELTA,"CONFIG_CFI_CLANG":["y","n"]})
        with self.assertRaises(ValueError): m.compare(self.old,self.new)

    def test_full_hash_mismatch(self):
        self.edit(full_sha256="d"*64)
        self.assertFalse(m.compare(self.old,self.new)["screen_passed"])

    def test_no_delta(self):
        self.edit(full_sha256="a"*64)
        with self.assertRaises(ValueError): m.compare(self.old,self.new)

    def test_missing_manifest(self):
        (self.new/"lto-delta.json").unlink()
        with self.assertRaises(ValueError): m.compare(self.old,self.new)

    def test_release_claim(self):
        self.edit(release_ready=True)
        with self.assertRaises(ValueError): m.compare(self.old,self.new)

    def test_export_delta(self):
        p=self.new/"Module.symvers"
        p.write_bytes(p.read_bytes().replace(b"12345678",b"12345679"))
        self.assertFalse(m.compare(self.old,self.new)["screen_passed"])

if __name__ == "__main__":
    unittest.main()
