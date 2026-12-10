# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("recovery", Path(__file__).with_name("build-269-recovery.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def schedutil_busy_guard(is_busy, next_freq, previous_freq, need_freq_update):
    if is_busy and next_freq < previous_freq and not need_freq_update:
        return previous_freq
    return next_freq


U32_MAX = (1 << 32) - 1


def memlat_ratio(inst_count, mem_count):
    value = inst_count
    if mem_count:
        value //= mem_count
    return min(value, U32_MAX)


def walt_rate_limited(previous, requested, policy_min, policy_max,
                      elapsed_ns, up_delay_ns, down_delay_ns):
    if previous == requested:
        return False
    previous_is_in_bounds = policy_min <= previous <= policy_max
    if previous != 0 and not previous_is_in_bounds:
        return False
    if requested > previous and elapsed_ns < up_delay_ns:
        return True
    if requested < previous and elapsed_ns < down_delay_ns:
        return True
    return False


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

    def test_schedutil_preserves_busy_downscale_guard_except_limit_updates(self):
        self.assertEqual(schedutil_busy_guard(True, 900000, 1200000, False), 1200000)
        self.assertEqual(schedutil_busy_guard(True, 900000, 1200000, True), 900000)
        self.assertEqual(schedutil_busy_guard(False, 900000, 1200000, False), 900000)
        self.assertEqual(schedutil_busy_guard(True, 1500000, 1200000, False), 1500000)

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
        old_ratio = (inst_count & U32_MAX) // mem_count
        new_ratio = memlat_ratio(inst_count, mem_count)
        self.assertEqual(old_ratio, 10)
        self.assertEqual(new_ratio, 429496739)

    def test_memlat_ratio_boundaries_and_zero_denominator(self):
        cases = (
            (0, 0, 0),
            (U32_MAX, 0, U32_MAX),
            (U32_MAX + 1, 0, U32_MAX),
            (U32_MAX + 1, 1, U32_MAX),
            ((1 << 32) + 100, 10, 429496739),
            (100, 10, 10),
            (100, 1000, 0),
        )
        for inst_count, mem_count, expected in cases:
            with self.subTest(inst_count=inst_count, mem_count=mem_count):
                self.assertEqual(memlat_ratio(inst_count, mem_count), expected)

    def test_walt_rate_limit_preserved_for_valid_previous_frequency(self):
        self.assertTrue(walt_rate_limited(1200000, 1500000, 500000, 2000000,
                                          1000, 5000, 5000))
        self.assertTrue(walt_rate_limited(1500000, 1200000, 500000, 2000000,
                                          1000, 5000, 5000))
        self.assertFalse(walt_rate_limited(1200000, 1500000, 500000, 2000000,
                                           6000, 5000, 5000))

    def test_walt_bypasses_rate_limit_for_stale_out_of_bounds_value(self):
        self.assertFalse(walt_rate_limited(2200000, 1500000, 500000, 2000000,
                                           1000, 5000, 5000))
        self.assertFalse(walt_rate_limited(300000, 1500000, 500000, 2000000,
                                           1000, 5000, 5000))

    def test_walt_policy_boundaries_and_initial_zero(self):
        self.assertTrue(walt_rate_limited(500000, 800000, 500000, 2000000,
                                          1000, 5000, 5000))
        self.assertTrue(walt_rate_limited(2000000, 1500000, 500000, 2000000,
                                          1000, 5000, 5000))
        self.assertTrue(walt_rate_limited(0, 800000, 500000, 2000000,
                                          1000, 5000, 5000))
        self.assertFalse(walt_rate_limited(1200000, 1200000, 500000, 2000000,
                                           1000, 5000, 5000))

    def test_lmh_opp_reference_patch(self):
        source = "\n".join((
            m.LMH_DECL_OLD,
            m.LMH_GET_OLD,
            m.LMH_NOTIFY_OLD,
        ))
        result = m.modify_lmh(source)
        self.assertIn(m.LMH_DECL_NEW, result)
        self.assertIn(m.LMH_GET_NEW, result)
        self.assertIn(m.LMH_NOTIFY_NEW, result)
        self.assertEqual(result.count("dev_pm_opp_put(opp);"), 2)
        self.assertEqual(result.count("dev_pm_opp_put(opp_entry);"), 1)
        self.assertEqual(result.count("if (!IS_ERR(opp))"), 2)
        self.assertEqual(result.count("if (!IS_ERR(opp_entry))"), 1)

    def test_paired_comparator_matches_exact_four_file_candidate(self):
        root = Path(__file__).resolve().parent
        comparator = (root / "compare-269-recovery.py").read_text()
        fixture = (root / "test-compare-269-recovery.py").read_text()
        expected = (
            "diff --git a/drivers/devfreq/governor_memlat.c b/drivers/devfreq/governor_memlat.c",
            "diff --git a/drivers/thermal/qcom/msm_lmh_dcvs.c b/drivers/thermal/qcom/msm_lmh_dcvs.c",
            "diff --git a/kernel/sched/cpufreq_schedutil.c b/kernel/sched/cpufreq_schedutil.c",
            "diff --git a/kernel/sched/walt/cpufreq_walt.c b/kernel/sched/walt/cpufreq_walt.c",
        )
        for path in expected:
            self.assertEqual(comparator.count('"' + path + '"'), 1)
            self.assertEqual(fixture.count('b"' + path + r'\n"'), 1)

    def test_bad_context(self):
        cases = (
            (m.modify, m.SUGOV_OLD),
            (m.modify_walt, m.WALT_OLD),
            (m.modify_memlat, m.MEMLAT_DECL_OLD),
            (m.modify_lmh, m.LMH_DECL_OLD),
        )
        for fn, old in cases:
            with self.assertRaises(ValueError):
                fn("")
            with self.assertRaises(ValueError):
                fn("x" + old * 2)


if __name__ == "__main__":
    unittest.main()
