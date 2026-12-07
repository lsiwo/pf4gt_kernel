#!/usr/bin/env python3
"""Decision model and source assertion, not an execution of kernel C."""
from pathlib import Path
import sys
src = (Path(sys.argv[1]) / "kernel/sched/walt/cpufreq_walt.c").read_text()
assert "wg_policy->next_freq >= wg_policy->policy->min &&" in src
assert "wg_policy->next_freq <= wg_policy->policy->max" in src
assert "waltgov_up_down_rate_limit(wg_policy, time, next_freq)" in src

def allowed(old, new, low, high, rate_limited):
    if old == new:
        return False
    return not ((old == 0 or low <= old <= high) and rate_limited)

cases = [
    (2000, 1000, 500, 1500, True, True),
    (500, 1000, 800, 2000, True, True),
    (1000, 1200, 500, 2000, True, False),
    (1200, 1000, 500, 2000, True, False),
    (1000, 1200, 500, 2000, False, True),
    (0, 1000, 500, 2000, True, False),
    (1000, 1000, 500, 2000, False, False),
]
for *inputs, expected in cases:
    assert allowed(*inputs) == expected, inputs
print("WALT decision model: 7 cases passed; C runtime untested.")
