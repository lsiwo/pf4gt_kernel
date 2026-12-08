#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Bind a reviewed five-domain OPP map to recorded Android observations.
Offline only: never produces a live controller request or writes to a device.
"""
import argparse
import bisect
import copy
import hashlib
import json
from pathlib import Path
import re
import unittest

DOMAINS = ("little", "mid", "prime", "gpu", "ddr")
CPU = re.compile(r"/sys/devices/system/cpu/cpufreq/policy[0-9]{1,6}")
GPU = "/sys/class/kgsl/kgsl-3d0/devfreq"
DDR = re.compile(r"/sys/class/devfreq/[A-Za-z0-9_.:+-]{1,128}")
IDENTITY = ("device", "rom_fingerprint", "vendor_fingerprint", "kernel_release", "abi")
U64 = 2**64 - 1
MAX_BYTES = 16 * 1024 * 1024

def require(ok, message):
    if not ok:
        raise ValueError(message)

def integer(value, low=0, high=U64):
    require(type(value) is int and low <= value <= high, "integer out of bounds")
    return value

def raw_int(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-9]{1,20}", value),
            "missing or invalid numeric node")
    return integer(int(value), 1)

def raw_table(value):
    require(isinstance(value, str) and 0 < len(value) <= 4096,
            "missing or invalid frequency table")
    values = [raw_int(x) for x in value.split()]
    require(1 <= len(values) <= 256 and len(set(values)) == len(values),
            "empty, duplicate or oversized frequency table")
    return sorted(values)

def cpus(value):
    require(isinstance(value, str) and re.fullmatch(r"[0-7](?: +[0-7])*", value),
            "unsupported CPU list")
    result = [int(x) for x in value.split()]
    require(len(set(result)) == len(result), "duplicate CPU")
    return sorted(result)

def identity(value):
    require(isinstance(value, dict), "identity missing")
    result = {k: value.get(k) for k in IDENTITY}
    require(all(isinstance(x, str) and 0 < len(x) <= 512 and
                x.isascii() and x.isprintable() for x in result.values()),
            "incomplete ROM identity")
    require(result["device"] == "ingres" and result["abi"] == "arm64-v8a",
            "wrong device or ABI")
    return result

def revision(mapping):
    data = {k: v for k, v in mapping.items() if k != "revision"}
    return hashlib.sha256(json.dumps(data, sort_keys=True, separators=(",", ":"),
                                    ensure_ascii=True, allow_nan=False).encode()).hexdigest()

def validate_map(mapping):
    require(isinstance(mapping, dict) and set(mapping) ==
            {"schema", "kind", "identity", "domains", "revision"}, "map fields")
    require(type(mapping["schema"]) is int and mapping["schema"] == 1 and
            mapping["kind"] in ("synthetic", "reviewed_measurements"), "map schema")
    require(mapping["identity"] == identity(mapping["identity"]), "map identity fields")
    require(mapping["revision"] == revision(mapping), "map revision mismatch")
    entries = mapping["domains"]
    require(isinstance(entries, dict) and set(entries) == set(DOMAINS), "five domains required")
    bases = []
    for i, name in enumerate(DOMAINS):
        item = entries[name]
        require(isinstance(item, dict) and set(item) ==
                {"base", "unit", "values", "binding", "evidence"}, "domain fields")
        base = item["base"]
        require(isinstance(base, str) and all(x not in (".", "..") for x in base.split("/")),
                "invalid base")
        require(isinstance(item["evidence"], str) and 0 < len(item["evidence"]) <= 512
                and item["evidence"].strip(), "review evidence reference required")
        values = item["values"]
        require(isinstance(values, list) and 1 <= len(values) <= 256, "OPP list size")
        require(all(type(x) is int and 1 <= x <= U64 for x in values)
                and values == sorted(set(values)), "OPP list must strictly ascend")
        if i < 3:
            require(CPU.fullmatch(base) and item["unit"] == "kHz", "invalid CPU binding")
            expected = (list(range(4)), [4,5,6], [7])[i]
            require(item["binding"] == expected and
                    all(type(x) is int for x in item["binding"]), "CPU topology mismatch")
        elif name == "gpu":
            require(base == GPU and item["unit"] == "Hz" and
                    item["binding"] == "kgsl-3d0", "GPU binding mismatch")
        else:
            require(DDR.fullmatch(base) and item["unit"] in ("Hz", "kHz") and
                    isinstance(item["binding"], str) and 0 < len(item["binding"]) <= 256
                    and item["binding"].strip(), "explicit reviewed DDR binding required")
        bases.append(base)
    require(len(set(bases)) == 5, "duplicate domain base")
    return entries

def bind_domain(name, item, nodes):
    base = item["base"]
    def read(field):
        return nodes.get(base + "/" + field)
    cpu = name in DOMAINS[:3]
    table = raw_table(read("scaling_available_frequencies" if cpu else "available_frequencies"))
    require(table == item["values"], "observed frequency table changed")
    if cpu:
        require(cpus(read("related_cpus")) == item["binding"], "observed CPU topology changed")
    elif name == "ddr":
        require(read("name") == item["binding"], "observed DDR node name changed")
    prefix = "scaling_" if cpu else ""
    lo, hi, cur = [raw_int(read(prefix + f)) for f in ("min_freq", "max_freq", "cur_freq")]
    require(lo <= hi, "reversed bounds")
    # Conservative inward rounding. Never round a request beyond an observed bound.
    first, last = bisect.bisect_left(table, lo), bisect.bisect_right(table, hi) - 1
    require(first <= last, "no OPP within observed bounds")
    require(lo <= cur <= hi and cur in table, "current frequency outside exact observed OPP/bounds")
    return {"min_index": first, "max_index": last, "observed_index": table.index(cur)}

def bind(mapping, report, context):
    entries = validate_map(mapping)
    require(report.get("schema") == 1 and report.get("mode") == "shadow_observation_only"
            and report.get("clock") == "host_monotonic_ms", "observation schema")
    require(identity(report.get("identity")) == mapping["identity"], "observation identity mismatch")
    require(isinstance(context, dict) and context.get("device") == "ingres"
            and context.get("rom") == mapping["identity"]["rom_fingerprint"]
            and context.get("kernel") == mapping["identity"]["kernel_release"]
            and context.get("opp_map_revision") == mapping["revision"], "calibration context mismatch")
    samples = report.get("samples")
    require(isinstance(samples, list) and 1 <= len(samples) <= 120, "sample count")
    result = []
    previous_end = -1
    for sequence, row in enumerate(samples, 1):
        require(isinstance(row, dict) and integer(row.get("sequence"), 1) == sequence, "sequence")
        start, middle, end = [integer(row.get(k)) for k in ("start_ms", "nodes_end_ms", "end_ms")]
        age = integer(row.get("age_at_capture_end_ms"))
        require(previous_end < start <= middle <= end and age >= end-start, "sample timing")
        require(row.get("collection_ms") == end-start, "collection duration mismatch")
        previous_end = end
        reasons, domains = [], {}
        if end-start > 2000 or row.get("within_collection_window") is not True:
            reasons.append("collection_window_invalid")
        if not isinstance(row.get("nodes"), dict):
            reasons.append("nodes_unavailable")
        else:
            for name in DOMAINS:
                try:
                    domains[name] = bind_domain(name, entries[name], row["nodes"])
                except ValueError as exc:
                    reasons.append(name + ": " + str(exc))
        # Historical observations are never current controller inputs.
        result.append({"sequence": sequence, "domains": domains,
                       "mapping_complete": len(domains) == 5 and not reasons,
                       "reasons": reasons, "telemetry_valid": 0, "recommendation": "fallback"})
    return {"schema": 1, "mode": "offline_opp_binding_only",
            "map_revision": mapping["revision"], "kind": mapping["kind"],
            "samples": result, "release_ready": False,
            "scope": "Structural matching only; reviewed labels are not attestation. "
                     "No physical skin, vendor safety, frame deadline or live freshness proof."}

def load(path):
    with path.open("rb") as f:
        data = f.read(MAX_BYTES + 1)
    require(len(data) <= MAX_BYTES, "input too large")
    def unique(pairs):
        out = {}
        for k, v in pairs:
            require(k not in out, "duplicate JSON key")
            out[k] = v
        return out
    return json.loads(data, object_pairs_hook=unique)

def fixture():
    ident = dict(device="ingres", rom_fingerprint="fixture", vendor_fingerprint="fixture",
                 kernel_release="fixture", abi="arm64-v8a")
    m = dict(schema=1, kind="synthetic", identity=ident, domains={})
    nodes = {}
    for i, name in enumerate(DOMAINS):
        cpu = i < 3
        base = "/sys/devices/system/cpu/cpufreq/policy" + str((0,4,7)[i]) if cpu else (
            GPU if name == "gpu" else "/sys/class/devfreq/fixture-ddr")
        binding = (list(range(4)), [4,5,6], [7])[i] if cpu else (
            "kgsl-3d0" if name == "gpu" else "fixture-ddr")
        m["domains"][name] = dict(base=base, unit="kHz" if cpu else "Hz",
                                   values=[100,200,300], binding=binding, evidence="synthetic")
        prefix = "scaling_" if cpu else ""
        for key, value in [("available_frequencies","300 100 200"),("min_freq","110"),
                           ("max_freq","290"),("cur_freq","200")]:
            nodes[base + "/" + prefix + key] = value
        if cpu:
            nodes[base + "/related_cpus"] = " ".join(map(str,binding))
        elif name == "ddr":
            nodes[base + "/name"] = binding
    m["revision"] = revision(m)
    ctx = dict(device="ingres",rom="fixture",kernel="fixture",opp_map_revision=m["revision"])
    report = dict(schema=1,mode="shadow_observation_only",clock="host_monotonic_ms",
                  identity=ident,samples=[dict(sequence=1,start_ms=1,nodes_end_ms=2,end_ms=3,
                    age_at_capture_end_ms=2,collection_ms=2,within_collection_window=True,nodes=nodes)])
    return m, report, ctx

class Tests(unittest.TestCase):
    def test_complete(self):
        m,r,c=fixture()
        out=bind(m,r,c)["samples"][0]
        self.assertTrue(out["mapping_complete"])
        self.assertEqual(out["domains"]["ddr"],dict(min_index=1,max_index=1,observed_index=1))
        self.assertEqual(out["telemetry_valid"],0)
    def test_changed_table(self):
        m,r,c=fixture()
        r["samples"][0]["nodes"][GPU+"/available_frequencies"]="100 200"
        self.assertFalse(bind(m,r,c)["samples"][0]["mapping_complete"])
    def test_missing_ddr(self):
        m,r,c=fixture()
        del r["samples"][0]["nodes"]["/sys/class/devfreq/fixture-ddr/name"]
        self.assertFalse(bind(m,r,c)["samples"][0]["mapping_complete"])
    def test_identity(self):
        m,r,c=fixture()
        r["identity"]=dict(r["identity"],vendor_fingerprint="other")
        with self.assertRaises(ValueError): bind(m,r,c)
    def test_revision(self):
        m,r,c=fixture()
        m["domains"]["gpu"]["values"]=[1]
        with self.assertRaises(ValueError): bind(m,r,c)
    def test_wrong_context(self):
        m,r,c=fixture()
        c["opp_map_revision"]="wrong"
        with self.assertRaises(ValueError): bind(m,r,c)
    def test_cpu_topology(self):
        m,r,c=fixture()
        r["samples"][0]["nodes"]["/sys/devices/system/cpu/cpufreq/policy0/related_cpus"]="0 1"
        self.assertFalse(bind(m,r,c)["samples"][0]["mapping_complete"])
    def test_no_opp(self):
        m,r,c=fixture()
        r["samples"][0]["nodes"][GPU+"/min_freq"]="201"
        self.assertFalse(bind(m,r,c)["samples"][0]["mapping_complete"])
    def test_non_table_current(self):
        m,r,c=fixture()
        r["samples"][0]["nodes"][GPU+"/cur_freq"]="201"
        self.assertFalse(bind(m,r,c)["samples"][0]["mapping_complete"])
    def test_stale_window(self):
        m,r,c=fixture()
        row=r["samples"][0]
        row.update(end_ms=3000,collection_ms=2999,age_at_capture_end_ms=2999)
        self.assertFalse(bind(m,r,c)["samples"][0]["mapping_complete"])
    def test_replay(self):
        m,r,c=fixture()
        r["samples"].append(copy.deepcopy(r["samples"][0]))
        with self.assertRaises(ValueError): bind(m,r,c)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mapping",nargs="?",type=Path)
    p.add_argument("observations",nargs="?",type=Path)
    p.add_argument("context",nargs="?",type=Path)
    p.add_argument("output",nargs="?",type=Path)
    p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    if a.self_test:
        unittest.main(argv=["adapt-opp-bind"])
        return
    if None in (a.mapping,a.observations,a.context,a.output):
        p.error("mapping, observations, context and new output required")
    try:
        result=bind(load(a.mapping),load(a.observations),load(a.context))
        with a.output.open("x",encoding="utf-8") as f:
            json.dump(result,f,indent=2,allow_nan=False)
            f.write("\n")
    except (OSError,ValueError,TypeError,KeyError) as exc:
        p.exit(2,"Binding failed: "+str(exc)+"\n")

if __name__=="__main__":
    main()
