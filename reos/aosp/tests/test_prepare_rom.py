# SPDX-License-Identifier: Apache-2.0
import sys
import unittest
from pathlib import Path
import tempfile
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import prepare_rom as m
class Tests(unittest.TestCase):
    def test_host(self):
        m.host_requirements(400_000_000_000,64_000_000_000,"Linux","x86_64")
        for free,ram,os,arch in [(30_000_000_000,64_000_000_000,"Linux","x86_64"),(400_000_000_000,5_800_000_000,"Linux","x86_64"),(400_000_000_000,64_000_000_000,"Windows","x86_64"),(400_000_000_000,64_000_000_000,"Linux","aarch64")]:
            with self.assertRaises(ValueError): m.host_requirements(free,ram,os,arch)
    def test_exclusive(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/"evidence"
            m.write_new(p,b"original")
            with self.assertRaises(FileExistsError): m.write_new(p,b"replacement")
            self.assertEqual(p.read_bytes(),b"original")
    def test_nonempty_workspace(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            (p/"existing").touch()
            with patch.object(m,"run") as run:
                with self.assertRaisesRegex(ValueError,"empty"): m.prepare(p,p/"assist.zip",False,8)
                run.assert_not_called()
    def test_no_build_without_preparation(self):
        with tempfile.TemporaryDirectory() as d:
            with patch.object(m,"run") as run:
                with self.assertRaises(FileNotFoundError): m.build(Path(d),8,True)
                run.assert_not_called()
if __name__=="__main__": unittest.main()
