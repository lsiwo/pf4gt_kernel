#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Compare selected same-build ELF dependencies against bound original partition metadata."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import audit_original_graph as original

def require(ok,msg):
    if not ok: raise ValueError(msg)

def validate_scenario(s):
    require(s["profile"] in ("qca6490","qca6750"),"unknown WLAN profile")
    nodes=s["module_sha256"]
    require(isinstance(nodes,dict) and len(nodes)<=4096,"invalid selected nodes")
    require(all(original.norm(n)==n and re.fullmatch(r"[a-f0-9]{64}",h) for n,h in nodes.items()),"invalid selected identity")
    direct=s["direct_selected_edges"]
    outside=s["providers_outside_screened_set"]
    require(set(direct)==set(outside)==set(nodes),"incomplete graph")
    for n in nodes:
        for ds in (direct[n],outside[n]):
            require(isinstance(ds,list) and len(ds)==len(set(ds)) and len(ds)<=4096
                    and all(original.norm(d)==d and d!=n for d in ds),"invalid selected edge")
        require(set(direct[n])<=nodes.keys() and not set(outside[n])&nodes.keys(),"wrong provider classification")
    original.topological(direct,direct)
    return nodes,{n:direct[n]+outside[n] for n in nodes}

def compare_partition(graph,nodes,deps,requests):
    membership=set(graph)
    closure=set(original.topological(graph,requests))
    matched=set(nodes)&membership
    rows=[]
    for n in sorted(matched):
        old=set(original.topological(graph,[n]))-{n}
        new=set(deps[n])
        rows.append({"module":n,"candidate_sha256":nodes[n],
                     "original_requested":n in requests,"original_hard_closure":n in closure,
                     "candidate_direct_in_original_closure":sorted(new&old),
                     "candidate_direct_not_in_original_closure":sorted((new&membership)-old),
                     "candidate_direct_absent_from_partition":sorted(new-membership),
                     "original_closure_not_direct_in_candidate":sorted(old-new)})
    return {"original_nodes":len(graph),"selected_present":len(matched),
            "selected_absent":sorted(set(nodes)-membership),
            "original_not_in_selected_set":sorted(membership-set(nodes)),
            "rows":rows,"cross_partition_provider_review":sorted(
                {x for r in rows for x in r["candidate_direct_absent_from_partition"]}),
            "changed_dependency_review":sorted(r["module"] for r in rows
                if r["candidate_direct_not_in_original_closure"] or r["candidate_direct_absent_from_partition"])}

def compare(files,candidate):
    original.audit(files)
    boot=original.parse_dep(files["boot_dep"],"/lib/modules/")
    dlkm=original.parse_dep(files["dlkm_dep"],"/vendor_dlkm/lib/modules/")
    require(isinstance(candidate["scenarios"],list) and
            {s["profile"] for s in candidate["scenarios"]}=={"qca6490","qca6750"}
            and len(candidate["scenarios"])==2,"two distinct WLAN scenarios required")
    scenarios=[]
    for s in candidate["scenarios"]:
        nodes,deps=validate_scenario(s)
        scenarios.append({"profile":s["profile"],"profile_passed":s["profile_passed"],
            "selected_nodes":len(nodes),
            "vendor_boot":compare_partition(boot,nodes,deps,original.requests(files["boot_load"])),
            "recovery_vendor_ramdisk":compare_partition(boot,nodes,deps,original.requests(files["recovery_load"])),
            "vendor_dlkm":compare_partition(dlkm,nodes,deps,original.requests(files["dlkm_load"]))})
    return {"schema":1,"device":"ingres","scenarios":scenarios,
            "full_partition_graph_verified":False,"build_ready":False,"release_ready":False,
            "scope":"Compare candidate direct ELF imports with original transitive hard closure. Missing direct matches are not removed dependencies. Not a partition staging plan, depmod rebuild, softdep or runtime validation."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("original_metadata",type=Path)
    p.add_argument("selected_graph",type=Path)
    a=p.parse_args()
    try:
        lock=json.loads(original.LOCK.read_text())
        files=original.read_bound(a.original_metadata,lock)
        require(original.audit(files)["observed"]==lock["observed"],"original reference counts differ")
        require(a.selected_graph.is_file() and not a.selected_graph.is_symlink() and 0<a.selected_graph.stat().st_size<=16*1024*1024,"invalid selected graph file")
        raw=a.selected_graph.read_bytes()
        result=compare(files,json.loads(raw))
        result["selected_graph_sha256"]=hashlib.sha256(raw).hexdigest()
        result["original_metadata_sha256"]=lock["files"]
        print(json.dumps(result,indent=2))
    except (OSError,ValueError,TypeError,KeyError) as e:
        p.exit(2,"Comparison refused: "+str(e)+"\n")
if __name__=="__main__": main()
