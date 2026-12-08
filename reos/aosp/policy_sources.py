#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Pinned SELinux source staging only; never edit permissions or compile policy."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import xml.etree.ElementTree as ET
import hal_sources
LOCK=Path(__file__).with_name("sepolicy-reference.json")
EXPECTED={
    "device/lineage/sepolicy":"LineageOS/android_device_lineage_sepolicy",
    "device/qcom/sepolicy":"LineageOS/android_device_qcom_sepolicy",
    "device/qcom/sepolicy_vndr/sm8450":"LineageOS/android_device_qcom_sepolicy_vndr",
}
LINK={"project":"device/qcom/sepolicy_vndr/sm8450","src":"SEPolicy.mk",
      "dest":"device/qcom/sepolicy_vndr/SEPolicy.mk","blob":"3b8daea8d97816377ea5bee3b4269428803f7443"}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def manifest(lock):
    require(lock["schema"]==1 and lock["device"]=="ingres","wrong policy target")
    require(lock["board_include"]==LINK,"unexpected policy link")
    root=ET.Element("manifest")
    ET.SubElement(root,"remote",name="reos-policy-research",fetch="https://github.com/")
    seen=set()
    for r in lock["policy_sources"]:
        p=r["path"]
        require(p in EXPECTED and p not in seen and r["repository"]==EXPECTED[p],"unexpected policy source")
        require(re.fullmatch(r"[a-f0-9]{40}",r["revision"]),"unpinned policy source")
        seen.add(p)
        e=ET.SubElement(root,"project",name=r["repository"],path=p,revision=r["revision"],remote="reos-policy-research")
        if p==LINK["project"]:
            ET.SubElement(e,"linkfile",src=LINK["src"],dest=LINK["dest"])
    require(seen==set(EXPECTED),"incomplete policy sources")
    ET.indent(root,space="  ")
    return ET.tostring(root,encoding="utf-8")
def git(root,*args):
    return subprocess.check_output(["git","-C",str(root),*args],stderr=subprocess.STDOUT,timeout=60)
def blob(raw):
    return hashlib.sha1(b"blob "+str(len(raw)).encode()+b"\0"+raw).hexdigest()
def verify(root,lock):
    manifest(lock)
    projects={}
    for r in lock["policy_sources"]:
        p=hal_sources.checkout(root,r["path"])
        require(Path(git(p,"rev-parse","--show-toplevel").decode().strip()).resolve()==p.resolve(),"wrong policy git root")
        require(git(p,"rev-parse","HEAD").decode().strip()==r["revision"],"wrong policy revision")
        require(not git(p,"status","--porcelain").strip(),"dirty policy checkout")
        projects[r["path"]]=p
    src=projects[LINK["project"]]/LINK["src"]
    require(src.is_file() and not src.is_symlink() and src.stat().st_size<=1024*1024,"invalid policy include")
    require(blob(src.read_bytes())==LINK["blob"],"policy include identity mismatch")
    dest=root/LINK["dest"]
    require(dest.is_symlink() and dest.resolve(strict=True)==src.resolve(strict=True),"policy include link mismatch")
    macro=lock["macro"]
    p=projects["device/lineage/sepolicy"]
    require(macro["file"]=="common/public/te_macros" and re.fullmatch(r"[a-f0-9]{40}",macro["blob"]),"invalid macro lock")
    require(git(p,"rev-parse","HEAD:"+macro["file"]).decode().strip()==macro["blob"],"policy macro identity mismatch")
    checks={}
    for rel,dirs in [
        ("device/qcom/sepolicy",["generic/public","generic/private","qva/public","qva/private"]),
        (LINK["project"],["generic/vendor/taro","qva/vendor/taro","generic/vendor/common","qva/vendor/common"]),
    ]:
        for directory in dirs:
            checks[rel+"/"+directory]=(projects[rel]/directory).is_dir()
    return {"schema":1,"device":"ingres","verified_projects":len(projects),
            "board_include_verified":True,"macro_object_verified":True,"directory_observations":checks,
            "policy_compiled":False,"build_ready":False,"release_ready":False,
            "scope":"Source checkout verification only. Missing directories need resolved Make review; no policy grant changes, no enforcing or neverallow bypass."}
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    a=p.parse_args()
    try: print(json.dumps(verify(a.root.resolve(),json.loads(LOCK.read_text())),indent=2))
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError) as e:
        p.exit(2,"Policy source verification refused: "+str(e)+"\n")
if __name__=="__main__": main()
