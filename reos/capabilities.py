#!/usr/bin/env python3
"""Host-only capability dependency validation; never grants device permissions."""
import argparse
from collections import deque
import json
from pathlib import Path
import re

STAGES = ("foundation", "preview", "expansion")
STATES = {"planned", "research", "verified", "unsupported"}
MAX_NODES = 4096
MAX_EDGES = 65536
IDENTIFIER = re.compile(r"[a-z][a-z0-9_.-]{0,127}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def identifier(value):
    return isinstance(value, str) and IDENTIFIER.fullmatch(value) is not None


def readiness(doc, stage):
    require(isinstance(doc, dict) and type(doc.get("schema")) is int
            and doc["schema"] == 1 and identifier(doc.get("platform"))
            and identifier(doc.get("architecture")) and stage in STAGES,
            "invalid platform, schema or stage")
    items = doc.get("capabilities")
    require(isinstance(items, list) and 0 < len(items) <= MAX_NODES,
            "invalid capability registry size")
    nodes = {}
    edges = 0
    for item in items:
        require(isinstance(item, dict), "invalid capability record")
        key = item.get("id")
        require(identifier(key) and key not in nodes, "invalid or duplicate capability")
        require(item.get("stage") in STAGES and isinstance(item.get("state"), str)
                and item["state"] in STATES, "invalid stage or state")
        req = item.get("requires")
        require(isinstance(req, list) and len(req) <= MAX_NODES
                and all(identifier(x) for x in req) and len(req) == len(set(req)),
                "invalid dependencies")
        edges += len(req)
        require(edges <= MAX_EDGES, "too many dependency edges")
        evidence = item.get("evidence")
        require(isinstance(evidence, list) and all(isinstance(x, str) and x.strip() for x in evidence),
                "invalid evidence")
        require(item["state"] != "verified" or bool(evidence), "verified requires evidence reference")
        nodes[key] = item
    dependents = {k: [] for k in nodes}
    remaining = {}
    for key, node in nodes.items():
        remaining[key] = len(node["requires"])
        for dep in node["requires"]:
            require(dep in nodes and STAGES.index(nodes[dep]["stage"]) <= STAGES.index(node["stage"]),
                    "unknown or forward-stage dependency")
            dependents[dep].append(key)
    queue = deque(k for k in nodes if remaining[k] == 0)
    done = {}
    diagnostics = {}
    while queue:
        key = queue.popleft()
        node = nodes[key]
        blockers = [d for d in node["requires"] if not done[d]]
        ready = node["state"] == "verified" and not blockers
        require(node["state"] != "verified" or not blockers,
                "verified capability depends on unverified capability")
        done[key] = ready
        diagnostics[key] = {"state": node["state"], "blocked_dependencies": blockers}
        for child in dependents[key]:
            remaining[child] -= 1
            if remaining[child] == 0:
                queue.append(child)
    require(len(done) == len(nodes), "dependency cycle")
    selected = [k for k, v in nodes.items() if STAGES.index(v["stage"]) <= STAGES.index(stage)]
    blocked = [k for k in selected if not done[k]]
    return {"platform": doc["platform"], "stage": stage, "ready": bool(selected) and not blocked,
            "blocked": blocked, "verified": [k for k in selected if done[k]],
            "blocker_details": {k: diagnostics[k] for k in blocked},
            "scope": "declared capability readiness only; evidence references are not independently validated"}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("manifest", type=Path)
    p.add_argument("--stage", choices=STAGES, default="preview")
    p.add_argument("--validate-only", action="store_true")
    a = p.parse_args()
    try:
        result = readiness(json.loads(a.manifest.read_text()), a.stage)
    except (OSError, ValueError, RecursionError) as exc:
        p.exit(2, "Invalid capability registry: " + str(exc) + "\n")
    print(json.dumps(result, indent=2))
    return 0 if a.validate_only or result["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
