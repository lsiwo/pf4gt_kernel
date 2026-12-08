# SPDX-License-Identifier: Apache-2.0
import importlib.util
from pathlib import Path
import struct
import unittest
spec=importlib.util.spec_from_file_location("board_images",Path(__file__).resolve().parents[1]/"audit_board_images.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def tree():
    b=bytearray(64)
    struct.pack_into(">10I",b,0,0xd00dfeed,64,56,60,40,17,16,0,4,4)
    struct.pack_into(">I",b,56,9)
    return b
def overlay():
    b=bytearray(4096)
    struct.pack_into(">8I",b,0,0xd7b7ab1e,128,32,32,1,32,4096,0)
    struct.pack_into(">8I",b,32,64,64,1,2,0,0,0,0)
    b[64:128]=tree()
    return b
def vendor():
    b=bytearray(20480)
    b[:8]=b"VNDRBOOT"
    struct.pack_into("<5I",b,8,4,4096,0,0,4)
    struct.pack_into("<II",b,2096,2128,64)
    struct.pack_into("<4I",b,2112,108,1,108,4)
    b[4096:4100]=b"RAM!"
    b[8192:8256]=tree()
    struct.pack_into("<III",b,12288,4,0,3)
    b[12300:12304]=b"dlkm"
    return b
class Tests(unittest.TestCase):
    def test_vendor(self):
        r=m.inspect("vendor_boot",vendor())
        self.assertEqual(r["layout"]["fragments"][0]["name"],"dlkm")
        self.assertFalse(r["release_ready"])
    def test_dtbo(self):
        r=m.inspect("dtbo",overlay())
        self.assertEqual(r["layout"]["entries"][0]["id"],1)
        self.assertFalse(r["release_ready"])
    def test_bad_version(self):
        b=overlay()
        struct.pack_into(">I",b,28,1)
        with self.assertRaisesRegex(ValueError,"version"): m.dtbo(b)
    def test_bad_table(self):
        b=vendor()
        struct.pack_into("<I",b,2116,10000)
        with self.assertRaisesRegex(ValueError,"table"): m.vendor(b)
    def test_ramdisk_range(self):
        b=vendor()
        struct.pack_into("<I",b,12292,1)
        with self.assertRaisesRegex(ValueError,"bounds"): m.vendor(b)
    def test_dtbo_range(self):
        b=overlay()
        struct.pack_into(">I",b,36,32)
        with self.assertRaisesRegex(ValueError,"bounds"): m.dtbo(b)
    def test_fdt_magic(self):
        b=overlay()
        b[64]=0
        with self.assertRaisesRegex(ValueError,"FDT magic"): m.dtbo(b)
    def test_truncation(self):
        with self.assertRaisesRegex(ValueError,"truncated"): m.vendor(vendor()[:8192])
if __name__=="__main__": unittest.main()
