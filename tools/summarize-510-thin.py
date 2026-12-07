#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Render a bounded Markdown summary of a ThinLTO comparison, not release approval."""
import argparse
import json
from pathlib import Path


def summarize(report):
    if report.get("lane") != "thinlto_research" or report.get("release_ready") is not False:
        raise ValueError("unexpected evidence scope")
    exports = report["exports"]
    counts = [exports[k] for k in ("baseline_count", "candidate_count", "unchanged_count")]
    removed, added, changed = (len(exports[k]) for k in ("removed", "added", "changed"))
    crc = exports["changed_field_counts"]["crc"]
    if any(type(n) is not int or n < 0 for n in (*counts, crc)):
        raise ValueError("invalid export counts")
    old, new, unchanged = counts
    if old != unchanged + removed + changed or new != unchanged + added + changed or crc > changed:
        raise ValueError("inconsistent export counts")
    passed = report["screen_passed"]
    raw = report.get("config_bytes_verified", False)
    if type(passed) is not bool or type(raw) is not bool:
        raise ValueError("invalid screen status")
    return "\n".join([
        "## Re:ABI ThinLTO research", "",
        f"- Screen: {'PASS' if passed else 'FAIL'}",
        f"- Config evidence: {'raw bytes verified' if raw else 'reported hashes only'}",
        f"- Baseline exports: {old}", f"- Candidate exports: {new}",
        f"- Unchanged: {unchanged}", f"- Removed: {removed}",
        f"- Added: {added}", f"- Changed: {changed}", f"- CRC changes: {crc}",
        "", "**Not release or flash approval. Vendor KMI and boot remain unverified.**", ""])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path)
    a = p.parse_args()
    try:
        with a.report.open("rb") as f:
            raw = f.read(32_000_001)
        if len(raw) > 32_000_000:
            raise ValueError("oversized report")
        print(summarize(json.loads(raw)))
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
        p.exit(2, "Invalid comparison summary input: " + str(exc) + "\n")


if __name__ == "__main__":
    main()
