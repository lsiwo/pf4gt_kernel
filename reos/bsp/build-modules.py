#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Compile selected external SM8450 modules against a freshly built ReKernel tree."""
import argparse
import hashlib
import importlib.util
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT=Path(__file__).resolve().parents[2]
LOCK=json.loads((ROOT/"reos/bsp/modules.lock.json").read_text())
KLOCK=json.loads((ROOT/"sources/ingres-boot-recovery.lock.json").read_text())

def load(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/"tools"/(name+".py"))
    mod=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod
audit=load("audit-rom-modules")
recovery=load("build-269-recovery")

def require(ok,msg):
    if not ok: raise ValueError(msg)

def git(path,*args):
    return subprocess.check_output(["git","-C",str(path),*args],text=True).strip()

def transform_donor(raw,edit):
    oid=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
    require(oid==edit["blob"],"driver source preimage mismatch")
    for before,after in edit["replacements"]:
        a,b=before.encode(),after.encode()
        require(raw.count(a)==1,"driver edit anchor mismatch")
        raw=raw.replace(a,b,1)
    return raw

def apply_wlan_fixes(checkout):
    lock=json.loads((ROOT/"reos/bsp/driver-fixes.json").read_text())
    require(lock["schema"]==1 and lock["source_commit"]==LOCK["source_commit"],"WLAN fix revision mismatch")
    edits=lock["wlan_edits"]
    require(len(edits)==1 and edits[0]["path"]=="qcom/opensource/wlan/qca-wifi-host-cmn/hif/src/ce/ce_main.c","unexpected WLAN fix path")
    edit=edits[0]
    p=checkout/edit["path"]
    require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(checkout)
            and 0<p.stat().st_size<=2*1024*1024,"invalid WLAN fix source")
    require(git(checkout,"rev-parse","HEAD:"+edit["path"])==edit["blob"],"WLAN Git object mismatch")
    raw=transform_donor(p.read_bytes(),edit)
    p.write_bytes(raw)
    require(git(checkout,"diff","--name-only")==edit["path"],"unexpected WLAN source changes")
    return {"path":edit["path"],"sha256":hashlib.sha256(raw).hexdigest()}

def apply_driver_fixes(mods,src):
    lock=json.loads((ROOT/"reos/bsp/driver-fixes.json").read_text())
    require(lock["schema"]==1 and lock["source_commit"]==LOCK["source_commit"],"driver fix revision mismatch")
    uapi=src/"include/uapi/linux/if_link.h"
    require(git(src,"rev-parse","HEAD:include/uapi/linux/if_link.h")=="c0190ac8a37093d57474f8a7ac6fb09dc8d7d69d"
            and not git(src,"diff","HEAD","--","include/uapi/linux/if_link.h"),"RMNET public UAPI identity mismatch")
    prepared=[]
    for edit in lock["edits"]:
        path=mods/edit["path"]
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(mods)
                and 0<path.stat().st_size<=2*1024*1024,"invalid driver source")
        require(git(mods,"rev-parse","HEAD:"+edit["path"])==edit["blob"],"driver Git object mismatch")
        new=transform_donor(path.read_bytes(),edit)
        prepared.append((path,new))
    for path,new in prepared: path.write_bytes(new)
    require(set(git(mods,"diff","--name-only").splitlines())=={e["path"] for e in lock["edits"]},"unexpected driver changes")
    return [{"path":str(p.relative_to(mods)),"sha256":hashlib.sha256(raw).hexdigest()} for p,raw in prepared]

