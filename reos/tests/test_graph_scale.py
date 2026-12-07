# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("registry", Path(__file__).resolve().parents[1] / "capabilities.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def graph(count=3):
    return {"schema": 1, "platform": "synthetic", "architecture": "riscv64",
            "capabilities": [{"id": f"node{i}", "stage": "foundation", "state": "research",
                              "requires": [f"node{i-1}"] if i else [], "evidence": []}
                             for i in reversed(range(count))]}


class Tests(unittest.TestCase):
    def test_long_reverse_chain(self):
        result = m.readiness(graph(2048), "foundation")
        self.assertEqual(len(result["blocked"]), 2048)
        self.assertEqual(result["blocker_details"]["node2047"]["blocked_dependencies"], ["node2046"])
        self.assertFalse(result["ready"])

    def test_cycle(self):
        doc = graph(2048)
        doc["capabilities"][-1]["requires"] = ["node2047"]
        with self.assertRaisesRegex(ValueError, "cycle"):
            m.readiness(doc, "foundation")

    def test_verified_chain(self):
        doc = graph(2048)
        for node in doc["capabilities"]:
            node.update(state="verified", evidence=["synthetic fixture only"])
        self.assertTrue(m.readiness(doc, "foundation")["ready"])

    def test_verified_with_blocker(self):
        doc = graph()
        doc["capabilities"][0].update(state="verified", evidence=["synthetic"])
        with self.assertRaisesRegex(ValueError, "unverified"):
            m.readiness(doc, "foundation")

    def test_bad_shape(self):
        for doc in (None, [], {"schema": True}, {**graph(), "capabilities": {}},
                    {**graph(), "capabilities": [None]}):
            with self.subTest(doc=doc), self.assertRaises(ValueError):
                m.readiness(doc, "foundation")

    def test_node_limit(self):
        with self.assertRaisesRegex(ValueError, "size"):
            m.readiness(graph(m.MAX_NODES + 1), "foundation")

    def test_dependency_types(self):
        doc = graph()
        doc["capabilities"][0]["requires"] = [[]]
        with self.assertRaises(ValueError):
            m.readiness(doc, "foundation")

    def test_empty_stage(self):
        doc = graph(1)
        doc["capabilities"][0]["stage"] = "preview"
        self.assertFalse(m.readiness(doc, "foundation")["ready"])


if __name__ == "__main__":
    unittest.main()
