#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Re:ABI compare locally supplied ROM modules, bound to Re:Probe observations."""
import argparse
import hashlib
import importlib.util
import json
import lzma
import zlib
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
XZ_MEMORY_LIMIT = 128 * 1024 * 1024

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
    scans=inventory.get("scans")
    if scans is not None:
        require(set(scans)==set(probe.ROOTS)
                and all(v in ("complete","unavailable") for v in scans.values()),
                "invalid recursive scan statuses")
        require(all((roots[p]=="unavailable" and scans[p]=="unavailable")
                    or (roots[p]=="visible" and scans[p]=="complete")
                    for p in probe.ROOTS),
                "incomplete or inconsistent recursive module scan")
    files={}
    for row in inventory["files"]:
        path=row["path"]
        root=probe.module_path_root(path)
        h=row["sha256"]
        require(root is not None and roots[root]=="visible"
                and (scans is None or scans[root]=="complete") and path not in files,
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

def unpack_module(remote, raw):
    """Decode exactly one complete member, after checking the on-device hash.
    No subprocesses, temporary files, or unbounded decompression.
    """
    require(0 < len(raw) <= MAX_MODULE, "stored module outside diagnostic limit")
    if remote.endswith(".ko"):
        return "none", raw
    try:
        if remote.endswith(".ko.gz"):
            require(raw.startswith(b"\x1f\x8b"), "invalid gzip header")
            decoder = zlib.decompressobj(wbits=16 + zlib.MAX_WBITS)
            data = decoder.decompress(raw, MAX_MODULE + 1)
            require(not decoder.unconsumed_tail, "gzip exceeds output limit")
            kind = "gzip"
        elif remote.endswith(".ko.xz"):
            require(raw.startswith(b"\xfd7zXZ\x00"), "invalid XZ header")
            decoder = lzma.LZMADecompressor(format=lzma.FORMAT_XZ, memlimit=XZ_MEMORY_LIMIT)
            data = decoder.decompress(raw, max_length=MAX_MODULE + 1)
            kind = "xz"
        else:
            raise ValueError("unsupported module compression (only gzip and XZ)")
        require(0 < len(data) <= MAX_MODULE, "decoded module outside diagnostic limit")
        require(decoder.eof and not decoder.unused_data,
                "incomplete, concatenated or trailing compressed stream")
        return kind, data
    except (zlib.error, lzma.LZMAError) as exc:
        raise ValueError("invalid or resource-limited compressed module: " + str(exc)) from exc

# Pinned 5.10 include/linux/license.h and kernel/module.c.
# This is a declared-license screen, not proof of actual licensing.
GPL_DECLARATIONS = {"GPL", "GPL v2", "GPL and additional rights",
                    "Dual BSD/GPL", "Dual MIT/GPL", "Dual MPL/GPL"}
GPL_ONLY = {"EXPORT_SYMBOL_GPL", "EXPORT_UNUSED_SYMBOL_GPL"}
MAX_MODINFO = 1024 * 1024

def module_metadata(raw):
    headers, content, names = crc.elf_layout(raw)
    matches = []
    for sh in headers:
        start = sh[0]
        end = names.find(b"\0", start)
        require(start < len(names) and end >= start, "invalid ELF section name")
        if names[start:end] == b".modinfo":
            matches.append(sh)
    require(len(matches) == 1 and matches[0][1] == 1
            and 0 < matches[0][5] <= MAX_MODINFO, "missing or invalid .modinfo")
    data = content(matches[0])
    require(data.endswith(b"\0"), "unterminated .modinfo")
    fields = {k: [] for k in ("name", "vermagic", "license", "import_ns")}
    for entry in data.split(b"\0"):
        if not entry:
            continue
        key, sep, value = entry.partition(b"=")
        require(sep and key, "invalid .modinfo record")
        if key in (b"name", b"vermagic", b"license", b"import_ns"):
            require(0 < len(value) <= 4096 and all(32 <= x < 127 for x in value),
                    "invalid selected .modinfo value")
            fields[key.decode("ascii")].append(value.decode("ascii"))
    for key in ("name", "vermagic"):
        require(len(fields[key]) == 1, "missing or ambiguous .modinfo " + key)
    require(re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*", fields["name"][0]),
            "invalid module name")
    require(" " in fields["vermagic"][0] and fields["vermagic"][0].split(" ", 1)[0],
            "invalid vermagic")
    return {"name": fields["name"][0], "vermagic": fields["vermagic"][0],
            "licenses": fields["license"], "imported_namespaces": sorted(set(fields["import_ns"])),
            "declared_gpl_compatible": bool(fields["license"]) and
                all(x in GPL_DECLARATIONS for x in fields["license"])}

def check_metadata(meta, imports, exports):
    errors, warnings = [], []
    if not meta["licenses"]:
        warnings.append({"reason": "license_declaration_missing"})
    for symbol in sorted(imports):
        if symbol not in exports:
            continue
        export = exports[symbol]
        namespace = export["namespace"]
        if namespace and namespace not in meta["imported_namespaces"]:
            errors.append({"symbol": symbol, "reason": "namespace_not_declared",
                           "namespace": namespace})
        if not meta["declared_gpl_compatible"]:
            if export["kind"] in GPL_ONLY:
                errors.append({"symbol": symbol, "reason": "gpl_only_export_ineligible"})
            elif export["kind"] == "EXPORT_SYMBOL_GPL_FUTURE":
                warnings.append({"symbol": symbol, "reason": "future_gpl_only_export"})
        if export["kind"].startswith("EXPORT_UNUSED_SYMBOL"):
            warnings.append({"symbol": symbol, "reason": "unused_export"})
    return errors, warnings

def loaded_coverage(observation, rows):
    """Match observed loaded names to hash-bound ELF metadata, not loaded bytes."""
    require(isinstance(observation, dict), "invalid loaded module observation")
    status = observation.get("status")
    names = observation.get("names")
    require(status in ("observed", "unavailable") and isinstance(names, list)
            and all(isinstance(n, str) and probe.LOADED_NAME.fullmatch(n) for n in names)
            and len(names) == len(set(names)), "invalid loaded module observation")
    require(status != "unavailable" or not names, "unavailable observation has names")
    candidates = {}
    for row in rows:
        meta = row.get("modinfo")
        if not row.get("hash_matched") or not meta:
            continue
        name = meta["name"]
        # Exact kernel names only; filename aliases are not proof.
        if probe.LOADED_NAME.fullmatch(name):
            candidates.setdefault(name, []).append(row)
    results = []
    for name in sorted(names):
        matches = candidates.get(name, [])
        digests = {r["decoded_sha256"] for r in matches}
        if not matches:
            state = "unmatched"
        elif len(digests) != 1:
            state = "ambiguous"
        elif any(r["errors"] for r in matches):
            state = "screen_failed"
        else:
            state = "screened_file_match"
        results.append({"name": name, "status": state,
                        "paths": sorted(r["path"] for r in matches)})
    counts = {state: sum(r["status"] == state for r in results) for state in
              ("unmatched", "ambiguous", "screen_failed", "screened_file_match")}
    return {"observation_status": status, "observed_loaded_count": len(names),
            "counts": counts, "modules": results,
            "all_loaded_names_screened": (status == "observed" and bool(names)
                                          and counts["screened_file_match"] == len(names)),
            "scope": "Exact name match to hash-bound local ELF metadata; duplicate decoded bytes may be aliases. No loaded binary identity or runtime attestation."}


def candidate_module_evidence(path):
    """Observe a locally supplied candidate module without loading it."""
    require(path.is_file() and not path.is_symlink(), "invalid candidate module path")
    require(probe.MODULE_NAME.fullmatch(path.name), "unsupported candidate module filename")
    require(0 < path.stat().st_size <= MAX_MODULE, "candidate module size outside limit")
    with path.open("rb") as f:
        raw = f.read(MAX_MODULE + 1)
    kind, decoded = unpack_module(path.name, raw)
    meta = module_metadata(decoded)
    return {"stored_sha256": digest(raw), "decoded_sha256": digest(decoded),
            "compression": kind, "name": meta["name"], "vermagic": meta["vermagic"]}


def compare_vermagic(observed, candidate):
    old_release, old_features = observed.split(" ", 1)
    new_release, new_features = candidate.split(" ", 1)
    return {"exact_match": observed == candidate,
            "release_token_matches": old_release == new_release,
            "feature_suffix_matches": old_features == new_features,
            "observed_release": old_release, "candidate_release": new_release,
            "observed_feature_suffix": old_features, "candidate_feature_suffix": new_features,
            "scope": "Literal string comparison; not a prediction of kernel loader acceptance."}


def evaluate(report, root, table, candidate=None):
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
            kind, decoded = unpack_module(remote, raw)
            row.update(compression=kind, stored_bytes=len(raw), decoded_bytes=len(decoded),
                       decoded_sha256=digest(decoded))
            parts=crc.sections(decoded)
            require("__versions" in parts and not
                    {"__version_ext_crcs","__version_ext_names"} & parts.keys(),
                    "expected basic 5.10 MODVERSIONS")
            records=crc.version_records(parts)
            imports=crc.undefined_symbols(decoded)
            errors,warnings=crc.compare_imports(imports,records,exports)
            row.update(recorded_symbols=len(records),undefined_symbols=len(imports),
                       errors=crc.compare(records,exports)+errors,warnings=warnings)
            meta=module_metadata(decoded)
            row["modinfo"]=meta
            metadata_errors,metadata_warnings=check_metadata(meta,imports,exports)
            row["errors"].extend(metadata_errors)
            row["warnings"].extend(metadata_warnings)
        except (OSError,ValueError,struct.error) as exc:
            row["errors"].append({"reason":"evidence_or_format_error","detail":str(exc)})
        rows.append(row)
    if candidate is not None:
        for row in rows:
            if "modinfo" in row:
                row["vermagic_comparison"] = compare_vermagic(row["modinfo"]["vermagic"], candidate["vermagic"])
    return {"schema":1,"device":"ingres","kernel_release":identity["kernel_release"],
            "candidate_module_evidence":candidate,
            "probe_evidence_sha256":report["evidence_sha256"],"symvers_sha256":digest(table),
            "observed_roots":roots,"observed_files":len(rows),
            "hash_matched_files":sum(r["hash_matched"] for r in rows),
            "all_observed_files_screened":all(not r["errors"] for r in rows),
            "modules":rows,"loaded_name_coverage":loaded_coverage(report["evidence"].get("loaded_modules", {"status": "unavailable", "names": []}), rows),
            "release_ready":False,
            "scope":"Visible observed files, CRC/import and declared metadata screen only; optional literal vermagic comparison to locally supplied candidate module; candidate provenance not attested; no complete inventory, provider taint/loading, KMI allowlist, signatures, license provenance, ROM authenticity or boot certification."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--probe",required=True,type=Path)
    p.add_argument("--mirror",required=True,type=Path)
    p.add_argument("--symvers",required=True,type=Path)
    p.add_argument("--candidate-module",type=Path,help="local candidate ELF module (.ko, .ko.gz, .ko.xz); diagnostic only")
    a=p.parse_args()
    try:
        candidate=candidate_module_evidence(a.candidate_module) if a.candidate_module else None
        r=evaluate(json.loads(a.probe.read_text()),a.mirror,a.symvers.read_bytes(),candidate)
    except (OSError,ValueError,KeyError,TypeError,AttributeError,struct.error) as exc:
        p.exit(2,"Invalid evidence: "+str(exc)+"\n")
    print(json.dumps(r,indent=2))
    return 0 if r["all_observed_files_screened"] else 1

if __name__=="__main__":
    raise SystemExit(main())
