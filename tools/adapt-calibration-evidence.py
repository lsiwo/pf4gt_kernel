#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Build a provisional shadow calibration from hash-bound endurance traces.
No device access. A reviewed label is not authenticated hardware evidence.
"""
import argparse
import copy
import csv
import hashlib
import io
import json
import math
from pathlib import Path
import re
import runpy
import tempfile
import unittest

HERE = Path(__file__).resolve().parent
OPP = runpy.run_path(str(HERE / "adapt-opp-bind.py"))
END = runpy.run_path(str(HERE / "compare-endurance.py"))
CAL = runpy.run_path(str(HERE / "calibrate_budget.py"))
MAX_TRACE = 64 * 1024 * 1024
MAX_RUNS = 64
DOMAINS = OPP["DOMAINS"]
SHA = re.compile(r"[a-f0-9]{64}")

def require(ok, message):
    if not ok:
        raise ValueError(message)

def trace(root, record, fields, max_rows):
    require(isinstance(record, dict) and set(record) == {"path", "sha256"}, "trace fields")
    name, digest = record["path"], record["sha256"]
    require(isinstance(name, str) and 0 < len(name) <= 512 and
            not Path(name).is_absolute() and ".." not in Path(name).parts, "relative trace path")
    require(isinstance(digest, str) and SHA.fullmatch(digest), "trace digest")
    path = (root / name).resolve()
    require(path.is_relative_to(root) and path.is_file(), "trace unavailable or outside bundle")
    with path.open("rb") as f:
        raw = f.read(MAX_TRACE + 1)
    require(len(raw) <= MAX_TRACE and hashlib.sha256(raw).hexdigest() == digest,
            "trace size or digest mismatch")
    reader = csv.reader(io.StringIO(raw.decode("utf-8"), newline=""))
    require(tuple(next(reader, [])) == fields, "trace columns")
    rows = []
    normalized = hashlib.sha256()
    for row in reader:
        require(len(row) == len(fields) and len(rows) < max_rows, "trace shape or count")
        values = tuple(END["number"](v) for v in row)
        rows.append(values)
        # Detect identical numerical traces even when CSV formatting differs.
        normalized.update((",".join((0.0 if v == 0 else v).hex() for v in values) + "\n").encode())
    return rows, normalized.hexdigest()

def build(mapping, manifest, root):
    root = root.resolve()
    domains = OPP["validate_map"](mapping)
    require(type(manifest.get("schema")) is int and manifest["schema"] == 1, "manifest schema")
    kind = manifest["kind"]
    require(kind in ("synthetic", "reviewed_measurements") and kind == mapping["kind"],
            "mixed or unknown provenance")
    ctx = manifest["context"]
    ident, digest = CAL["context_id"](ctx)
    require(ctx["rom"] == mapping["identity"]["rom_fingerprint"] and
            ctx["kernel"] == mapping["identity"]["kernel_release"] and
            ctx["opp_map_revision"] == mapping["revision"], "ROM/kernel/map mismatch")
    require(manifest.get("surface_measurement") == "external_interval_max" and
            manifest.get("charging") is False and manifest.get("external_cooling") is False,
            "measurement protocol mismatch")
    CAL["nonempty"](manifest["calibration_reference"])
    uncertainty = END["number"](manifest["surface_uncertainty_c"])
    require(0 <= uncertainty <= 2, "surface uncertainty")
    trials = manifest["runs"]
    require(isinstance(trials, list) and 1 <= len(trials) <= MAX_RUNS, "run count")
    ids, seen_samples, seen_frames = set(), set(), set()
    normalized = []
    records = []
    for trial in trials:
        name = CAL["nonempty"](trial["run_id"])
        require(name not in ids, "duplicate run id")
        ids.add(name)
        require(trial.get("context_sha256") == digest and trial.get("map_revision") == mapping["revision"],
                "run context/map mismatch")
        require(trial.get("completed_without_failure") is True, "failed or unconfirmed run")
        require(trial["role"] in ("train", "holdout"), "unknown run role")
        # A reviewer must independently verify actual profile application.
        # This is a declared reference, not a proof of OPP residency.
        CAL["nonempty"](trial["profile_application_review"])
        opp = CAL["vector"](trial["opp"])
        require(all(index < len(domains[domain]["values"]) for domain, index in zip(DOMAINS, opp)),
                "profile OPP index outside reviewed map")
        samples, sd = trace(root, trial["samples"],
                            ("elapsed_s", "ambient_c", "surface_max_c", "energy_j"), 100000)
        frames, fd = trace(root, trial["frames"], ("presented_s",), 4000000)
        require(sd not in seen_samples and fd not in seen_frames, "reused numerical trace")
        seen_samples.add(sd)
        seen_frames.add(fd)
        summary = END["summarize"](samples, frames, uncertainty)
        # Conservative integer rounding; surface uncertainty is included in
        # peak before calibrate_budget applies its additional model margin.
        start = math.ceil(summary["initial_surface_c"] * 1000)
        peak = math.ceil(summary["surface_upper_c"] * 1000)
        p99 = math.ceil(summary["p99_ms"] * 1000)
        energy = math.ceil(summary["energy_j_per_frame"] * 1000000)
        evidence = trial["samples"]["sha256"] + ":" + trial["frames"]["sha256"]
        normalized.append(dict(run_id=name, profile_id=trial["profile_id"],
                               role=trial["role"], evidence=evidence, opp=list(opp),
                               duration_ms=END["DURATION"] * 1000,
                               skin_start_mc=start, skin_peak_mc=peak,
                               p99_us=p99, energy_uj_per_frame=energy, valid=True))
        records.append(dict(run_id=name, samples_sha256=trial["samples"]["sha256"],
                            frames_sha256=trial["frames"]["sha256"],
                            sample_numeric_sha256=sd, frame_numeric_sha256=fd,
                            application_review=trial["profile_application_review"]))
    result = CAL["calibrate"](dict(context=ctx, kind=kind, margins=manifest["margins"],
                                   trials=normalized))
    return dict(schema=1, mode="offline_calibration_evidence_only",
                context_sha256=digest, context_id=ident, map_revision=mapping["revision"],
                evidence=records, bundle=result, release_ready=False,
                scope="Numerical trace validation and declared review binding only. "
                      "No attestation of physical provenance, instrument accuracy, independent "
                      "experiments, OPP residency, live safety or release approval.")

def fixture(root):
    mapping, _, ctx = OPP["fixture"]()
    ctx.update({k: "synthetic" for k in CAL["CONTEXT_FIELDS"] if k not in ctx})
    _, digest = CAL["context_id"](ctx)
    runs = []
    def write(name, header, rows):
        raw = (header + "\n" + "\n".join(",".join(map(str, r)) for r in rows) + "\n").encode()
        (root / name).write_bytes(raw)
        return dict(path=name, sha256=hashlib.sha256(raw).hexdigest())
    for i in range(4):
        runs.append(dict(run_id=str(i), profile_id=1, role="train" if i < 3 else "holdout",
                         opp=[1]*5, context_sha256=digest, map_revision=mapping["revision"],
                         completed_without_failure=True, profile_application_review="synthetic",
                         samples=write(f"s{i}.csv","elapsed_s,ambient_c,surface_max_c,energy_j",
                                       [(t,22,35 if t == 0 else 37,t*(1+i/100)) for t in range(0,10801,10)]),
                         frames=write(f"f{i}.csv","presented_s",
                                      [(t-i/100,) for t in range(1,10801)])))
    manifest = dict(schema=1, kind="synthetic", context=ctx, runs=runs,
                    surface_measurement="external_interval_max", charging=False,
                    external_cooling=False, calibration_reference="synthetic",
                    surface_uncertainty_c=.2,
                    margins=dict(p99_us=100000,energy_uj=100000,skin_mc=500))
    return mapping, manifest

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name).resolve()
        self.m,self.d = fixture(self.root)
    def build(self):
        return build(self.m,self.d,self.root)
    def test_complete(self):
        result=self.build()
        self.assertEqual(len(result["bundle"]["profiles"]),1)
        self.assertFalse(result["release_ready"])
    def test_hash(self):
        self.d["runs"][0]["samples"]["sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"digest"): self.build()
    def test_reuse(self):
        self.d["runs"][3]["frames"]=copy.deepcopy(self.d["runs"][0]["frames"])
        with self.assertRaisesRegex(ValueError,"reused"): self.build()
    def test_reformat_reuse(self):
        rec=self.d["runs"][0]["frames"]
        raw=(self.root/rec["path"]).read_text().replace("\n","\r\n").encode()
        (self.root/"copy.csv").write_bytes(raw)
        self.d["runs"][3]["frames"]={"path":"copy.csv","sha256":hashlib.sha256(raw).hexdigest()}
        with self.assertRaisesRegex(ValueError,"reused"): self.build()
    def test_opp(self):
        self.d["runs"][0]["opp"][4]=3
        with self.assertRaisesRegex(ValueError,"OPP index"): self.build()
    def test_context(self):
        self.d["runs"][0]["context_sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"context"): self.build()
    def test_mixed_provenance(self):
        self.d["kind"]="reviewed_measurements"
        with self.assertRaisesRegex(ValueError,"provenance"): self.build()
    def test_review(self):
        self.d["runs"][0]["profile_application_review"]=""
        with self.assertRaises(ValueError): self.build()
    def test_path(self):
        self.d["runs"][0]["samples"]["path"]="../escape.csv"
        with self.assertRaisesRegex(ValueError,"relative"): self.build()
    def test_protocol(self):
        self.d["charging"]=True
        with self.assertRaisesRegex(ValueError,"protocol"): self.build()
    def test_holdout(self):
        self.d["runs"].pop()
        self.assertEqual(self.build()["bundle"]["profiles"],[])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("mapping",nargs="?",type=Path)
    p.add_argument("manifest",nargs="?",type=Path)
    p.add_argument("output",nargs="?",type=Path)
    p.add_argument("--self-test",action="store_true")
    a=p.parse_args()
    if a.self_test:
        unittest.main(argv=["adapt-calibration-evidence"])
        return
    if None in (a.mapping,a.manifest,a.output):
        p.error("mapping, manifest and new output required")
    try:
        result=build(OPP["load"](a.mapping),OPP["load"](a.manifest),a.manifest.resolve().parent)
        with a.output.open("x",encoding="utf-8") as f:
            json.dump(result,f,indent=2,allow_nan=False)
            f.write("\n")
    except (OSError,ValueError,TypeError,KeyError,csv.Error) as exc:
        p.exit(2,"Evidence rejected: "+str(exc)+"\n")

if __name__=="__main__":
    main()
