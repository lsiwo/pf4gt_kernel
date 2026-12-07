#!/usr/bin/env python3
"""Host-only capability dependency validation; never grants device permissions."""
import argparse
import json
from pathlib import Path
import re

STAGES = ("foundation", "preview", "expansion")
STATES = {"planned", "research", "verified", "unsupported"}

def readiness(doc, stage):
    if (doc.get("schema") != 1 or doc.get("platform") != "ingres"
            or doc.get("architecture") != "arm64" or stage not in STAGES):
        raise ValueError("invalid platform, schema or stage")
    nodes = {}
    for item in doc["capabilities"]:
        key = item["id"]
        if not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_.-]*", key) or key in nodes:
            raise ValueError("invalid or duplicate capability")
        if item["stage"] not in STAGES or item["state"] not in STATES:
            raise ValueError("invalid stage or state")
        req = item["requires"]
        if not isinstance(req, list) or not all(isinstance(x, str) for x in req) or len(req) != len(set(req)):
            raise ValueError("invalid dependencies")
        evidence = item["evidence"]
        if not isinstance(evidence, list) or not all(isinstance(x, str) and x.strip() for x in evidence):
            raise ValueError("invalid evidence")
        if item["state"] == "verified" and not evidence:
            raise ValueError("verified requires evidence reference")
        nodes[key] = item
    if not nodes:
        raise ValueError("empty capability registry")
    visiting, done = set(), {}
    def check(key):
        if key in visiting:
            raise ValueError("dependency cycle")
        if key in done:
            return done[key]
        visiting.add(key)
        node = nodes[key]
        for dep in node["requires"]:
            if dep not in nodes or STAGES.index(nodes[dep]["stage"]) > STAGES.index(node["stage"]):
                raise ValueError("unknown or forward-stage dependency")
        blockers = [d for d in node["requires"] if not check(d)]
        ready = node["state"] == "verified" and not blockers
        if node["state"] == "verified" and blockers:
            raise ValueError("verified capability depends on unverified capability")
        visiting.remove(key)
        done[key] = ready
        return ready
    for key in nodes:
        check(key)
    selected = [k for k, v in nodes.items() if STAGES.index(v["stage"]) <= STAGES.index(stage)]
    blocked = [k for k in selected if not done[k]]
    return {"platform": doc["platform"], "stage": stage, "ready": bool(selected) and not blocked,
            "blocked": blocked, "verified": [k for k in selected if done[k]],
            "scope": "declared capability readiness only; evidence references are not independently validated"}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("--stage", choices=STAGES, default="preview")
    p.add_argument("--validate-only", action="store_true")
    a = p.parse_args()
    result = readiness(json.loads(a.manifest.read_text()), a.stage)
    print(json.dumps(result, indent=2))
    return 0 if a.validate_only or result["ready"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
