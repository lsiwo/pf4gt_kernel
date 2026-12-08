# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("powerhint",Path(__file__).resolve().parents[1]/"audit_powerhint.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
class Tests(unittest.TestCase):
    def setUp(self):
        self.lock=json.loads(m.LOCK.read_text())
        self.gpu={"gpu_frequency_sets_hz":[list(range(9)),list(range(12))]}
        self.lock["expected"]={"profiles":1,"nonempty":1,"zero_timeout":1}
    def run_xml(self,body):
        raw=("<HintConfigs><Powerhint>"+body+"</Powerhint></HintConfigs>").encode()
        self.lock["source"]["git_blob"]=m.blob(raw)
        return m.audit(raw,self.lock,self.gpu)
    def row(self,res="0x42804000,9",id="0x1"):
        return f'<Config Id="{id}" Enable="true" Target="taro" Timeout="0" Resources="{res}"/>'
    def test_warning(self):
        r=self.run_xml(self.row())
        self.assertEqual(r["gpu_index_warning_count"],1)
        self.assertFalse(r["hardware_write_allowed"])
    def test_valid_index(self): self.assertEqual(self.run_xml(self.row("0x42804000,5"))["gpu_index_warning_count"],0)
    def test_odd(self):
        with self.assertRaisesRegex(ValueError,"pairs"): self.run_xml(self.row("1,2,3"))
    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,"duplicate taro"): self.run_xml(self.row()+self.row(id="1"))
    def test_opcode(self):
        with self.assertRaisesRegex(ValueError,"duplicate resource"): self.run_xml(self.row("1,2,1,3"))
    def test_identity(self):
        with self.assertRaisesRegex(ValueError,"identity"): m.audit(b"<HintConfigs/>",self.lock,self.gpu)
    def test_overflow(self):
        with self.assertRaisesRegex(ValueError,"overflow"): self.run_xml(self.row("1,4294967296"))
if __name__=="__main__": unittest.main()
