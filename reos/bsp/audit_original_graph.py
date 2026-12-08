#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Audit original Android depmod text without loading modules or changing policy."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re
ROOT=Path(__file__).resolve().parent
LOCK=ROOT/"original-load-graph.lock.json"
MAX=2*1024*1024
NAME=re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
def require(ok,msg):
    if not ok: raise ValueError(msg)
def lines(raw):
    require(0<len(raw)<=MAX,"invalid metadata size")
    return [s for l in raw.decode("utf-8").splitlines() if (s:=l.split("#",1)[0].strip())]
def norm(s):
    require(NAME.fullmatch(s),"invalid module name")
    return s.removesuffix(".ko").replace("-","_")
def path_name(s,prefix):
    require(s.startswith(prefix) and s.endswith(".ko"),"invalid module path")
    name=s[len(prefix):]
    return norm(name)
def parse_dep(raw,prefix):
    graph={}
    for l in lines(raw):
        p,sep,tail=l.partition(":")
        require(bool(sep),"missing dependency separator")
        name=path_name(p,prefix)
        require(name not in graph,"duplicate module identity")
        deps=[path_name(x,prefix) for x in tail.split()]
        require(len(deps)==len(set(deps)),"duplicate dependency")
        graph[name]=deps
        require(len(graph)<=4096,"too many modules")
    require(bool(graph),"empty graph")
    require(all(x in graph for a in graph.values() for x in a),"unresolved hard dependency")
    return graph
def topological(graph,roots):
    # Iterative DFS to avoid recursion depth failures; retain declared dependency order.
    done=set()
    active=set()
    order=[]
    for root in roots:
        require(root in graph,"unresolved load request")
        stack=[(root,False)]
        while stack:
            name,exit_node=stack.pop()
            if exit_node:
                active.remove(name)
                done.add(name)
                order.append(name)
            elif name not in done:
                require(name not in active,"hard dependency cycle")
                active.add(name)
                stack.append((name,True))
                stack.extend((d,False) for d in reversed(graph[name]) if d not in done)
    return order
def requests(raw):
    return [norm(s) for s in lines(raw)]
def softdeps(raw,graph):
    records=[]
    for l in lines(raw):
        parts=l.split()
        require(len(parts)>=4 and parts[0]=="softdep","invalid softdep")
        name=norm(parts[1])
        mode=None
        row={"module":name,"pre":[],"post":[]}
        for token in parts[2:]:
            if token in ("pre:","post:"): mode=token[:-1]
            else:
                require(mode is not None,"softdep missing mode")
                row[mode].append(norm(token))
        require(row["pre"] or row["post"],"empty softdep")
        records.append(row)
    unresolved=[{"module":r["module"],"kind":kind,"target":x}
                for r in records for kind in ("pre","post") for x in r[kind] if x not in graph]
    return {"records":len(records),"unresolved_targets":unresolved,
            "unresolved_owners":sorted({r["module"] for r in records if r["module"] not in graph}),
            "duplicate_owner_records":{k:v for k,v in Counter(r["module"] for r in records).items() if v>1}}
def blocklist(raw):
    result=[]
    for l in lines(raw):
        p=l.split()
        require(len(p)==2 and p[0]=="blocklist","invalid blocklist")
        result.append(norm(p[1]))
    return result
def audit_partition(dep,load,soft,blocked,prefix):
    graph=parse_dep(dep,prefix)
    topological(graph,graph)
    req=requests(load)
    order=topological(graph,req)
    b=blocklist(blocked)
    return graph,{"nodes":len(graph),"listed_dependency_entries":sum(map(len,graph.values())),
        "load_entries":len(req),"load_unique":len(set(req)),
        "duplicate_load_requests":{k:v for k,v in Counter(req).items() if v>1},
        "hard_closure":len(order),"hard_order_diagnostic":order,"hard_cycles":False,
        "explicit_blocklist_overlap":sorted(set(req)&set(b)),
        "closure_blocklist_overlap":sorted(set(order)&set(b)),
        "softdep":softdeps(soft,graph)}
def audit(files):
    boot,b=audit_partition(*(files["boot_"+x] for x in ("dep","load","softdep","blocklist")),"/lib/modules/")
    dlkm,d=audit_partition(*(files["dlkm_"+x] for x in ("dep","load","softdep","blocklist")),"/vendor_dlkm/lib/modules/")
    recovery=requests(files["recovery_load"])
    rec_order=topological(boot,recovery)
    observed={"boot_nodes":b["nodes"],"boot_listed_dependency_entries":b["listed_dependency_entries"],
        "boot_load_entries":b["load_entries"],"boot_hard_closure":b["hard_closure"],
        "dlkm_nodes":d["nodes"],"dlkm_listed_dependency_entries":d["listed_dependency_entries"],
        "dlkm_load_entries":d["load_entries"],"dlkm_hard_closure":d["hard_closure"],
        "shared_names":len(boot.keys()&dlkm.keys()),"dlkm_only":len(dlkm.keys()-boot.keys()),
        "recovery_entries":len(recovery)}
    return {"schema":1,"device":"ingres","observed":observed,"vendor_boot":b,"vendor_dlkm":d,
        "recovery":{"load_entries":len(recovery),"hard_closure":len(rec_order)},
        "shared_name_dependency_set_differences":sorted(x for x in boot.keys()&dlkm.keys() if set(boot[x])!=set(dlkm[x])),
        "boot_only_names":sorted(boot.keys()-dlkm.keys()),"dlkm_only_names":sorted(dlkm.keys()-boot.keys()),
        "candidate_dependency_graph_verified":False,"build_ready":False,"release_ready":False,
        "scope":"Original text metadata only; listed hard edges may be transitive, softdep/builtin resolution and actual module loadability unverified."}
def read_bound(root,lock):
    require(lock["schema"]==1 and lock["device"]=="ingres","wrong reference lock")
    files={}
    for role,expected in lock["files"].items():
        require(re.fullmatch(r"[a-z_]+",role),"invalid role")
        p=root/(role+".txt")
        require(p.is_file() and not p.is_symlink() and 0<p.stat().st_size<=MAX,"missing bound metadata "+role)
        raw=p.read_bytes()
        require(hashlib.sha256(raw).hexdigest()==expected,"metadata hash mismatch: "+role)
        files[role]=raw
    return files
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("metadata_dir",type=Path)
    a=p.parse_args()
    try:
        lock=json.loads(LOCK.read_text())
        r=audit(read_bound(a.metadata_dir,lock))
        require(r["observed"]==lock["observed"],"original reference counts differ")
        print(json.dumps(r,indent=2))
    except (OSError,ValueError,KeyError,TypeError) as e:
        p.exit(2,"Original graph refused: "+str(e)+"\n")
if __name__=="__main__": main()
