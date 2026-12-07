#!/usr/bin/env python3
"""Source assertions and arithmetic models, not kernel runtime tests."""
from pathlib import Path
import sys

root = Path(sys.argv[1])
gpu = (root / "drivers/gpu/msm/governor_msm_adreno_tz.c").read_text()
mem = (root / "drivers/devfreq/governor_memlat.c").read_text()
assert "static unsigned int burst_max_steps;" in gpu
assert "READ_ONCE(burst_max_steps)" in gpu
assert "steps ? min_t(unsigned int, steps, level) : level" in gpu
assert "inst_per_access /= hw->core_stats[i].mem_count;" in mem
assert "ratio = min_t(unsigned long, inst_per_access, UINT_MAX);" in mem

def burst(level, steps):
    return level - (min(steps, level) if steps else level)

def ratio(inst, access):
    return min(inst // access if access else inst, 2**32-1)

for level in range(16):
    assert burst(level, 0) == 0
    for steps in (1, 2, 4, 16, 2**32-1):
        assert 0 <= burst(level, steps) <= level
        assert level - burst(level, steps) == min(level, steps)
cases = [(0, 0, 0), (100, 4, 25), (100, 0, 100),
         (2**32+100, 2**32, 1), (2**32, 1, 2**32-1),
         (2**64-1, 0, 2**32-1)]
for inst, accesses, expected in cases:
    assert ratio(inst, accesses) == expected
print("GPU model: 96 cases; memlat model: 6 cases passed.")
