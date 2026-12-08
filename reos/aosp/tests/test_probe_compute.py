# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("compute",Path(__file__).resolve().parents[1]/"probe_compute.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
class Tests(unittest.TestCase):
    def setUp(self):
        self.lock=json.loads(m.LOCK.read_text())
        self.raw="\n".join(p+"\treadable" for p in m.paths(self.lock))
    def test_inventory(self): self.assertEqual(len(m.parse(self.raw,self.lock)),11)
    def test_missing(self):
        with self.assertRaisesRegex(ValueError,"incomplete"): m.parse(self.raw.rsplit("\n",1)[0],self.lock)
    def test_duplicate(self):
        with self.assertRaisesRegex(ValueError,"record"): m.parse(self.raw+"\n"+self.raw.splitlines()[0],self.lock)
    def test_shell_metacharacter(self):
        self.lock["gpu"][0]="/vendor/lib64/a;id"
        with self.assertRaisesRegex(ValueError,"path"): m.command(self.lock)
    def test_features(self):
        self.assertEqual(m.features("feature:android.hardware.camera\nfeature:android.hardware.vulkan.version=4198400")["vulkan_declarations"],["android.hardware.vulkan.version=4198400"])
    def test_cpu_fallback(self):
        values={v:"ingres" for v in m.rom.IDENTITY.values()}
        values[m.rom.IDENTITY["abi"]]="arm64-v8a"
        values[m.command(self.lock)]=self.raw
        values["pm list features"]="feature:android.hardware.vulkan.version=4198400"
        r=m.collect(lambda cmd,timeout=15:values.get(cmd),self.lock)
        self.assertEqual(r["backend"]["selected"],"cpu")
        self.assertFalse(r["accelerator_dispatch_allowed"])
if __name__=="__main__": unittest.main()
