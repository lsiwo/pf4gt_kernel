# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("recovery", Path(__file__).with_name("build-269-recovery.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Tests(unittest.TestCase):
    def test_canonical_order(self):
        self.assertEqual(m.canonical(b"CONFIG_X=y\n# CONFIG_Y is not set\n"),
                         m.canonical(b"CONFIG_Y=n\nCONFIG_X=y\n"))

    def test_mismatch(self):
        with self.assertRaises(ValueError):
            m.verify_config(b"CONFIG_X=y\n")

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            m.canonical(b"CONFIG_X=y\nCONFIG_X=n\n")

    def test_schedutil_patch(self):
        source = "before\n" + m.SUGOV_OLD + "\nafter"
        self.assertEqual(m.modify(source), "before\n" + m.SUGOV_NEW + "\nafter")

    def test_walt_patch(self):
        source = "before\n" + m.WALT_OLD + "\nafter"
        self.assertEqual(m.modify_walt(source), "before\n" + m.WALT_NEW + "\nafter")

    def test_memlat_patch(self):
        source = (
            "\tunsigned int ratio;\n"
            "\t/* loop */\n"
            "\t\tratio = hw->core_stats[i].inst_count;\n\n"
            "\t\tif (hw->core_stats[i].mem_count)\n"
            "\t\t\tratio /= hw->core_stats[i].mem_count;"
        )
        expected = (
            "\tunsigned int ratio;\n\tunsigned long inst_per_access;\n"
            "\t/* loop */\n"
            + m.MEMLAT_RATIO_NEW
        )
        self.assertEqual(m.modify_memlat(source), expected)

    def test_memlat_counter_width_model(self):
        inst_count = (1 << 32) + 100
        mem_count = 10
        old_ratio = (inst_count & 0xffffffff) // mem_count
        new_ratio = min(inst_count // mem_count, 0xffffffff)
        self.assertEqual(old_ratio, 10)
        self.assertEqual(new_ratio, 429496739)

    def test_bad_context(self):
        cases = (
            (m.modify, m.SUGOV_OLD),
            (m.modify_walt, m.WALT_OLD),
            (m.modify_memlat, m.MEMLAT_DECL_OLD),
        )
        for fn, old in cases:
            with self.assertRaises(ValueError):
                fn("")
            with self.assertRaises(ValueError):
                fn("x" + old * 2)


if __name__ == "__main__":
    unittest.main()
