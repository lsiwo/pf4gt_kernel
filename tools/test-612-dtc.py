# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("adapter", Path(__file__).with_name("prepare-612-dtc.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

GEN = '''
genrule(
    name = "dtc_lexer_srcs",
    outs = ["dtc-lexer.lex.c"],
    cmd = "export PATH= ; $(execpath @kleaf//build/kernel/kleaf/bootstrap_hermetic_tools:flex) -o $@ $<",
    tools = ["@kleaf//build/kernel/kleaf/bootstrap_hermetic_tools:flex"],
)
genrule(
    name = "dtc_parser_srcs",
    outs = ["dtc-parser.c", "dtc-parser.h"],
    cmd = "export PATH= ; $(execpath @kleaf//build/kernel/kleaf/bootstrap_hermetic_tools:bison) -d -o $(location dtc-parser.c) $(location dtc-parser.y)",
    tools = [
        "@kleaf//build/kernel/kleaf/bootstrap_hermetic_tools:bison",
    ],
)
genrule(
    name = "version_gen_header",
    outs = ["version_gen.h"],
    cmd = """
        export PATH=
        $(execpath @kleaf//build/kernel/kleaf/bootstrap_hermetic_tools:sed) -n input
        $(execpath @kleaf//build/kernel/kleaf/bootstrap_hermetic_tools:sed) -f input > $@
    """,
    tools = ["@kleaf//build/kernel/kleaf/bootstrap_hermetic_tools:sed"],
)
'''

BUILD = '\n'.join('cc_binary(\n    name = "' + n + '",\n    visibility = [\n        "@kleaf//build/kernel:__subpackages__",\n    ],\n)\n' for n in m.TARGETS) + GEN
MODULE = 'new_kleaf_local_repository = use_repo_rule(\n)\n'

class Tests(unittest.TestCase):
    def test_build(self):
        result = m.adapt_build(BUILD)
        self.assertIn('name = "dtc_gen"', result)
        self.assertIn('name = "fdtoverlaymerge"', result)
        self.assertEqual(result.count('visibility = ["//visibility:public"]'), 8)
        self.assertIn('"version_gen.h"', result)
        self.assertNotIn("version_non_gen.h", result)
        self.assertEqual(result.count("hermetic_genrule("), 3)
        self.assertNotIn("bootstrap_hermetic_tools", result)
        self.assertNotIn("export PATH=", result)
        self.assertIn("bison -d", result)
        self.assertIn("sed -f input", result)
    def test_unexpected_generator(self):
        with self.assertRaises(ValueError):
            m.adapt_build(BUILD.replace("bootstrap_hermetic_tools:flex) -o", "bootstrap_hermetic_tools:unknown) -o"))
    def test_reject_changed(self):
        with self.assertRaises(ValueError):
            m.adapt_build(BUILD.replace('name = "dtc"', 'name = "unknown"'))
        with self.assertRaises(ValueError):
            m.adapt_module(MODULE + 'name = "dtc"')
    def test_stage_switch_restore(self):
        with tempfile.TemporaryDirectory() as d, patch.object(m, "verify"):
            root = Path(d)
            donor = root / m.DTC
            donor.mkdir(parents=True)
            for name in ("fdtoverlaymerge.c", "version_gen.h.in", "METADATA",
                         "METADATA_version.sed", "dtc-lexer.l", "dtc-parser.y", *m.EXPORTS):
                f = donor / name
                f.parent.mkdir(parents=True, exist_ok=True)
                f.touch()
            (donor / "BUILD.bazel").write_text(BUILD)
            original = root / m.ORIGINAL
            original.parent.mkdir(parents=True)
            original.write_text(MODULE)
            module = root / "MODULE.bazel"
            module.symlink_to(original)
            m.stage(root)
            self.assertEqual(module.resolve(), original)
            m.switch(root)
            self.assertEqual(module.resolve(), root / m.STAGE / "MODULE.bazel")
            m.switch(root, restore=True)
            self.assertEqual(module.resolve(), original)
            self.assertEqual(original.read_text(), MODULE)
            self.assertEqual((donor / "BUILD.bazel").read_text(), BUILD)
            with self.assertRaises(ValueError):
                m.stage(root)

if __name__ == "__main__":
    unittest.main()
