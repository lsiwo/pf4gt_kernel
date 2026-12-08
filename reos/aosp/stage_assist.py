#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Stage a checksum-pinned test APK into an already staged research AOSP product."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import stat
import tempfile
import zipfile
import stage

ROOT=Path(__file__).resolve().parent
LOCK=ROOT/"assist-import.lock.json"

def require(ok,msg):
    if not ok: raise ValueError(msg)

def checked_member(z, record, name=None):
    name=name or record["name"]
    matches=[i for i in z.infolist() if i.filename==name]
    require(len(matches)==1,"missing or duplicate member "+name)
    entry=matches[0]
    require(not entry.is_dir() and not stat.S_ISLNK(entry.external_attr>>16),"invalid member "+name)
    require(entry.file_size==record["size"] and 0<entry.file_size<=128*1024*1024,"wrong size "+name)
    raw=z.read(entry)
    require(hashlib.sha256(raw).hexdigest()==record["sha256"],"hash mismatch "+name)
    return raw

def verify_archive(path,lock):
    require(lock["schema"]==1,"unsupported lock")
    require(path.is_file() and 0<path.stat().st_size<=128*1024*1024,"invalid archive")
    with zipfile.ZipFile(path) as z:
        apk=checked_member(z,lock["apk"])
        license_text=checked_member(z,lock["license"])
    with zipfile.ZipFile(io.BytesIO(apk)) as z:
        checked_member(z,lock["jni"],lock["jni"]["path"])
        names=z.namelist()
        require(names.count("AndroidManifest.xml")==1 and names.count("classes.dex")==1,"missing APK payload")
        require([n for n in names if n.startswith("lib/") and not n.endswith("/")]==[lock["jni"]["path"]],"unexpected native libraries")
    return apk,license_text

def install(root,archive,lock):
    product=stage.safe_target(root,"vendor/lsiwo/reos")
    require((product/"reos_ingres.mk").is_file() and (product/"apps/ReShell/Android.bp").is_file(),"stage ReOS overlay first")
    target=stage.safe_target(root,"vendor/lsiwo/reos/apps/ReAssist")
    require(not target.exists(),"refusing to overwrite ReAssist")
    apk,license_text=verify_archive(archive,lock)
    with tempfile.TemporaryDirectory(prefix=".reassist-",dir=target.parent) as tmp:
        dest=Path(tmp)/"app"
        dest.mkdir()
        (dest/"ReAssist.apk").write_bytes(apk)
        (dest/"LLAMA-LICENSE").write_bytes(license_text)
        (dest/"Android.bp").write_bytes((ROOT/"assist-import/Android.bp").read_bytes())
        (dest/"provenance.json").write_text(json.dumps(lock,indent=2)+"\n")
        require(not target.exists(),"target appeared during staging")
        dest.rename(target)
    return {"package":lock["apk"]["package"],"sha256":lock["apk"]["sha256"],"release_ready":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("aosp_root",type=Path)
    p.add_argument("archive",type=Path)
    a=p.parse_args()
    try:
        lock=json.loads(LOCK.read_text())
        print(json.dumps(install(a.aosp_root.resolve(),a.archive,lock),indent=2))
    except (OSError,ValueError,KeyError,zipfile.BadZipFile) as e:
        p.exit(2,"Assist import failed: "+str(e)+"\n")
if __name__=="__main__": main()
