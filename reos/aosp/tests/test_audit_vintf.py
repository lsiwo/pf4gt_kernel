# SPDX-License-Identifier: Apache-2.0
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import audit_vintf as m
def doc(inner,root="manifest",kind="device"):
    return m.parse(f'<{root} version="1.0" type="{kind}">{inner}</{root}>'.encode())
def aidl(name="vendor.lineage.gamekeys",version="1",body="<fqname>IGameKeys/default</fqname>"):
    return f'<hal format="aidl"><name>{name}</name><version>{version}</version>{body}</hal>'
class Tests(unittest.TestCase):
    def test_exact(self): self.assertTrue(m.exact_aidl(doc(aidl()),"vendor.lineage.gamekeys","IGameKeys/default"))
    def test_interface(self):
        d=doc(aidl(body="<interface><name>IGameKeys</name><instance>default</instance></interface>"),"compatibility-matrix","framework")
        self.assertTrue(m.exact_aidl(d,"vendor.lineage.gamekeys","IGameKeys/default"))
    def test_wrong_version(self): self.assertFalse(m.exact_aidl(doc(aidl(version="2")),"vendor.lineage.gamekeys","IGameKeys/default"))
    def test_duplicate(self): self.assertFalse(m.exact_aidl(doc(aidl()+aidl()),"vendor.lineage.gamekeys","IGameKeys/default"))
    def test_extra_instance(self): self.assertFalse(m.exact_aidl(doc(aidl(body="<fqname>IGameKeys/default</fqname><fqname>IGameKeys/other</fqname>")),"vendor.lineage.gamekeys","IGameKeys/default"))
    def test_override(self):
        d=doc('<hal format="hidl" override="true"><name>vendor.qti.esepowermanager</name><transport>hwbinder</transport></hal>')
        self.assertEqual(d["hals"][0]["override"],"true")
        self.assertEqual(d["hals"][0]["versions"],[])
    def test_range(self):
        d=doc('<hal format="hidl" optional="true"><name>vendor.qti.hardware.perf</name><version>2.0-3</version></hal>',"compatibility-matrix","framework")
        self.assertEqual(d["hals"][0]["versions"],["2.0-3"])
        self.assertEqual(d["hals"][0]["optional"],"true")
    def test_entity(self):
        with self.assertRaisesRegex(ValueError,"prohibited"): m.parse(b'<!DOCTYPE manifest><manifest/>')
if __name__=="__main__": unittest.main()
