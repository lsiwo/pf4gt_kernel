# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("crc",Path(__file__).with_name("audit-612-crc.py"))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def basic(symbol,crc):
    return struct.pack("<Q56s",crc,symbol.encode())

def fixture(parts):
    names=b"\0.shstrtab\0"
    for label in parts:
        names+=label.encode()+b"\0"
    data=bytearray(64)
    headers=[(0,)*10]
    for label,payload,kind in [(".shstrtab",names,3)]+[(k,v,1) for k,v in parts.items()]:
        pos=len(data)
        data+=payload
        headers.append((names.index(label.encode()+b"\0"),kind,0,0,pos,len(payload),0,0,1,0))
    off=len(data)
    for h in headers:
        data+=struct.pack("<IIQQQQIIQQ",*h)
    data[:64]=struct.pack("<16sHHIQQQIHHHHHH",b"\x7fELF\x02\x01\x01",1,183,1,0,0,off,0,64,0,0,64,len(headers),1)
    return bytes(data)

SYMVERS="0x00000001\tmodule_layout\tvmlinux\tEXPORT_SYMBOL\t\n0x00000002\tfoo\tdrivers/test\tEXPORT_SYMBOL_GPL\tTEST\n"
class Tests(unittest.TestCase):
    def test_basic_elf(self):
        raw=fixture({"__versions":basic("module_layout",1)+basic("foo",2)})
        self.assertEqual(m.version_records(m.sections(raw)),{"module_layout":1,"foo":2})
    def test_extended(self):
        parts={"__version_ext_crcs":struct.pack("<II",1,2),"__version_ext_names":b"module_layout\0foo\0\0"}
        self.assertEqual(m.version_records(m.sections(fixture(parts))),{"module_layout":1,"foo":2})
    def test_extended_long(self):
        symbol="a"*200
        parts={"__versions":basic("module_layout",1),"__version_ext_crcs":struct.pack("<II",1,2),"__version_ext_names":b"module_layout\0"+symbol.encode()+b"\0"}
        self.assertEqual(m.version_records(parts)[symbol],2)
    def test_bad_elf(self):
        raw=bytearray(fixture({"__versions":basic("module_layout",1)}))
        raw[18]=62
        with self.assertRaises(ValueError): m.sections(raw)
        with self.assertRaises(ValueError): m.sections(fixture({})[:-1])
    def test_missing_layout(self):
        with self.assertRaises(ValueError): m.version_records({"__versions":basic("foo",2)})
    def test_partial_extended(self):
        with self.assertRaises(ValueError): m.version_records({"__version_ext_crcs":struct.pack("<I",1)})
    def test_count(self):
        with self.assertRaises(ValueError): m.version_records({"__version_ext_crcs":struct.pack("<I",1),"__version_ext_names":b"module_layout\0foo\0"})
    def test_disagree(self):
        with self.assertRaises(ValueError): m.version_records({"__versions":basic("module_layout",2),"__version_ext_crcs":struct.pack("<I",1),"__version_ext_names":b"module_layout\0"})
    def test_duplicate(self):
        with self.assertRaises(ValueError): m.version_records({"__versions":basic("module_layout",1)*2})
        with self.assertRaises(ValueError): m.symvers(SYMVERS+SYMVERS)
    def test_compare(self):
        exports=m.symvers(SYMVERS)
        self.assertEqual(m.compare({"module_layout":1,"foo":2},exports),[])
        self.assertEqual([x["reason"] for x in m.compare({"foo":3,"missing":4},exports)],["crc_mismatch","export_missing"])
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            sym=root/"Module.symvers"
            sym.write_text(SYMVERS)
            with self.assertRaises(ValueError): m.inspect(root,sym)
            (root/"a.ko").write_bytes(fixture({"__versions":basic("module_layout",1)}))
            report=m.inspect(root,sym)
            self.assertTrue(report["ok"])
            self.assertFalse(report["release_ready"])
            (root/"b.ko").write_bytes(b"bad")
            self.assertFalse(m.inspect(root,sym)["ok"])
            (root/"c.ko.zst").touch()
            with self.assertRaises(ValueError): m.inspect(root,sym)

if __name__=="__main__":
    unittest.main()
