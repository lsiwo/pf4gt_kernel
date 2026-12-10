#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Host-only reference model for the proposed 5.10 LMH pressure adapter.

This tests arithmetic and boundary decisions only. It does not execute kernel C,
read device registers, validate a device tree, or prove hardware behaviour.
"""
import unittest


def normalize_opp_frequency(raw_hz, opp_frequencies_hz):
    """Model floor lookup, ceil fallback on below-minimum, and raw fallback."""
    if raw_hz < 0:
        raise ValueError("raw frequency must be non-negative")
    opps = sorted(set(opp_frequencies_hz))
    if any(freq <= 0 for freq in opps):
        raise ValueError("OPP frequencies must be positive")
    floor = [freq for freq in opps if freq <= raw_hz]
    if floor:
        return max(floor), "floor"
    if opps:
        return min(opps), "ceil"
    return raw_hz, "raw"


def highest_non_boost_frequency(table):
    """Mirror the vendor LUT walk: stop at the first boost-flagged entry."""
    last_non_boost = 0
    for frequency_khz, is_boost in table:
        if frequency_khz <= 0:
            raise ValueError("frequency-table entries must be positive")
        if is_boost:
            break
        last_non_boost = frequency_khz
    return last_non_boost


def thermal_pressure_capacity(capped_khz, requested_khz,
                              last_non_boost_khz, max_freq_khz,
                              max_capacity):
    """Return the 5.10 arch_set_thermal_pressure() capacity-loss value."""
    if capped_khz < 0 or max_capacity <= 0:
        raise ValueError("invalid capped frequency or CPU capacity")
    # A missing/unregistered policy must not leave stale thermal pressure.
    if max_freq_khz <= 0:
        return 0
    # Match the newer Qualcomm policy: requested-frequency and core-count
    # boost limits are not reported as thermal capacity loss.
    if requested_khz is not None and requested_khz > 0:
        if capped_khz >= requested_khz:
            return 0
    if last_non_boost_khz > 0 and capped_khz >= last_non_boost_khz:
        return 0
    capacity = capped_khz * max_capacity // max_freq_khz
    return max(0, max_capacity - capacity)


class TestLmhThermalPressureModel(unittest.TestCase):
    def setUp(self):
        self.opps = [1_000_000_000, 1_500_000_000, 1_800_000_000]

    def test_exact_opp(self):
        self.assertEqual(normalize_opp_frequency(1_500_000_000, self.opps),
                         (1_500_000_000, "floor"))

    def test_between_opps_uses_floor(self):
        self.assertEqual(normalize_opp_frequency(1_550_000_000, self.opps),
                         (1_500_000_000, "floor"))

    def test_below_minimum_uses_ceil_fallback(self):
        self.assertEqual(normalize_opp_frequency(900_000_000, self.opps),
                         (1_000_000_000, "ceil"))

    def test_above_maximum_uses_highest_floor(self):
        self.assertEqual(normalize_opp_frequency(2_100_000_000, self.opps),
                         (1_800_000_000, "floor"))

    def test_missing_opp_table_preserves_raw_reading(self):
        self.assertEqual(normalize_opp_frequency(1_550_000_000, []),
                         (1_550_000_000, "raw"))

    def test_highest_non_boost_boundary(self):
        table = [(1_400_000, False), (1_800_000, False),
                 (2_400_000, True), (2_600_000, True)]
        self.assertEqual(highest_non_boost_frequency(table), 1_800_000)

    def test_no_boost_entries_uses_last_valid_row(self):
        self.assertEqual(highest_non_boost_frequency(
            [(1_400_000, False), (1_800_000, False)]), 1_800_000)

    def test_boost_at_first_row_disables_special_case(self):
        self.assertEqual(highest_non_boost_frequency(
            [(2_400_000, True), (2_600_000, True)]), 0)

    def test_normal_thermal_limit_reduces_capacity(self):
        self.assertEqual(thermal_pressure_capacity(
            1_400_000, 2_400_000, 1_800_000, 2_800_000, 1024), 512)

    def test_exact_non_boost_boundary_clears_pressure(self):
        self.assertEqual(thermal_pressure_capacity(
            1_800_000, 2_400_000, 1_800_000, 2_800_000, 1024), 0)

    def test_just_below_non_boost_boundary_keeps_pressure(self):
        self.assertGreater(thermal_pressure_capacity(
            1_799_000, 2_400_000, 1_800_000, 2_800_000, 1024), 0)

    def test_requested_frequency_boundary_clears_pressure(self):
        self.assertEqual(thermal_pressure_capacity(
            2_400_000, 2_400_000, 1_800_000, 2_800_000, 1024), 0)

    def test_boost_boundary_is_not_thermal_pressure(self):
        self.assertEqual(thermal_pressure_capacity(
            2_000_000, 2_600_000, 1_800_000, 2_800_000, 1024), 0)

    def test_missing_boost_boundary_preserves_ordinary_scaling(self):
        self.assertGreater(thermal_pressure_capacity(
            1_400_000, 2_400_000, 0, 2_800_000, 1024), 0)

    def test_missing_policy_clears_stale_pressure(self):
        self.assertEqual(thermal_pressure_capacity(
            1_400_000, None, 1_800_000, 0, 1024), 0)

    def test_over_maximum_frequency_never_creates_negative_pressure(self):
        self.assertEqual(thermal_pressure_capacity(
            3_000_000, None, 0, 2_800_000, 1024), 0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
