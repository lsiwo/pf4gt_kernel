# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import struct
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("crc",Path(__file__).with_name("audit-612-crc.py"))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def fixture(imports, records, invalid_link=False, invalid_size=False, modinfo=None):
    """Synthetic ARM64 ET_REL with linked SHT_SYMTAB and SHT_STRTAB."""
    strings=bytearray(b"\0")
    syms=bytearray(24)
    for symbol, binding, section in imports:
        index=len(strings)
        strings.extend(symbol.encode()+b"\0")
        syms.extend(struct.pack("<IBBHQQ",index,binding<<4,0,section,0,0))
    versions=b"".join(struct.pack("<Q56s",crc,symbol.encode()) for symbol,crc in records.items())
    labels=(".shstrtab",".strtab",".symtab","__versions")
    if modinfo is not None:
        labels+=(".modinfo",)
    shnames=b"\0"+b"".join(x.encode()+b"\0" for x in labels)
    data=bytearray(64)
    headers=[(0,)*10]
    payloads=(shnames,strings,syms,versions)
    kinds=(3,3,2,1)
    links=(0,0,0 if invalid_link else 2,0)
    entries=(0,0,23 if invalid_size else 24,0)
    if modinfo is not None:
        payloads+=(modinfo,)
        kinds+=(1,)
        links+=(0,)
        entries+=(0,)
    for label,payload,kind,link,entry in zip(labels,payloads,kinds,links,entries):
        pos=len(data)
        data+=payload
        headers.append((shnames.index(label.encode()+b"\0"),kind,0,0,pos,len(payload),link,0,1,entry))
    off=len(data)
    for h in headers:
        data+=struct.pack("<IIQQQQIIQQ",*h)
    data[:64]=struct.pack("<16sHHIQQQIHHHHHH",b"\x7fELF\x02\x01\x01",1,183,1,0,0,off,0,64,0,0,64,len(headers),1)
    return bytes(data)

SYMVERS="0x00000001\tmodule_layout\tvmlinux\tEXPORT_SYMBOL\t\n0x00000002\tfoo\tdrivers/test\tEXPORT_SYMBOL_GPL\tTEST\n"
class Tests(unittest.TestCase):
    def setUp(self):
        self.exports=m.symvers(SYMVERS)
        self.records={"module_layout":1,"foo":2}
    def test_strong_weak(self):
        raw=fixture([("foo",1,0),("optional",2,0),("local_defined",0,1)],self.records)
        self.assertEqual(m.undefined_symbols(raw),{"foo":"strong","optional":"weak"})
    def test_duplicate_strong_wins(self):
        raw=fixture([("foo",2,0),("foo",1,0),("foo",2,0)],self.records)
        self.assertEqual(m.undefined_symbols(raw),{"foo":"strong"})
    def test_invalid_link(self):
        with self.assertRaises(ValueError):
            m.undefined_symbols(fixture([],self.records,invalid_link=True))
    def test_invalid_entry(self):
        with self.assertRaises(ValueError):
            m.undefined_symbols(fixture([],self.records,invalid_size=True))
    def test_invalid_binding(self):
        with self.assertRaises(ValueError):
            m.undefined_symbols(fixture([("foo",0,0)],self.records))
    def test_missing_strong_export(self):
        errors,warnings=m.compare_imports({"missing":"strong"},self.records,self.exports)
        self.assertEqual(errors[0]["reason"],"import_export_missing")
        self.assertFalse(warnings)
    def test_missing_weak_export(self):
        errors,warnings=m.compare_imports({"optional":"weak"},self.records,self.exports)
        self.assertFalse(errors)
        self.assertEqual(warnings[0]["reason"],"import_export_missing")
    def test_weak_with_record_but_missing_export(self):
        errors,warnings=m.compare_imports({"optional":"weak"},{**self.records,"optional":3},self.exports)
        self.assertEqual(errors[0]["reason"],"import_export_missing")
        self.assertFalse(warnings)
    def test_missing_crc(self):
        for binding in ("strong","weak"):
            errors,_=m.compare_imports({"foo":binding},{"module_layout":1},self.exports)
            self.assertEqual(errors[0]["reason"],"import_crc_missing")
    def test_final_arm64_no_modpost_exemptions(self):
        raw=fixture([("__this_module",1,0),("_GLOBAL_OFFSET_TABLE_",1,0)],self.records)
        imports=m.undefined_symbols(raw)
        errors,_=m.compare_imports(imports,self.records,self.exports)
        self.assertEqual(len(errors),2)
    def test_inventory(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            sym=root/"Module.symvers"
            sym.write_text(SYMVERS)
            module=root/"test.ko"
            module.write_bytes(fixture([("foo",1,0),("optional",2,0)],self.records))
            r=m.inspect(root,sym,True)
            self.assertTrue(r["ok"])
            self.assertEqual(r["modules"][0]["strong_imports"],1)
            self.assertEqual(len(r["modules"][0]["warnings"]),1)
            self.assertFalse(r["release_ready"])
            module.write_bytes(fixture([("foo",1,0)],{"module_layout":1}))
            self.assertTrue(m.inspect(root,sym)["ok"])
            self.assertFalse(m.inspect(root,sym,True)["ok"])

if __name__=="__main__":
    unittest.main()
