# SPDX-License-Identifier: Apache-2.0
import importlib.util
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("dt",Path(__file__).resolve().parents[1]/"audit_dt_identity.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
class Tests(unittest.TestCase):
    def test_exact(self): self.assertEqual(m.compare(m.LOCK),[])
    def test_wrong_board(self): self.assertEqual(m.compare(dict(m.LOCK,board_id=[1,0])),["board_id"])
    def test_wrong_model(self): self.assertEqual(m.compare(dict(m.LOCK,model="other")),["model"])
    def test_missing(self): self.assertEqual(m.compare({}),["model","compatible","msm_id","board_id","miboard_id"])
if __name__=="__main__": unittest.main()
