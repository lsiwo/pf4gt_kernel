# SPDX-License-Identifier: Apache-2.0
import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import compare_selected_graph as m
class Tests(unittest.TestCase):
    def scenario(self):
        return {"profile":"qca6490","profile_passed":True,
                "module_sha256":{"a":"0"*64,"b":"1"*64},
                "direct_selected_edges":{"a":["b"],"b":[]},
                "providers_outside_screened_set":{"a":["c"],"b":[]}}
    def test_graph(self):
        nodes,deps=m.validate_scenario(self.scenario())
        self.assertEqual(deps["a"],["b","c"])
        self.assertEqual(len(nodes),2)
    def test_transitive(self):
        s=self.scenario()
        nodes,deps=m.validate_scenario(s)
        r=m.compare_partition({"a":["b"],"b":["c"],"c":[]},nodes,deps,["a"])
        self.assertEqual(r["rows"][0]["candidate_direct_in_original_closure"],["b","c"])
        self.assertEqual(r["changed_dependency_review"],[])
    def test_partition_missing(self):
        nodes,deps=m.validate_scenario(self.scenario())
        r=m.compare_partition({"a":["b"],"b":[]},nodes,deps,["a"])
        self.assertEqual(r["cross_partition_provider_review"],["c"])
    def test_new_provider(self):
        nodes,deps=m.validate_scenario(self.scenario())
        r=m.compare_partition({"a":[],"b":[],"c":[]},nodes,deps,["a"])
        self.assertEqual(r["rows"][0]["candidate_direct_not_in_original_closure"],["b","c"])
    def test_misclassified(self):
        s=self.scenario()
        s["providers_outside_screened_set"]["a"]=["b"]
        with self.assertRaisesRegex(ValueError,"classification"): m.validate_scenario(s)
    def test_cycle(self):
        s=self.scenario()
        s["direct_selected_edges"]["b"]=["a"]
        with self.assertRaisesRegex(ValueError,"cycle"): m.validate_scenario(s)
    def test_hash(self):
        s=self.scenario()
        s["module_sha256"]["a"]="bad"
        with self.assertRaisesRegex(ValueError,"identity"): m.validate_scenario(s)
    def test_original_lock_hash_format(self):
        import json,re
        lock=json.loads(m.original.LOCK.read_text())
        self.assertTrue(all(re.fullmatch(r"[a-f0-9]{64}",v) for v in lock["files"].values()))
if __name__=="__main__": unittest.main()
