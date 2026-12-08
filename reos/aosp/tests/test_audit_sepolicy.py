# SPDX-License-Identifier: Apache-2.0
import sys
from pathlib import Path
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import audit_sepolicy as m
class Tests(unittest.TestCase):
    def test_tokens(self):
        self.assertEqual(m.tokens(" a   b # comment\n\n c"),"a b c")
    def test_missing(self):
        with self.assertRaisesRegex(ValueError,"missing source contract"): m.has("allow a b;", "allow c d;")
    def test_comment_not_contract(self):
        with self.assertRaises(ValueError): m.has("# allow a b;", "allow a b;")
    def test_macro_missing(self):
        with self.assertRaises(ValueError): m.inspect({},"")
    def test_lock_count(self):
        import json
        self.assertEqual(len(json.loads(m.LOCK.read_text())["ingres_files"]),19)
if __name__=="__main__": unittest.main()
