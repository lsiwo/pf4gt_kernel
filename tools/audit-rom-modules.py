#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Re:ABI compare locally supplied ROM modules, bound to Re:Probe observations."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import re
import struct

def load(filename):
    spec = importlib.util.spec_from_file_location(filename, Path(__file__).with_name(filename+".py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod

crc = load("audit-612-crc")
sym = load("compare-symvers")
probe = load("probe-rom")
MAX_MODULE = 64 * 1024 * 1024

def require(ok, message):
    if not ok:
        raise ValueError(message)

def digest(raw):
    return hashlib.sha256(raw).hexdigest()

def observations(report):
    require(report.get("schema")==1 and report.get("device")=="ingres"
            and report.get("release_ready") is False, "invalid Re:Probe report")
    payload=report["evidence"]
    canonical=json.dumps(payload,sort_keys=True,separators=(",",":"),ensure_ascii=True)
    require(digest(canonical.encode())==report["evidence_sha256"],"evidence digest mismatch")
    identity=payload["identity"]
    require("ingres" in (identity.get("device"),identity.get("vendor_device"))
            and identity.get("abi")=="arm64-v8a"
            and identity.get("rom_fingerprint") and identity.get("kernel_release"),
            "invalid ROM identity")
    inventory=payload["module_inventory"]
    require(inventory["status"]=="observed","module observations unavailable")
    roots=inventory["roots"]
    require(set(roots)==set(probe.ROOTS)
            and all(v in ("visible","unavailable") for v in roots.values()),
            "invalid roots")
    files={}
    for row in inventory["files"]:
        path=row["path"]
        parent,_,name=path.rpartition("/")
        h=row["sha256"]
        require(parent in roots and roots[parent]=="visible"
                and probe.MODULE_NAME.fullmatch(name) and path not in files,
                "invalid or duplicate observed path")
        require(h is None or isinstance(h,str) and probe.SHA256.fullmatch(h),
                "invalid observed hash")
        files[path]=h
    require(bool(files),"no observed module files")
    return identity,roots,files

def local_bytes(root, remote):
    # Mirror the full observed path under the local directory; no basename matching.
    path=root
    for part in PurePosixPath(remote).parts[1:]:
        path=path/part
        require(not path.is_symlink(),"symlink in local mirror")
    require(path.is_file() and path.resolve().is_relative_to(root),"missing local module")
    require(0<path.stat().st_size<=MAX_MODULE,"module size outside diagnostic limit")
    with path.open("rb") as f:
        raw=f.read(MAX_MODULE+1)
    require(0<len(raw)<=MAX_MODULE,"module size outside diagnostic limit")
    return raw

def evaluate(report, root, table):
    require(root.is_dir() and not root.is_symlink(),"invalid local mirror")
    root=root.resolve()
    identity,roots,files=observations(report)
    # Legacy 5.10 export classes are supported by the paired-table parser.
    exports=sym.parse(table)
    for entry in exports.values():
        entry["crc"]=int(entry["crc"],16)
    rows=[]
    for remote,h in sorted(files.items()):
        row={"path":remote,"observed_sha256":h,"hash_matched":False,"errors":[],"warnings":[]}
        try:
            require(h is not None,"device hash unavailable")
            raw=local_bytes(root,remote)
            require(digest(raw)==h,"local module differs from observed hash")
            row["hash_matched"]=True
            require(remote.endswith(".ko"),"compressed module inspection unsupported")
            parts=crc.sections(raw)
            require("__versions" in parts and not
                    {"__version_ext_crcs","__version_ext_names"} & parts.keys(),
                    "expected basic 5.10 MODVERSIONS")
            records=crc.version_records(parts)
            imports=crc.undefined_symbols(raw)
            errors,warnings=crc.compare_imports(imports,records,exports)
            row.update(recorded_symbols=len(records),undefined_symbols=len(imports),
                       errors=crc.compare(records,exports)+errors,warnings=warnings)
        except (OSError,ValueError,struct.error) as exc:
            row["errors"].append({"reason":"evidence_or_format_error","detail":str(exc)})
        rows.append(row)
    return {"schema":1,"device":"ingres","kernel_release":identity["kernel_release"],
            "probe_evidence_sha256":report["evidence_sha256"],"symvers_sha256":digest(table),
            "observed_roots":roots,"observed_files":len(rows),
            "hash_matched_files":sum(r["hash_matched"] for r in rows),
            "all_observed_files_screened":all(not r["errors"] for r in rows),
            "modules":rows,"release_ready":False,
            "scope":"Visible observed files only; no complete inventory, provider loading, KMI allowlist, signatures, ROM authenticity or boot certification."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--probe",required=True,type=Path)
    p.add_argument("--mirror",required=True,type=Path)
    p.add_argument("--symvers",required=True,type=Path)
    a=p.parse_args()
    try:
        r=evaluate(json.loads(a.probe.read_text()),a.mirror,a.symvers.read_bytes())
    except (OSError,ValueError,KeyError,TypeError,AttributeError,struct.error) as exc:
        p.exit(2,"Invalid evidence: "+str(exc)+"\n")
    print(json.dumps(r,indent=2))
    return 0 if r["all_observed_files_screened"] else 1

if __name__=="__main__":
    raise SystemExit(main())
