# SPDX-License-Identifier: Apache-2.0
import importlib.util
from pathlib import Path
import struct
import unittest

spec=importlib.util.spec_from_file_location("verify",Path(__file__).resolve().parents[1]/"verify_android.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def fixture(machine=183,align=16384,interp=b"/system/bin/linker64\x00",flags=5):
    raw=bytearray(512)
    raw[:16]=b"\x7fELF\x02\x01\x01"+bytes(9)
    struct.pack_into("<HHIQQQIHHHHHH",raw,16,3,machine,1,0x100,64,0,0,64,56,2,0,0,0)
    struct.pack_into("<IIQQQQQQ",raw,64,1,flags,0,0,0,len(raw),len(raw),align)
    struct.pack_into("<IIQQQQQQ",raw,120,3,4,256,256,256,len(interp),len(interp),1)
    raw[256:256+len(interp)]=interp
    return bytes(raw)

DYNAMIC="0x1 (NEEDED) Shared library: [libc.so]\n"

class Tests(unittest.TestCase):
    def test_android(self):
        r=m.inspect(fixture(),DYNAMIC)
        self.assertFalse(r["android_runtime_tested"])
        self.assertFalse(r["release_ready"])
    def test_wrong_arch(self):
        with self.assertRaisesRegex(ValueError,"AArch64"): m.inspect(fixture(machine=62),DYNAMIC)
    def test_4k(self):
        with self.assertRaisesRegex(ValueError,"16 KiB"): m.inspect(fixture(align=4096),DYNAMIC)
    def test_glibc(self):
        with self.assertRaisesRegex(ValueError,"Android dynamic"): m.inspect(fixture(interp=b"/lib/ld-linux-aarch64.so.1\x00"),DYNAMIC)
    def test_dependency(self):
        with self.assertRaisesRegex(ValueError,"dependencies"): m.inspect(fixture(),DYNAMIC+"0x1 (NEEDED) Shared library: [libc++_shared.so]\n")
    def test_rpath(self):
        with self.assertRaisesRegex(ValueError,"search path"): m.inspect(fixture(),DYNAMIC+"0x1d (RUNPATH) Library runpath: [/tmp]\n")
    def test_wx(self):
        with self.assertRaisesRegex(ValueError,"writable executable"): m.inspect(fixture(flags=7),DYNAMIC)
    def test_truncation(self):
        with self.assertRaises(ValueError): m.inspect(fixture()[:100],DYNAMIC)

if __name__=="__main__": unittest.main()
