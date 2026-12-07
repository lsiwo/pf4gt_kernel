# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import struct
import unittest

spec=importlib.util.spec_from_file_location("image",Path(__file__).with_name("audit-arm64-image.py"))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def sample(size=128, flags=10, magic=m.MAGIC, pe=0, reserved=0):
    raw=bytearray(struct.pack("<II6QII",0,0,0,size,flags,reserved,0,0,magic,pe)+bytes(64))
    if pe==64:
        raw[:2]=b"MZ"
        raw[64:68]=b"PE\0\0"
        struct.pack_into("<H",raw,68,0xaa64)
    return bytes(raw)

class Tests(unittest.TestCase):
    def test_header(self):
        r=m.inspect(sample())
        self.assertEqual(r["page_bytes"],4096)
        self.assertFalse(r["release_ready"])
    def test_larger_file(self):
        self.assertEqual(m.inspect(sample(size=96))["file_minus_effective_bytes"],32)
    def test_larger_memory(self):
        self.assertEqual(m.inspect(sample(size=4096))["file_minus_effective_bytes"],-3968)
    def test_pe(self):
        self.assertTrue(m.inspect(sample(pe=64))["pe_signature_present"])
    def test_invalid_pe(self):
        with self.assertRaises(ValueError): m.inspect(sample(pe=1000))
    def test_bad_machine(self):
        raw=bytearray(sample(pe=64))
        raw[68:70]=b"\x64\x86"
        with self.assertRaises(ValueError): m.inspect(raw)
    def test_bad_magic(self):
        with self.assertRaises(ValueError): m.inspect(sample(magic=0))
    def test_wrong_flags(self):
        for flags in (0,3,4,6,18):
            with self.subTest(flags=flags), self.assertRaises(ValueError): m.inspect(sample(flags=flags))
    def test_reserved(self):
        with self.assertRaises(ValueError): m.inspect(sample(reserved=1))
    def test_zero_effective(self):
        with self.assertRaises(ValueError): m.inspect(sample(size=0))
    def test_truncated(self):
        with self.assertRaises(ValueError): m.inspect(sample()[:63])

if __name__=="__main__":
    unittest.main()
