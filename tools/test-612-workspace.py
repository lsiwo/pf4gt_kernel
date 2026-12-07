#!/usr/bin/env python3
import importlib.util
import pathlib
import tempfile
import unittest

p = pathlib.Path(__file__).with_name("check-612-workspace.py")
spec = importlib.util.spec_from_file_location("workspace", p)
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class Tests(unittest.TestCase):
    def test_missing(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertTrue(all(not r["present"] for r in m.markers(pathlib.Path(d))))
    def test_markers(self):
        with tempfile.TemporaryDirectory() as d:
            root = pathlib.Path(d)
            for path, values in m.MARKERS.items():
                p = root / path
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("\n".join(values))
            for path in m.DIRS:
                (root / path).mkdir(parents=True, exist_ok=True)
            self.assertTrue(all(r["present"] for r in m.markers(root)))
            (root / "common/Makefile").write_text("VERSION = 5")
            self.assertFalse(m.markers(root)[0]["present"])
    def test_invalid_lock(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(ValueError):
                m.audit.inspect(pathlib.Path(d), {"projects":[{"path":"../escape","revision":"a"*40}]})

if __name__ == "__main__":
    unittest.main()
