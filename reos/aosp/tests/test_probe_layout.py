# SPDX-License-Identifier: Apache-2.0
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("probe_layout",Path(__file__).resolve().parents[1]/"probe_layout.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def response():
    rows=[]
    for i,name in enumerate(m.NAMES):
        base=name[:-2] if name.endswith(("_a","_b")) else name
        rows.append(f"{name}\tsda{i+1}\t{m.SIZES.get(base,4096)//512}")
    return "\n".join(rows)
class Tests(unittest.TestCase):
    def test_exact_sizes(self):
        r,alias=m.compare(m.rows(response()))
        self.assertEqual(r["boot_a"]["observed_bytes"],201326592)
        self.assertEqual(r["super"]["status"],"matches_donor_size")
        self.assertFalse(alias)
    def test_unknown(self):
        self.assertTrue(all(x is None for x in m.rows(None).values()))
    def test_incomplete(self):
        with self.assertRaisesRegex(ValueError,"incomplete"): m.rows(response().split("\n",1)[1])
    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,"duplicate"): m.rows(response()+"\n"+response().splitlines()[0])
    def test_invalid_size(self):
        with self.assertRaisesRegex(ValueError,"size"): m.rows(response().replace("393216","-1",1))
    def test_alias(self):
        _,alias=m.compare(m.rows(response().replace("sda2\t","sda1\t",1)))
        self.assertTrue(alias)
    def test_mismatch(self):
        r,_=m.compare(m.rows(response().replace("393216","393215",1)))
        self.assertEqual(r["boot_a"]["status"],"differs_from_donor_size")
    def test_not_approval(self):
        values={"getprop "+v:"" for v in m.PROPS.values()}
        values.update({command:"ingres" for command in m.probe_rom.IDENTITY.values()})
        values[m.probe_rom.IDENTITY["abi"]]="arm64-v8a"
        values["getprop ro.boot.slot_suffix"]="_a"
        values["getprop ro.board.platform"]="taro"
        values[m.PARTITION_COMMAND]=response()
        r=m.collect(lambda cmd,timeout=15:values.get(cmd))
        self.assertFalse(r["release_ready"])
        self.assertIn("avb_chain_and_rollback_unverified",r["evidence"]["blockers"])
if __name__=="__main__": unittest.main()
