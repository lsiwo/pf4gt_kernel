# SPDX-License-Identifier: GPL-2.0-only
import copy
import json
from pathlib import Path
import sys
import unittest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import service_plan as m


class Tests(unittest.TestCase):
    def setUp(self):
        self.registry=json.loads((ROOT/"platforms/ingres.json").read_text())
        self.services=json.loads((ROOT/"services/ingres.json").read_text())

    def plan(self,stage="preview"):
        return m.plan(self.registry,self.services,stage)

    def verify_fixture(self):
        for item in self.registry["capabilities"]:
            item.update(state="verified",evidence=["synthetic"])
        for item in self.services["services"]:
            item.update(state="validated",evidence=["synthetic"])

    def test_initial_blocks_every_service(self):
        r=self.plan()
        self.assertEqual(r["eligible_order"],[])
        self.assertIn("kernel.boot",r["services"]["recore.health"]["blocked_capabilities"])
        self.assertFalse(r["release_ready"])

    def test_dependency_order(self):
        self.verify_fixture()
        r=self.plan()
        self.assertTrue(r["all_selected_eligible"])
        self.assertLess(r["eligible_order"].index("recore.health"),r["eligible_order"].index("reshell.launcher"))
        self.assertNotIn("readapt.telemetry",r["eligible_order"])
        self.assertFalse(r["release_ready"])

    def test_transitive_block(self):
        self.verify_fixture()
        self.services["services"][0].update(state="planned",evidence=[])
        self.assertEqual(self.plan()["eligible_order"],[])

    def test_cycle(self):
        self.services["services"][1]["requires_services"]=["recore.lifecycle"]
        with self.assertRaisesRegex(ValueError,"cycle"):
            self.plan()

    def test_unknown_capability(self):
        self.services["services"][0]["requires_capabilities"]=["missing"]
        with self.assertRaisesRegex(ValueError,"unknown"):
            self.plan()

    def test_forward_dependency(self):
        self.services["services"][0]["requires_services"]=["reshell.launcher"]
        with self.assertRaisesRegex(ValueError,"forward"):
            self.plan()

    def test_duplicate(self):
        self.services["services"].append(copy.deepcopy(self.services["services"][0]))
        with self.assertRaisesRegex(ValueError,"duplicate"):
            self.plan()

    def test_no_validation_evidence(self):
        self.services["services"][0]["state"]="validated"
        with self.assertRaisesRegex(ValueError,"evidence"):
            self.plan()

    def test_no_privilege_bypass(self):
        self.services["services"][0]["privilege"]="root"
        with self.assertRaisesRegex(ValueError,"privilege"):
            self.plan()

    def test_wrong_platform(self):
        self.services["platform"]="other"
        with self.assertRaisesRegex(ValueError,"platform"):
            self.plan()

if __name__=="__main__":
    unittest.main()
