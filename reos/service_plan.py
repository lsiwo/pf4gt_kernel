#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Re:Core service dependency and capability planner. Does not launch services."""
import argparse
from collections import deque
import json
from pathlib import Path
import sys
import capabilities

MAX_SERVICES = 512
MAX_DEPENDENCIES = 8192
STATES = {"planned", "prototype", "validated"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def plan(registry, manifest, stage="preview"):
    # Validate capability graph independently; no claims beyond declared evidence.
    assessment = capabilities.readiness(registry, stage)
    require(isinstance(manifest, dict) and type(manifest.get("schema")) is int
            and manifest["schema"] == 1 and manifest.get("platform") == assessment["platform"],
            "invalid service manifest or platform")
    known = {x["id"]: x for x in registry["capabilities"]}
    verified = set(assessment["verified"])
    records = manifest.get("services")
    require(isinstance(records, list) and 0 < len(records) <= MAX_SERVICES, "invalid service count")
    services = {}
    edges = 0
    for item in records:
        require(isinstance(item, dict), "invalid service record")
        key = item.get("id")
        require(capabilities.identifier(key) and key not in services, "invalid or duplicate service id")
        require(item.get("stage") in capabilities.STAGES and isinstance(item.get("state"), str)
                and item["state"] in STATES, "invalid service stage or state")
        for field in ("requires_services", "requires_capabilities"):
            deps = item.get(field)
            require(isinstance(deps, list) and len(deps) <= MAX_DEPENDENCIES
                    and all(capabilities.identifier(d) for d in deps)
                    and len(deps) == len(set(deps)), "invalid " + field)
            edges += len(deps)
            require(edges <= MAX_DEPENDENCIES, "too many dependencies")
        evidence = item.get("evidence")
        require(isinstance(evidence, list) and all(isinstance(e,str) and e.strip() for e in evidence)
                and (item["state"] != "validated" or bool(evidence)), "missing or invalid validation evidence")
        require(item.get("privilege") == "platform_managed", "privilege must be platform managed")
        services[key] = item
    children = {k: [] for k in services}
    pending = {}
    for key,item in services.items():
        rank = capabilities.STAGES.index(item["stage"])
        for dep in item["requires_capabilities"]:
            require(dep in known and capabilities.STAGES.index(known[dep]["stage"]) <= rank,
                    "unknown or forward capability: " + dep)
        pending[key] = len(item["requires_services"])
        for dep in item["requires_services"]:
            require(dep in services and capabilities.STAGES.index(services[dep]["stage"]) <= rank,
                    "unknown or forward service: " + dep)
            children[dep].append(key)
    queue = deque(sorted(k for k in services if pending[k] == 0))
    result = {}
    order = []
    limit = capabilities.STAGES.index(stage)
    while queue:
        key = queue.popleft()
        item = services[key]
        missing_caps = sorted(set(item["requires_capabilities"]) - verified)
        missing_services = sorted(d for d in item["requires_services"] if not result[d]["eligible"])
        eligible = (item["state"] == "validated" and not missing_caps and not missing_services
                    and capabilities.STAGES.index(item["stage"]) <= limit)
        result[key] = {"state":item["state"],"eligible":eligible,
                       "blocked_capabilities":missing_caps,"blocked_services":missing_services}
        if eligible:
            order.append(key)
        for child in sorted(children[key]):
            pending[child] -= 1
            if pending[child] == 0:
                queue.append(child)
    require(len(result) == len(services), "service dependency cycle")
    selected = {k:result[k] for k in sorted(services) if capabilities.STAGES.index(services[k]["stage"]) <= limit}
    return {"schema":1,"platform":assessment["platform"],"stage":stage,"services":selected,
            "eligible_order":order,"all_selected_eligible":bool(selected) and all(v["eligible"] for v in selected.values()),
            "release_ready":False,"scope":"Host-side declared eligibility only. No process launch, permissions, Android service or device validation."}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("registry",type=Path)
    p.add_argument("manifest",type=Path)
    p.add_argument("--stage",choices=capabilities.STAGES,default="preview")
    a = p.parse_args()
    try:
        r = plan(json.loads(a.registry.read_text()),json.loads(a.manifest.read_text()),a.stage)
    except (OSError,ValueError,TypeError,KeyError) as exc:
        p.exit(2,"Invalid service plan: "+str(exc)+"\n")
    print(json.dumps(r,indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
