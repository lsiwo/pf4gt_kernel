# SPDX-License-Identifier: Apache-2.0
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import audit_original_graph as m
class Tests(unittest.TestCase):
    def test_order(self):
        g=m.parse_dep(b"/lib/modules/a.ko: /lib/modules/b-c.ko\n/lib/modules/b-c.ko:\n","/lib/modules/")
        self.assertEqual(m.topological(g,["a","a"]),["b_c","a"])
    def test_unresolved(self):
        with self.assertRaisesRegex(ValueError,"unresolved hard"): m.parse_dep(b"/lib/modules/a.ko: /lib/modules/b.ko\n","/lib/modules/")
    def test_cycle(self):
        with self.assertRaisesRegex(ValueError,"cycle"): m.topological({"a":["b"],"b":["a"]},["a"])
    def test_duplicate_identity(self):
        with self.assertRaisesRegex(ValueError,"duplicate module"): m.parse_dep(b"/lib/modules/a-b.ko:\n/lib/modules/a_b.ko:\n","/lib/modules/")
    def test_path(self):
        with self.assertRaisesRegex(ValueError,"invalid module"): m.parse_dep(b"/lib/modules/../a.ko:\n","/lib/modules/")
    def test_softdep(self):
        r=m.softdeps(b"softdep a pre: b post: c\nsoftdep a pre: d\n",{"a":[],"b":[]})
        self.assertEqual(r["duplicate_owner_records"],{"a":2})
        self.assertEqual(len(r["unresolved_targets"]),2)
    def test_blocklist(self):
        _,r=m.audit_partition(b"/lib/modules/a-b.ko:\n",b"a-b\na-b\n",b"softdep a_b pre: x\n",b"blocklist a_b\n","/lib/modules/")
        self.assertEqual(r["hard_closure"],1)
        self.assertEqual(r["explicit_blocklist_overlap"],["a_b"])
    def test_missing_request(self):
        with self.assertRaisesRegex(ValueError,"unresolved load"): m.topological({"a":[]},["b"])
if __name__=="__main__": unittest.main()
