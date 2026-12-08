# SPDX-License-Identifier: Apache-2.0
import copy
import importlib.util
import json
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("opp",Path(__file__).resolve().parents[1]/"compile_opp_map.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
REF=json.loads(m.audit.LOCK.read_text())
def fixture():
    groups={str(i):{"related_cpus":list(cpus),"scaling_available_frequencies":[300000,600000,1000000],
        "scaling_min_freq":[300000],"scaling_max_freq":[1000000]} for i,cpus in enumerate(m.GROUPS)}
    freq=REF["gpu_frequency_sets_hz"][0]
    payload={"identity":{"device":"ingres","abi":"arm64-v8a","rom_fingerprint":"rom","vendor_fingerprint":"vendor","kernel_release":"5.10.269"},
        "samples":[{"elapsed_ms":i*2000,"observations":{"cpu":copy.deepcopy(groups),
        "gpu":{"gpu_available_frequencies":freq[:],"min_gpuclk":[min(freq)],"max_gpuclk":[max(freq)]}}} for i in range(3)]}
    return {"schema":1,"device":"ingres","evidence":payload,"evidence_sha256":m.digest(payload)}
class Tests(unittest.TestCase):
    def setUp(self): self.r=fixture()
    def compile(self):
        self.r["evidence_sha256"]=m.digest(self.r["evidence"])
        return m.compile_map(self.r,REF)
    def sample(self,i): return self.r["evidence"]["samples"][i]["observations"]
    def test_map(self):
        r=self.compile()
        self.assertEqual(r["frequency_hz"]["little"],[300000000,600000000,1000000000])
        self.assertFalse(r["five_domain_ready"])
        self.assertFalse(r["hardware_write_allowed"])
    def test_limits_intersection(self):
        self.sample(1)["cpu"]["0"]["scaling_max_freq"]=[600000]
        self.sample(2)["cpu"]["0"]["scaling_min_freq"]=[600000]
        self.assertEqual(self.compile()["common_observed_indices"]["little"],[1])
    def test_changed_map(self):
        self.sample(1)["cpu"]["0"]["scaling_available_frequencies"]=[300000,700000,1000000]
        with self.assertRaisesRegex(ValueError,"changed"): self.compile()
    def test_wrong_cluster(self):
        self.sample(1)["cpu"]["0"]["related_cpus"]=[1,2,3,4]
        with self.assertRaises(ValueError): self.compile()
    def test_wrong_gpu(self):
        self.sample(1)["gpu"]["gpu_available_frequencies"]=[999000000]
        with self.assertRaisesRegex(ValueError,"GPU frequencies"): self.compile()
    def test_digest(self):
        self.r["evidence_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"digest"): m.compile_map(self.r,REF)
    def test_unavailable_limit(self):
        self.sample(1)["cpu"]["0"]["scaling_max_freq"]=None
        with self.assertRaisesRegex(ValueError,"limit"): self.compile()
    def test_disjoint_limits(self):
        self.sample(0)["cpu"]["0"]["scaling_max_freq"]=[300000]
        self.sample(1)["cpu"]["0"]["scaling_min_freq"]=[1000000]
        with self.assertRaisesRegex(ValueError,"common"): self.compile()
    def test_identity_changes_revision(self):
        a=self.compile()["opp_map_revision"]
        self.r["evidence"]["identity"]["kernel_release"]="different"
        self.assertNotEqual(a,self.compile()["opp_map_revision"])
if __name__=="__main__": unittest.main()
