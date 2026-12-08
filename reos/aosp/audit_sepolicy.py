#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Trace device HAL startup, labels and donor permissions without installing policy."""
import argparse
import json
from pathlib import Path
import re
import subprocess
import stage
import hal_sources
from audit_vintf import blob

ROOT=Path(__file__).resolve().parent
LOCK=ROOT/"sepolicy-reference.json"
SERVICES={"gamekeys":"IGameKeys","leds":"ILeds","touchinjector":"ITouchInjector"}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def clean(s):
    return "\n".join(x.split("#",1)[0].strip() for x in s.splitlines() if x.split("#",1)[0].strip())
def tokens(s):
    return re.sub(r"\s+"," ",clean(s)).strip()
def has(s,needle):
    require(needle in tokens(s),"missing source contract: "+needle)
def inspect(files,macro):
    has(macro,"attribute hal_$1;")
    has(macro,"attribute hal_$1_client;")
    has(macro,"attribute hal_$1_server;")
    require("define(\x60hal_attribute_lineage'," in macro,"missing Lineage HAL macro")
    results={}
    for name,interface in SERVICES.items():
        domain="hal_lineage_"+name+"_default"
        attr="hal_lineage_"+name
        binary="vendor.lineage."+name+"-service.default"
        svc="vendor.lineage."+name+"."+interface+"/default"
        label=attr+"_service"
        prefix=name+"/service/"
        rc=files[prefix+binary+".rc"]
        bp=files[prefix+"Android.bp"]
        policy=files["sepolicy/vendor/"+domain+".te"]
        has(files["sepolicy/public/attributes"],"hal_attribute_lineage(lineage_"+name+")")
        has(files["sepolicy/vendor/service.te"],"type "+label+", hal_service_type, service_manager_type;")
        has(files["sepolicy/vendor/service_contexts"],svc+" u:object_r:"+label+":s0")
        escaped=binary.replace(".",r"\.")
        has(files["sepolicy/vendor/file_contexts"],"/(vendor|system/vendor)/bin/hw/"+escaped+" u:object_r:"+domain+"_exec:s0")
        has(files["sepolicy/vendor/"+attr+".te"],"hal_attribute_service("+attr+", "+label+")")
        has(policy,"hal_server_domain("+domain+", "+attr+")")
        has(policy,"init_daemon_domain("+domain+")")
        has(rc,"service vendor.lineage_"+name+" /vendor/bin/hw/"+binary)
        has(rc,"class hal")
        has(rc,"user system")
        has(bp,'name: "'+binary+'"')
        has(bp,'relative_install_path: "hw"')
        has(bp,'vendor: true')
        has(bp,'init_rc: ["'+binary+'.rc"]')
        has(bp,'vintf_fragments: ["'+binary+'.xml"]')
        clients=[]
        for client in ("platform_app","system_app"):
            if "hal_client_domain("+client+", "+attr+")" in tokens(files["sepolicy/private/"+client+".te"]): clients.append(client)
        grants=[]
        for target,kind,perm in re.findall(r"\ballow\s+"+domain+r"\s+(\w+):(\w+)\s+([^;]+);",clean(policy)):
            grants.append({"target":target,"class":kind,"permissions":perm.strip()})
        results[name]={"startup_and_label_tokens_present":True,"declared_clients":clients,
                       "direct_allow_rules":grants,"requires_least_privilege_review":True}
    return results
def checked(root,path,rev):
    p=hal_sources.checkout(root,path)
    def git(*args):
        return subprocess.check_output(["git","-C",str(p),*args],stderr=subprocess.STDOUT,timeout=60)
    require(Path(git("rev-parse","--show-toplevel").decode().strip()).resolve()==p.resolve(),"wrong git root")
    require(git("rev-parse","HEAD").decode().strip()==rev,"wrong pinned revision")
    require(not git("status","--porcelain").strip(),"dirty source")
    return git
def read(git,path,oid):
    require(hal_sources.path_ok(path) and re.fullmatch(r"[a-f0-9]{40}",oid),"invalid file lock")
    require(int(git("cat-file","-s","HEAD:"+path))<=1024*1024,"oversized source")
    raw=git("show","HEAD:"+path)
    require(blob(raw)==oid,"source identity mismatch: "+path)
    return raw.decode("utf-8")
def audit(root,lock):
    require(lock["schema"]==1 and lock["device"]=="ingres","wrong lock")
    sl=json.loads(stage.LOCK.read_text())
    stage.manifest(sl)
    rev=next(r["revision"] for r in stage.donor_records(sl) if r["path"]=="device/xiaomi/ingres")
    dev=checked(root,"device/xiaomi/ingres",rev)
    lineage=lock["policy_sources"][0]
    require(lineage["path"]=="device/lineage/sepolicy","wrong macro source")
    macro=checked(root,lineage["path"],lineage["revision"])
    files={p:read(dev,p,h) for p,h in lock["ingres_files"].items()}
    require(len(files)==19,"incomplete source inventory")
    text=read(macro,lock["macro"]["file"],lock["macro"]["blob"])
    result=inspect(files,text)
    return {"schema":1,"device":"ingres","services":result,"verified_source_files":20,
            "other_policy_sources":"pinned_not_synced_or_verified",
            "policy_compiled":False,"neverallow_verified":False,"runtime_enforcing_verified":False,
            "build_ready":False,"release_ready":False,"scope":lock["scope"]}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    a=p.parse_args()
    try:
        print(json.dumps(audit(a.root.resolve(),json.loads(LOCK.read_text())),indent=2))
    except (OSError,ValueError,TypeError,KeyError,StopIteration,subprocess.SubprocessError) as e:
        p.exit(2,"SELinux source audit refused: "+str(e)+"\n")
if __name__=="__main__": main()