def combined_exports(kernel, providers):
    """Combine only explicit passed providers. Reject every duplicate export."""
    base=audit.sym.parse(kernel)
    joined=kernel.rstrip(b"\n")+b"\n"
    for table,owner in providers:
        require(0<len(table)<=16*1024*1024,"invalid provider symbol table size")
        owners=[owner] if isinstance(owner,str) else owner
        normalized={x.replace("-","_") for x in owners}
        require(bool(normalized) and all(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*",x) for x in normalized),"invalid provider owners")
        lines=[l for l in table.decode("utf-8").splitlines() if l.strip()]
        require(bool(lines),"empty provider table")
        for line in lines:
            fields=line.split("\t")
            require(len(fields)==5 and fields[2].rsplit("/",1)[-1].removesuffix(".ko").replace("-","_") in normalized,"unexpected provider export owner")
        joined+=table.rstrip(b"\n")+b"\n"
    merged=audit.sym.parse(joined)
    return joined, len(merged)-len(base)

# Only locally generated, unstripped WLAN ELF outputs can use this larger
# bound. Keep the original ROM/ADB and other module limits unchanged.
WLAN_BUILD_MAX=256*1024*1024
def module_outputs(path,required,large_wlan=None):
    require(large_wlan is None or (large_wlan in ("qca_cld3_qca6490.ko","qca_cld3_qca6750.ko")
            and required==[large_wlan]),"invalid WLAN size exception")
    require(isinstance(required,list) and 0<len(required)<=128 and len(set(required))==len(required)
            and all(re.fullmatch(r"[A-Za-z0-9_.-]+\.ko",x) for x in required),"invalid required output list")
    files={}
    for ko in sorted(path.rglob("*.ko")):
        require(not ko.is_symlink() and ko.is_file(),"invalid group module output type: "+ko.name)
        require(ko.resolve().is_relative_to(path.resolve()),"invalid group module output containment: "+ko.name)
        size=ko.stat().st_size
        limit=WLAN_BUILD_MAX if ko.name==large_wlan else audit.MAX_MODULE
        require(0<size<=limit,"invalid group module output size: "+ko.name+" bytes="+str(size)+" limit="+str(limit))
        require(ko.name not in files,"duplicate group output basename")
        files[ko.name]=ko
        require(len(files)<=128,"too many group outputs")
    require(set(required)<=files.keys(),"missing group modules: "+", ".join(sorted(set(required)-files.keys())))
    return files

def build_arguments(spec,path,src):
    option=spec.get("build_options")
    root=path.parent if option=="display" else path
    args=[spec["root_variable"]+"="+str(root)]
    if option=="camera":
        args += ["KERNEL_ROOT="+str(src),"MODNAME=camera","TARGET_PRODUCT=ingres"]
    elif option=="display":
        args += ["KERNEL_ROOT="+str(src),"KERNEL_SRC="+str(src),"TARGET_PRODUCT=ingres"]
    elif option=="audio":
        args += ["MODNAME=audio_dlkm","TARGET_PRODUCT=ingres"]
    elif option=="ipa":
        args += ["KBUILD_DTC_INCLUDE="+str(path),"TARGET_PRODUCT=ingres"]
    elif option=="rmnet_core":
        args += ["MODNAME=rmnet_core","TARGET_PRODUCT=ingres"]
    elif option=="rmnet_ext":
        ext=spec["extension"]
        require(ext in {"aps","offload","shs","perf","perf_tether","sch","wlan"} and path.name==ext,"unknown RMNET extension")
        core=path.parent.parent/"datarmnet/core"
        args=["RMNET_CORE_PATH="+str(core),"RMNET_CORE_INC_DIR="+str(core),
              "DATARMNET_CORE_PATH=datarmnet/core","TARGET_PRODUCT=ingres"]
        if ext=="shs":
            args += ["RMNET_SHS_ROOT="+str(path),"MODNAME=rmnet_shs"]
        else:
            args += ["CONFIG_RMNET_"+ext.upper()+"=m"]
        if ext=="perf":
            shs=path.parent/"shs"
            args += ["RMNET_SHS_PATH="+str(shs),"RMNET_SHS_INC_DIR="+str(shs),"DATARMNET_SHS_PATH=datarmnet-ext/shs"]
    else: require(option is None,"unknown module build options")
    return args

def dependency_order(specs):
    seen={}
    for s in specs:
        ident=s["id"]
        require(ident not in seen and re.fullmatch(r"[a-z0-9_]+",ident),"duplicate or invalid build group")
        deps=s.get("providers",[])
        require(len(set(deps))==len(deps),"duplicate provider")
        for d in deps:
            require(d in seen and (seen[d].get("exports_provider") is True or d=="mmrm"),"provider must precede consumer")
            require(set(seen[d].get("providers",[]))<=set(deps),"missing transitive provider")
        seen[ident]=s
    return specs

def wlan_inventory(mods,profiles):
    base=mods/"qcom/opensource/wlan/qcacld-3.0"
    require([x["profile"] for x in profiles]==["qca6490","qca6750"],"invalid WLAN profile list")
    result=[]
    for s in profiles:
        name=s["profile"]
        require(s["alias"]=="."+name and s["alias_target"]=="." and s["config"]=="configs/"+name+"_defconfig"
                and s["output"]=="qca_cld3_"+name+".ko","invalid WLAN profile lock")
        alias=base/s["alias"]
        require(alias.is_symlink() and os.readlink(alias)=="." and alias.resolve()==base.resolve(),"wrong WLAN alias")
        config=base/s["config"]
        require(config.is_file() and not config.is_symlink() and 0<config.stat().st_size<=1024*1024,"missing WLAN config")
        raw=config.read_bytes()
        oid=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
        require(oid==s["config_blob"],"WLAN config identity mismatch")
        require(re.search(rb"(?m)^CONFIG_CNSS_"+name.upper().encode()+rb"\s*:=\s*y\s*$",raw),"missing chipset selection")
        result.append({"profile":name,"config_blob":oid,"alias_target":".","output":s["output"],
                       "requires_isolated_build":True,"compiled":False})
    return result

def wlan_arguments(name,path):
    require(name in ("qca6490","qca6750"),"invalid WLAN chipset")
    return ["WLAN_ROOT="+str(path),"WLAN_PROFILE="+name,
            "DYNAMIC_SINGLE_CHIP="+name,"MODNAME=qca_cld3_"+name,
            "DEVNAME="+name,"WLAN_CTRL_NAME=wlan","CONFIG_QCA_CLD_WLAN=m"]

def verify_wlan_checkout(root,profiles,settings):
    require(settings["links"]=={"api":"../fw-api","cmn":"../qca-wifi-host-cmn"}
            and settings["providers"]==["ipa"],"unexpected WLAN build settings")
    inventory=wlan_inventory(root,profiles)
    base=root/"qcom/opensource/wlan/qcacld-3.0"
    for name,target in settings["links"].items():
        p=base/name
        require(p.is_symlink() and os.readlink(p)==target and p.resolve()==(base/target).resolve()
                and p.resolve().is_relative_to(root.resolve()) and p.is_dir(),"WLAN sibling link mismatch")
    config=base/"configs/default_defconfig"
    require(config.is_file() and not config.is_symlink() and 0<config.stat().st_size<=1024*1024,"missing WLAN common config")
    raw=config.read_bytes()
    oid=hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
    require(oid==settings["default_config_blob"],"WLAN common config identity mismatch")
    return inventory

def compile_wlan(mods,src,out,env,report,table,release,providers):
    profiles=LOCK["wlan_profiles_research"]
    settings=LOCK["wlan_build"]
    inventory=verify_wlan_checkout(mods,profiles,settings)
    for row in inventory:
        row["passed"]=False
        name=row["profile"]
        try:
            deps=settings["providers"]
            require(all(d in providers for d in deps),"required WLAN provider has not passed")
            for d in deps:
                require(providers[d]["path"].read_bytes()==providers[d]["table"],"WLAN provider changed")
            effective,added=combined_exports(table,[(providers[d]["table"],providers[d]["owner"]) for d in deps])
            with tempfile.TemporaryDirectory(prefix="reos-wlan-"+name+"-",dir=mods.parent) as tmp:
                checkout=Path(tmp)/"source"
                # A fresh checkout of only the WLAN subtree; never copy generated objects.
                with (report/("wlan-"+name+".log")).open("w") as log:
                    def run(args,**kw):
                        subprocess.run(args,stdout=log,stderr=subprocess.STDOUT,check=True,**kw)
                    run(["git","clone","--shared","--no-checkout","--",str(mods),str(checkout)])
                    run(["git","-C",str(checkout),"sparse-checkout","set","--cone","qcom/opensource/wlan"])
                    run(["git","-C",str(checkout),"checkout","--detach",LOCK["source_commit"]])
                    require(git(checkout,"rev-parse","HEAD")==LOCK["source_commit"]
                            and not git(checkout,"status","--porcelain"),"wrong or dirty isolated WLAN source")
                    verify_wlan_checkout(checkout,profiles,settings)
                    row["source_fix"]=apply_wlan_fixes(checkout)
                    path=checkout/"qcom/opensource/wlan/qcacld-3.0"
                    require(not any((path.parent).rglob("*.ko")) and not (path/"Module.symvers").exists(),
                            "prebuilt WLAN output in isolated checkout")
                    args=wlan_arguments(name,path)
                    args+=["KBUILD_EXTRA_SYMBOLS="+" ".join(str(providers[d]["path"]) for d in deps)]
                    run(["make","-C",str(src),"O="+str(out),"-j3","LD="+str(ROOT/"tools/510-linker.sh"),
                         "M="+str(path),*args,"modules"],env=env)
                row["compiled"]=True
                outputs=module_outputs(path,[row["output"]],large_wlan=row["output"])
                row["output_bytes"]={n:p.stat().st_size for n,p in outputs.items()}
                metadata={}
                for n,p in outputs.items():
                    raw=p.read_bytes()
                    require(len(raw)==row["output_bytes"][n],"WLAN module size changed")
                    metadata[n]=audit.module_metadata(raw)
                    del raw
                names=[m["name"] for m in metadata.values()]
                require(len(set(names))==len(names),"duplicate WLAN module identity")
                expected=metadata[row["output"]]["name"]
                require(expected.replace("-","_")=="qca_cld3_"+name,"WLAN module identity mismatch")
                symvers=path/"Module.symvers"
                require(symvers.is_file() and not symvers.is_symlink() and symvers.stat().st_size<=16*1024*1024,
                        "missing WLAN symbol table")
                own=symvers.read_bytes()
                merged,n=combined_exports(effective,[(own,names)]) if own.strip() else (effective,0)
                entries=[]
                for filename,p in outputs.items():
                    raw=p.read_bytes()
                    require(len(raw)==row["output_bytes"][filename],"WLAN module size changed before ABI screen")
                    entries.append({"file":str(p.relative_to(path)),"bytes":len(raw),**screen(raw,merged,release)})
                    del raw
                require(symvers.read_bytes()==own,"WLAN symbol table changed")
                for d in deps:
                    require(providers[d]["path"].read_bytes()==providers[d]["table"],"WLAN provider changed after build")
                row.update({"modules":entries,"provider_exports_available":added,"own_exports":n,
                            "symvers_sha256":hashlib.sha256(own).hexdigest(),
                            "passed":all(x["passed"] for x in entries)})
        except (OSError,ValueError,subprocess.CalledProcessError) as e:
            row["error"]=str(e)
        # Temporary checkout removed before the next profile starts.
    return inventory

def owner_name(owner):
    if owner=="vmlinux": return None
    name=owner.rsplit("/",1)[-1].removesuffix(".ko").replace("-","_")
    require(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.]*",name),"invalid symbol provider identity")
    return name

def import_dependencies(imports,records,exports):
    # Only matched, versioned strong imports are definite edges. Weak
    # references remain separate: they are not an unconditional load request.
    strong={}
    weak={}
    for symbol,binding in imports.items():
        e=exports.get(symbol)
        if e is None or symbol not in records or records[symbol]!=e["crc"]: continue
        owner=owner_name(e["owner"])
        if owner is None: continue
        target=strong if binding=="strong" else weak
        target.setdefault(owner,[]).append(symbol)
    return {"strong":{k:sorted(v) for k,v in sorted(strong.items())},
            "weak":{k:sorted(v) for k,v in sorted(weak.items())}}

def selected_graph(rows,in_tree,wlan):
    # A WLAN profile is an alternative, not a simultaneous load set.
    def gather(groups):
        nodes={}
        for g in groups:
            if not g.get("passed"): continue
            for row in g.get("group_modules",g.get("modules",[g])):
                require(row.get("passed") is True,"failed child in passed build group")
                n=owner_name(row["metadata"]["name"])
                require(n not in nodes,"duplicate selected module identity")
                nodes[n]=row
        return nodes
    scenarios=[]
    for profile in wlan:
        nodes=gather(rows+in_tree+[profile])
        direct={}
        external={}
        weak={}
        for n,row in nodes.items():
            deps=row["symbol_dependencies"]
            require(n not in deps["strong"],"self dependency")
            direct[n]=sorted(set(deps["strong"])&nodes.keys())
            external[n]=sorted(set(deps["strong"])-nodes.keys())
            weak[n]=sorted(deps["weak"])
        # Iterative Kahn traversal, no recursive stack or inferred missing nodes.
        remaining={n:set(ds) for n,ds in direct.items()}
        order=[]
        while remaining:
            ready=sorted(n for n,ds in remaining.items() if not ds)
            if not ready: break
            order.extend(ready)
            for n in ready: del remaining[n]
            for ds in remaining.values(): ds.difference_update(ready)
        scenarios.append({"profile":profile["profile"],"profile_passed":profile["passed"],
                          "screened_nodes":len(nodes),"direct_selected_edges":direct,
                          "providers_outside_screened_set":external,"weak_provider_references":weak,
                          "partial_order":order,"cycle_or_cycle_dependent_nodes":sorted(remaining),
                          "acyclic_selected_subgraph":not remaining,
                          "all_strong_providers_in_selected_set":not any(external.values()),
                          "module_sha256":{n:r["sha256"] for n,r in sorted(nodes.items())}})
    return {"scenarios":scenarios,"full_partition_graph_verified":False,"release_ready":False,
            "scope":"Strong versioned ELF imports to same-build symbol owners, selected subset only. WLAN alternatives separated; no depmod, softdep or runtime proof."}

def kernel_module_index(order):
    require(0<len(order)<=2*1024*1024,"invalid modules.order size")
    paths={}
    for line in order.decode("utf-8").splitlines():
        # Kbuild may prefix relative output paths with kernel/.
        p=line.removeprefix("kernel/")
        require(re.fullmatch(r"[A-Za-z0-9_.-]+(?:/[A-Za-z0-9_.-]+)*\.ko",p)
                and not any(x in (".","..") for x in p.split("/")),"invalid modules.order path")
        n=owner_name(p)
        paths.setdefault(n,[]).append(p)
        require(len(paths)<=4096,"too many kernel module identities")
    require(bool(paths),"empty modules.order")
    return paths

def expand_provider_graph(graph,out,table,release):
    index=kernel_module_index((out/"modules.order").read_bytes())
    # Resolve exact owner paths from the kernel's own export table, not a
    # basename-only guess. No external binaries or original images are mixed in.
    owners={}
    for e in audit.sym.parse(table).values():
        n=owner_name(e["owner"])
        if n is not None:
            owners.setdefault(n,set()).add(e["owner"].removeprefix("kernel/").removesuffix(".ko")+".ko")
    cache={}
    def inspect(n):
        if n in cache: return cache[n]
        r={"name":n,"passed":False}
        try:
            candidates=set(index.get(n,[]))
            require(len(candidates)==1 and candidates==owners.get(n,set()),"missing or ambiguous same-build provider path")
            rel=next(iter(candidates))
            p=out/rel
            require(p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(out)
                    and 0<p.stat().st_size<=audit.MAX_MODULE,"invalid provider module file")
            raw=p.read_bytes()
            r.update(screen(raw,table,release))
            r["output"]=rel
            require(owner_name(r["metadata"]["name"])==n,"provider metadata identity mismatch")
        except (OSError,ValueError) as e:
            r["passed"]=False
            r["error"]=str(e)
        cache[n]=r
        return r
    scenarios=[]
    for s in graph["scenarios"]:
        selected=set(s["module_sha256"])
        edges={n:set(s["direct_selected_edges"][n]+s["providers_outside_screened_set"][n]) for n in selected}
        pending=set().union(*edges.values())-selected if edges else set()
        visited=set()
        failed=[]
        while pending:
            require(len(visited)<512,"provider closure exceeds diagnostic bound")
            n=min(pending)
            pending.remove(n)
            if n in selected or n in visited: continue
            visited.add(n)
            r=inspect(n)
            if not r["passed"]:
                failed.append(n)
                continue
            edges[n]=set(r["symbol_dependencies"]["strong"])
            pending.update(edges[n]-selected-visited)
        missing=sorted({d for ds in edges.values() for d in ds if d not in edges})
        remaining={n:ds&edges.keys() for n,ds in edges.items()}
        order=[]
        while remaining:
            ready=sorted(n for n,ds in remaining.items() if not ds)
            if not ready: break
            order.extend(ready)
            for n in ready: del remaining[n]
            for ds in remaining.values(): ds.difference_update(ready)
        scenarios.append({"profile":s["profile"],"profile_passed":s["profile_passed"],
                          "selected_nodes":len(selected),"additional_providers_checked":len(visited),
                          "additional_providers_passed":len(visited)-len(failed),
                          "failed_providers":sorted(failed),"unresolved_providers":missing,
                          "strong_edges":{n:sorted(ds) for n,ds in sorted(edges.items())},
                          "partial_order":order,"cycle_or_cycle_dependent_nodes":sorted(remaining),
                          "strong_provider_closure_complete":bool(selected) and not missing and not failed and not remaining})
    return {"schema":1,"scenarios":scenarios,"providers":cache,
            "full_partition_graph_verified":False,"release_ready":False,
            "scope":"Recursive same-build strong import closure only; no original CRC identity, softdeps, depmod or runtime approval."}

def screen(raw,table,release):
    exports=audit.sym.parse(table)
    for row in exports.values(): row["crc"]=int(row["crc"],16)
    parts=audit.crc.sections(raw)
    require("__versions" in parts and not {"__version_ext_crcs","__version_ext_names"}&parts.keys(),"missing basic MODVERSIONS")
    records=audit.crc.version_records(parts)
    imports=audit.crc.undefined_symbols(raw)
    require(bool(records),"empty module version records")
    errors,warnings=audit.crc.compare_imports(imports,records,exports)
    errors=audit.crc.compare(records,exports)+errors
    meta=audit.module_metadata(raw)
    me,mw=audit.check_metadata(meta,imports,exports)
    errors+=me
    warnings+=mw
    require(meta["vermagic"].split(" ",1)[0]==release,"module release mismatch")
    require(meta["declared_gpl_compatible"],"missing GPL-compatible declaration")
    return {"sha256":hashlib.sha256(raw).hexdigest(),"recorded_symbols":len(records),
            "undefined_symbols":len(imports),"metadata":meta,"errors":errors,"warnings":warnings,
            "symbol_dependencies":import_dependencies(imports,records,exports),
            "passed":not errors,"release_ready":False}

def crc_fingerprint(records):
    return hashlib.sha256(json.dumps(records,sort_keys=True,separators=(",",":")).encode()).hexdigest()

def verify_in_tree(src,out,table,release,specs):
    rows=[]
    cfg=(out/".config").read_text().splitlines()
    for s in specs:
        row={"id":s["id"],"passed":False,"source_kind":"in_tree"}
        try:
            require(s["config"]+"=m" in cfg,"original module configuration missing")
            require(git(src,"rev-parse","HEAD:"+s["source"])==s["source_blob"],"in-tree source identity mismatch")
            require(not git(src,"diff","HEAD","--",s["source"]),"in-tree source changed")
            for setting in s.get("extra_required_config",[]):
                require(setting in cfg,"required parent module configuration missing")
            for f in s.get("extra_source_blobs",[]):
                require(git(src,"rev-parse","HEAD:"+f["path"])==f["blob"]
                        and not git(src,"diff","HEAD","--",f["path"]),"in-tree supporting source identity mismatch")
            ko=out/s["output"]
            require(ko.is_file() and not ko.is_symlink() and ko.resolve().is_relative_to(out)
                    and 0<ko.stat().st_size<=audit.MAX_MODULE,"in-tree module output missing")
            raw=ko.read_bytes()
            row.update(screen(raw,table,release))
            require(row["metadata"]["name"]==s["module_name"],"in-tree module name mismatch")
            records=audit.crc.version_records(audit.crc.sections(raw))
            digest=crc_fingerprint(records)
            row.update({"output":s["output"],"original_module_sha256":s["original_sha256"],
                        "original_crc_count":s["original_crc_count"],"crc_digest":digest,
                        "original_crc_inventory_exact":len(records)==s["original_crc_count"] and digest==s["original_crc_digest"],
                        "original_binary_equal":hashlib.sha256(raw).hexdigest()==s["original_sha256"]})
            # Require exact original import-version inventory for these two
            # device-specific modules; a difference warrants review, not a bypass.
            require(row["original_crc_inventory_exact"],"original in-tree CRC inventory differs")
            if "original_modinfo_depends" in s:
                row["original_modinfo_depends"]=s["original_modinfo_depends"]
                row["original_partition"]=s["original_partition"]
                row["candidate_strong_symbol_owners"]=sorted(row["symbol_dependencies"]["strong"])
                row["original_depends_vs_candidate_strong_owners_equal"]=(
                    set(s["original_modinfo_depends"])==set(row["symbol_dependencies"]["strong"]))
                # Original .modinfo depends is not necessarily identical to
                # strong versioned imports; report differences for review, not as proof.
        except (OSError,ValueError,subprocess.CalledProcessError) as e:
            row["passed"]=False
            row["error"]=str(e)
        rows.append(row)
    return rows

def main():
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("source","out","clang-bin","modules","report"):
        p.add_argument("--"+name,type=Path,required=True)
    a=p.parse_args()
    src,out,clang,mods,report=(getattr(a,x).resolve() for x in ("source","out","clang_bin","modules","report"))
    require(git(src,"rev-parse","HEAD")==LOCK["kernel_source_commit"],"wrong kernel revision")
    require(git(src,"diff","--name-only")=="kernel/sched/cpufreq_schedutil.c","unexpected kernel changes")
    actual=(src/"kernel/sched/cpufreq_schedutil.c").read_text()
    original=subprocess.check_output(["git","-C",str(src),"show","HEAD:kernel/sched/cpufreq_schedutil.c"],text=True)
    require(actual==recovery.modify(original),"kernel patch differs")
    require(git(mods,"rev-parse","HEAD")==LOCK["source_commit"] and not git(mods,"status","--porcelain"),"wrong or dirty module source")
    require(mods==src.parent/"sm8450-modules","IPA Kbuild requires exact sibling sm8450-modules")
    specs=dependency_order(LOCK["modules"])
    verify_wlan_checkout(mods,LOCK["wlan_profiles_research"],LOCK["wlan_build"])
    compiler=subprocess.check_output([str(clang/"clang"),"--version"],text=True).splitlines()[0]
    require(compiler==KLOCK["clang_version_text"],"wrong compiler")
    recovery.verify_config((out/".config").read_bytes())
    table=(out/"Module.symvers").read_bytes()
    release=(out/"include/config/kernel.release").read_text().strip()
    require(bool(table) and release.startswith("5.10.269"),"missing kernel output")
    require((out/"arch/arm64/boot/Image").is_file(),"kernel image missing")
    env=dict(os.environ,PATH=str(clang)+os.pathsep+os.environ["PATH"],ARCH="arm64",LLVM="1",LLVM_IAS="1",
             CROSS_COMPILE="aarch64-linux-gnu-",CROSS_COMPILE_COMPAT="arm-linux-gnueabi-",
             KCFLAGS="-D__ANDROID_COMMON_KERNEL__",KBUILD_BUILD_USER="rekernel",KBUILD_BUILD_HOST="recovery",
             REKERNEL_REAL_LD=str(clang/"ld.lld"),REKERNEL_LINK_JOBS="1")
    report.mkdir(parents=True,exist_ok=True)
    driver_fixes=apply_driver_fixes(mods,src)
    in_tree=verify_in_tree(src,out,table,release,LOCK["in_tree_modules"])
    rows=[]
    providers={}
    for spec in specs:
        path=mods/spec["path"]
        row={"id":spec["id"],"passed":False}
        try:
            require(path.is_dir() and not path.is_symlink() and (path/"Kbuild").is_file(),"missing module source")
            grouped="required_outputs" in spec
            if grouped:
                require(not any(path.rglob("*.ko")),"unexpected prebuilt group module")
            else:
                ko=path/spec["output"]
                require(not ko.exists(),"unexpected prebuilt module")
            own_table=path/"Module.symvers"
            require(not own_table.exists(),"unexpected prebuilt provider table")
            deps=spec.get("providers",[])
            require(len(deps)==len(set(deps)) and all(d in providers for d in deps),"required provider has not passed")
            for d in deps:
                require(providers[d]["path"].read_bytes()==providers[d]["table"],"provider symbol table changed")
            effective,added=combined_exports(table,[(providers[d]["table"],providers[d]["owner"]) for d in deps])
            args=build_arguments(spec,path,src)
            if deps: args+=["KBUILD_EXTRA_SYMBOLS="+" ".join(str(providers[d]["path"]) for d in deps)]
            row.update({"provider_ids":deps,"provider_exports_available":added,
                        "effective_symvers_sha256":hashlib.sha256(effective).hexdigest(),
                        "provider_symvers_sha256":{d:hashlib.sha256(providers[d]["table"]).hexdigest() for d in deps}})
            with (report/(spec["id"]+".log")).open("w") as log:
                subprocess.run(["make","-C",str(src),"O="+str(out),"-j3","LD="+str(ROOT/"tools/510-linker.sh"),
                                "M="+str(path),*args,"modules"],
                               env=env,stdout=log,stderr=subprocess.STDOUT,check=True)
            if grouped:
                outputs=module_outputs(path,spec["required_outputs"])
                require(own_table.is_file() and not own_table.is_symlink() and 0<own_table.stat().st_size<=16*1024*1024,"missing group symbol table")
                own=own_table.read_bytes()
                names=[audit.module_metadata(p.read_bytes())["name"] for p in outputs.values()]
                require(len(set(names))==len(names),"duplicate group module identity")
                group_table,n=combined_exports(effective,[(own,names)])
                entries=[]
                for name,p in outputs.items():
                    entries.append({"file":str(p.relative_to(path)),**screen(p.read_bytes(),group_table,release)})
                require(own_table.read_bytes()==own,"group symbol table changed")
                row.update({"group_modules":entries,"required_outputs":len(spec["required_outputs"]),
                            "extra_outputs":sorted(set(outputs)-set(spec["required_outputs"])),
                            "group_exports":n,"group_symvers_sha256":hashlib.sha256(own).hexdigest(),
                            "passed":all(x["passed"] for x in entries)})
            else:
                require(ko.is_file() and not ko.is_symlink() and 0<ko.stat().st_size<=audit.MAX_MODULE,"module output missing")
                row.update(screen(ko.read_bytes(),effective,release))
            if row["passed"] and (spec["id"]=="mmrm" or spec.get("exports_provider") is True):
                require(own_table.is_file() and not own_table.is_symlink() and 0<own_table.stat().st_size<=16*1024*1024,"missing MMRM symbol table")
                own=own_table.read_bytes()
                owner=names if grouped else row["metadata"]["name"]
                _,export_count=combined_exports(effective,[(own,owner)])
                require(export_count>0,"empty provider exports")
                # Publish only after every dependency remains unchanged.
                for d in deps:
                    require(providers[d]["path"].read_bytes()==providers[d]["table"],"provider symbol table changed after build")
                providers[spec["id"]]={"path":own_table,"table":own,"owner":owner}
                row["provided_exports"]=export_count
                row["provided_symvers_sha256"]=hashlib.sha256(own).hexdigest()
            for d in deps:
                require(providers[d]["path"].read_bytes()==providers[d]["table"],"provider symbol table changed after build")
        except (OSError,ValueError,subprocess.CalledProcessError) as e:
            providers.pop(spec["id"],None)
            row["passed"]=False
            row["error"]=str(e)
        rows.append(row)
    wlan=compile_wlan(mods,src,out,env,report,table,release,providers)
    recovery.verify_config((out/".config").read_bytes())
    require((out/"Module.symvers").read_bytes()==table,"kernel export table changed")
    graph=selected_graph(rows,in_tree,wlan)
    (report/"selected-dependencies.json").write_text(json.dumps(graph,indent=2)+"\n")
    try:
        closure=expand_provider_graph(graph,out,table,release)
    except (OSError,ValueError) as e:
        closure={"schema":1,"error":str(e),"release_ready":False,"full_partition_graph_verified":False}
    (report/"provider-closure.json").write_text(json.dumps(closure,indent=2)+"\n")
    result={"schema":1,"kernel_release":release,"kernel_source":LOCK["kernel_source_commit"],"module_source":LOCK["source_commit"],
            "symvers_sha256":hashlib.sha256(table).hexdigest(),"driver_fixes":driver_fixes,"modules":rows,"wlan_profiles":wlan,"in_tree_modules":in_tree,
            "all_screened":all(x["passed"] for x in rows+wlan+in_tree),"release_ready":False,
            "selected_graph_acyclic":all(s["acyclic_selected_subgraph"] for s in graph["scenarios"]),
            "full_partition_graph_verified":False,
            "provider_closure_complete":bool(closure.get("scenarios")) and all(s["strong_provider_closure_complete"] for s in closure["scenarios"]),
            "scope":LOCK["scope"]}
    # Keep a bounded, actionable diagnostic excerpt in CI logs as well as the full artifact.
    for row in rows+wlan:
        if row["passed"]: continue
        name=row.get("id","wlan-"+row.get("profile","unknown"))
        log=report/(name+".log")
        if log.is_file():
            with log.open("rb") as f:
                f.seek(max(0,log.stat().st_size-65536))
                tail=f.read().decode("utf-8",errors="replace").splitlines()
            hits=[l for l in tail if re.search(r"error:|undefined!|fatal error|modpost:",l,re.I)]
            print("FAILED "+name+" (bounded log excerpt):")
            print("\n".join((hits or tail[-12:])[-20:]))
    (report/"modules.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result,indent=2))
    return 0 if result["all_screened"] and result["selected_graph_acyclic"] else 1

if __name__=="__main__":
    try: sys.exit(main())
    except (OSError,ValueError,subprocess.CalledProcessError) as e: sys.exit(str(e))
