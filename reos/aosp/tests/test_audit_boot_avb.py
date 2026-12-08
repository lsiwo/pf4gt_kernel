# SPDX-License-Identifier: Apache-2.0
import hashlib
import importlib.util
from pathlib import Path
import struct
import unittest

spec=importlib.util.spec_from_file_location("avb",Path(__file__).resolve().parents[1]/"audit_boot_avb.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def image(flags=0,tag=2,part=b"boot"):
    raw=bytearray(16384)
    raw[:8]=b"ANDROID!"
    struct.pack_into("<9I",raw,8,4,0,0,1584,0,0,0,0,4)
    raw[4096:4100]=b"KERN"
    orig=8192
    salt=b"salt"
    digest=hashlib.sha256(salt+raw[:orig]).digest()
    n=(116+len(part)+len(salt)+len(digest)+7)//8*8
    desc=bytearray(16+n)
    struct.pack_into(">QQQ32sIIII",desc,0,tag,n,orig,b"sha256",len(part),len(salt),len(digest),0)
    desc[132:132+len(part+salt+digest)]=part+salt+digest
    aux=(len(desc)+63)//64*64
    raw[orig:orig+4]=b"AVB0"
    struct.pack_into(">IIQQI",raw,orig+4,1,0,0,aux,0)
    struct.pack_into(">QQQII",raw,orig+96,0,len(desc),0,flags,0)
    raw[orig+256:orig+256+len(desc)]=desc
    struct.pack_into(">4sIIQQQ",raw,len(raw)-64,b"AVBf",1,0,orig,orig,256+aux)
    return raw

class Tests(unittest.TestCase):
    def test_hash_not_trust(self):
        r=m.inspect(image())
        self.assertTrue(r["payload_hash_matches"])
        self.assertFalse(r["signature_verified"])
        self.assertFalse(r["release_ready"])
        self.assertIn("embedded_vbmeta_unsigned",r["blockers"])
    def test_tamper(self):
        a=image()
        a[4096]^=1
        self.assertFalse(m.inspect(a)["payload_hash_matches"])
    def test_no_footer(self):
        a=image()
        a[-64:]=bytes(64)
        self.assertFalse(m.inspect(a)["footer_present"])
    def test_disable(self):
        self.assertIn("vbmeta_flags_nonzero",m.inspect(image(flags=3))["blockers"])
    def test_wrong_partition(self):
        with self.assertRaisesRegex(ValueError,"exactly one"): m.inspect(image(part=b"system"))
    def test_descriptor_bounds(self):
        a=image()
        struct.pack_into(">Q",a,8192+256+8,2**63)
        with self.assertRaisesRegex(ValueError,"bounds"): m.inspect(a)
    def test_footer_bounds(self):
        a=image()
        struct.pack_into(">Q",a,len(a)-44,2**63)
        with self.assertRaisesRegex(ValueError,"bounds"): m.inspect(a)
    def test_auth_bounds(self):
        a=image()
        struct.pack_into(">Q",a,8192+40,128)
        with self.assertRaisesRegex(ValueError,"exceeds"): m.inspect(a)
if __name__=="__main__": unittest.main()
