#!/usr/bin/env python3
"""Static sanity checks; not a runtime or compiler test."""
import pathlib
import sys
p = pathlib.Path(sys.argv[1]) / "kernel/sched/cpufreq_schedutil.c"
src = p.read_text()
checks = [
    "tunables->iowait_boost_cap = SCHED_CAPACITY_SCALE;",
    "cap > SCHED_CAPACITY_SCALE",
    "WRITE_ONCE(tunables->iowait_boost_cap, cap);",
    "READ_ONCE(sg_cpu->sg_policy->tunables->iowait_boost_cap)",
    "next_f < sg_policy->next_freq &&\n\t    !sg_policy->need_freq_update",
]
for text in checks:
    if text not in src:
        raise SystemExit("Missing required code: " + text)
print("Static scheduler checks passed; no compile or runtime claim.")
