# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
import gzip
import lzma
from unittest.mock import patch
import json
from pathlib import Path
import tempfile
import unittest

spec=importlib.util.spec_from_file_location("audit",Path(__file__).with_name("audit-rom-modules.py"))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
fixture=m.load("test-612-imports").fixture

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.remote="/vendor/lib/modules/5.10.256-gki/kernel/drivers/soc/foo.ko"
        self.path=self.root/self.remote.lstrip("/")
        self.path.parent.mkdir(parents=True)
        self.info=b"name=foo\0vermagic=5.10-test SMP preempt mod_unload modversions aarch64\0license=GPL v2\0"
        self.raw=fixture([("foo",1,0)],{"module_layout":1,"foo":2},modinfo=self.info)
        self.path.write_bytes(self.raw)
        self.table=b"0x00000001\tmodule_layout\tvmlinux\tEXPORT_SYMBOL\t\n0x00000002\tfoo\tvmlinux\tEXPORT_SYMBOL\t\n"
        self.payload={"identity":{"device":"ingres","abi":"arm64-v8a","rom_fingerprint":"test","kernel_release":"5.10-test"},
                      "module_inventory":{"status":"observed","roots":{p:"visible" for p in m.probe.ROOTS},
                                          "files":[{"path":self.remote,"sha256":m.digest(self.raw)}]}}
        self.report={"schema":1,"device":"ingres","release_ready":False,"evidence":self.payload}
        self.seal()
    def seal(self):
        self.report["evidence_sha256"]=m.digest(json.dumps(self.payload,sort_keys=True,separators=(",",":"),ensure_ascii=True).encode())
    def evaluate(self):
        return m.evaluate(self.report,self.root,self.table)
    def test_legacy_missing_loaded_observation(self):
        r=self.evaluate()["loaded_name_coverage"]
        self.assertEqual(r["observation_status"], "unavailable")
        self.assertFalse(r["all_loaded_names_screened"])

    def test_pass(self):
        r=self.evaluate()
        self.assertTrue(r["all_observed_files_screened"])
        self.assertEqual(r["hash_matched_files"],1)
        self.assertFalse(r["release_ready"])
    def test_modified_probe(self):
        self.payload["identity"]["kernel_release"]="other"
        with self.assertRaises(ValueError): self.evaluate()
    def test_changed_binary(self):
        self.path.write_bytes(b"other")
        self.assertFalse(self.evaluate()["modules"][0]["hash_matched"])
    def test_missing_binary(self):
        self.path.unlink()
        self.assertFalse(self.evaluate()["all_observed_files_screened"])
    def test_crc_difference(self):
        self.table=self.table.replace(b"0x00000002",b"0x00000003")
        r=self.evaluate()
        self.assertTrue(r["modules"][0]["hash_matched"])
        self.assertFalse(r["all_observed_files_screened"])
        self.assertEqual(r["modules"][0]["errors"][0]["reason"],"crc_mismatch")
    def test_unsafe_path(self):
        self.payload["module_inventory"]["files"][0]["path"]="/data/foo.ko"
        self.seal()
        with self.assertRaises(ValueError): self.evaluate()

    def test_nested_traversal_rejected(self):
        self.payload["module_inventory"]["files"][0]["path"]="/vendor/lib/modules/../foo.ko"
        self.seal()
        with self.assertRaises(ValueError): self.evaluate()

    def test_recursive_scan_must_be_complete(self):
        self.payload["module_inventory"]["scans"]={p:"complete" for p in m.probe.ROOTS}
        self.payload["module_inventory"]["scans"]["/vendor/lib/modules"]="unavailable"
        self.seal()
        with self.assertRaises(ValueError): self.evaluate()
    def test_symlink(self):
        self.path.unlink()
        target=self.root/"other"
        target.write_bytes(self.raw)
        self.path.symlink_to(target)
        self.assertFalse(self.evaluate()["all_observed_files_screened"])
    def compressed(self, suffix, raw):
        remote = self.remote + suffix
        (self.root / remote.lstrip("/")).write_bytes(raw)
        self.payload["module_inventory"]["files"][0].update(path=remote, sha256=m.digest(raw))
        self.seal()
        return self.evaluate()

    def test_compressed_rejected(self):
        r=self.compressed(".zst", self.raw)
        self.assertTrue(r["modules"][0]["hash_matched"])
        self.assertFalse(r["all_observed_files_screened"])

    def test_gzip(self):
        r=self.compressed(".gz", gzip.compress(self.raw))
        row=r["modules"][0]
        self.assertTrue(r["all_observed_files_screened"])
        self.assertEqual(row["compression"], "gzip")
        self.assertEqual(row["decoded_sha256"], m.digest(self.raw))
        self.assertEqual(row["decoded_bytes"], len(self.raw))

    def test_xz(self):
        r=self.compressed(".xz", lzma.compress(self.raw))
        self.assertTrue(r["all_observed_files_screened"])
        self.assertEqual(r["modules"][0]["compression"], "xz")

    def test_truncated(self):
        for suffix, pack in ((".gz", gzip.compress), (".xz", lzma.compress)):
            with self.subTest(suffix=suffix):
                r=self.compressed(suffix, pack(self.raw)[:-1])
                self.assertTrue(r["modules"][0]["hash_matched"])
                self.assertFalse(r["all_observed_files_screened"])

    def test_trailing_and_concatenated(self):
        for suffix, pack in ((".gz", gzip.compress), (".xz", lzma.compress)):
            for extra in (b"tail", pack(self.raw)):
                with self.subTest(suffix=suffix, size=len(extra)):
                    self.assertFalse(self.compressed(suffix, pack(self.raw)+extra)["all_observed_files_screened"])

    def test_bounded_output(self):
        for suffix, pack in ((".gz", gzip.compress), (".xz", lzma.compress)):
            raw=pack(bytes(8192))
            with self.subTest(suffix=suffix), patch.object(m, "MAX_MODULE", 1024):
                self.assertLess(len(raw), m.MAX_MODULE)
                with self.assertRaises(ValueError): m.unpack_module("foo.ko"+suffix, raw)

    def test_xz_memory_limit(self):
        raw=lzma.compress(self.raw)
        with patch.object(m, "XZ_MEMORY_LIMIT", 1024):
            with self.assertRaises(ValueError): m.unpack_module("foo.ko.xz", raw)

    def test_wrong_magic(self):
        for suffix in (".gz", ".xz"):
            self.assertFalse(self.compressed(suffix, self.raw)["all_observed_files_screened"])

    def test_decoded_not_elf(self):
        self.assertFalse(self.compressed(".gz", gzip.compress(b"not elf"))["all_observed_files_screened"])

    def test_compressed_hash_is_stored_hash(self):
        raw=gzip.compress(self.raw)
        self.compressed(".gz", raw)
        self.payload["module_inventory"]["files"][0]["sha256"]=m.digest(self.raw)
        self.seal()
        self.assertFalse(self.evaluate()["modules"][0]["hash_matched"])

    def test_compressed_crc_difference(self):
        self.table=self.table.replace(b"0x00000002",b"0x00000003")
        r=self.compressed(".xz",lzma.compress(self.raw))
        self.assertTrue(r["modules"][0]["hash_matched"])
        self.assertEqual(r["modules"][0]["errors"][0]["reason"],"crc_mismatch")
    def test_unknown_hash(self):
        self.payload["module_inventory"]["files"][0]["sha256"]=None
        self.seal()
        self.assertFalse(self.evaluate()["all_observed_files_screened"])
    def test_legacy_export(self):
        self.table=self.table.replace(b"\tfoo\tvmlinux\tEXPORT_SYMBOL\t",b"\tfoo\tvmlinux\tEXPORT_SYMBOL_GPL_FUTURE\t")
        self.assertTrue(self.evaluate()["all_observed_files_screened"])

    def with_metadata(self, info):
        raw=fixture([("foo",1,0)],{"module_layout":1,"foo":2},modinfo=info)
        self.path.write_bytes(raw)
        self.payload["module_inventory"]["files"][0]["sha256"]=m.digest(raw)
        self.seal()
        return self.evaluate()

    def export(self, kind, namespace=""):
        self.table=self.table.replace(b"foo\tvmlinux\tEXPORT_SYMBOL\t\n",
                                     ("foo\tvmlinux\t"+kind+"\t"+namespace+"\n").encode())

    def candidate(self, info=None, suffix=".ko"):
        path=self.root/("candidate"+suffix)
        raw=fixture([("foo",1,0)],{"module_layout":1,"foo":2},
                    modinfo=self.info if info is None else info)
        path.write_bytes(gzip.compress(raw) if suffix==".ko.gz" else raw)
        return path,raw

    def test_candidate_exact(self):
        path,raw=self.candidate()
        candidate=m.candidate_module_evidence(path)
        r=m.evaluate(self.report,self.root,self.table,candidate)
        self.assertEqual(candidate["decoded_sha256"],m.digest(raw))
        self.assertTrue(r["modules"][0]["vermagic_comparison"]["exact_match"])
        self.assertFalse(r["release_ready"])

    def test_candidate_release_difference(self):
        path,_=self.candidate(self.info.replace(b"5.10-test",b"5.10-new"))
        r=m.evaluate(self.report,self.root,self.table,m.candidate_module_evidence(path))
        v=r["modules"][0]["vermagic_comparison"]
        self.assertFalse(v["release_token_matches"])
        self.assertTrue(v["feature_suffix_matches"])
        self.assertTrue(r["all_observed_files_screened"])

    def test_candidate_feature_difference(self):
        path,_=self.candidate(self.info.replace(b" SMP",b""))
        r=m.evaluate(self.report,self.root,self.table,m.candidate_module_evidence(path))
        v=r["modules"][0]["vermagic_comparison"]
        self.assertTrue(v["release_token_matches"])
        self.assertFalse(v["feature_suffix_matches"])

    def test_candidate_compressed(self):
        path,raw=self.candidate(suffix=".ko.gz")
        v=m.candidate_module_evidence(path)
        self.assertEqual(v["compression"],"gzip")
        self.assertEqual(v["decoded_sha256"],m.digest(raw))
        self.assertNotEqual(v["stored_sha256"],v["decoded_sha256"])

    def test_candidate_invalid(self):
        path,_=self.candidate()
        path.write_bytes(b"not ELF")
        with self.assertRaises((ValueError, m.struct.error)):
            m.candidate_module_evidence(path)

    def test_candidate_unavailable(self):
        r=self.evaluate()
        self.assertIsNone(r["candidate_module_evidence"])
        self.assertNotIn("vermagic_comparison",r["modules"][0])

    def test_metadata_report(self):
        meta=self.evaluate()["modules"][0]["modinfo"]
        self.assertEqual(meta["name"],"foo")
        self.assertTrue(meta["declared_gpl_compatible"])
        self.assertIn("modversions",meta["vermagic"])

    def test_missing_modinfo(self):
        self.assertFalse(self.with_metadata(None)["all_observed_files_screened"])

    def test_unterminated_metadata(self):
        self.assertFalse(self.with_metadata(self.info[:-1])["all_observed_files_screened"])

    def test_ambiguous_vermagic(self):
        self.assertFalse(self.with_metadata(self.info+b"vermagic=other x\0")["all_observed_files_screened"])

    def test_missing_namespace(self):
        self.export("EXPORT_SYMBOL","TEST")
        row=self.evaluate()["modules"][0]
        self.assertEqual(row["errors"][0]["reason"],"namespace_not_declared")

    def test_declared_namespace(self):
        self.export("EXPORT_SYMBOL","TEST")
        self.assertTrue(self.with_metadata(self.info+b"import_ns=OTHER\0import_ns=TEST\0")["all_observed_files_screened"])

    def test_gpl_only(self):
        self.export("EXPORT_SYMBOL_GPL")
        self.assertTrue(self.evaluate()["all_observed_files_screened"])
        row=self.with_metadata(self.info.replace(b"GPL v2",b"Proprietary"))["modules"][0]
        self.assertEqual(row["errors"][0]["reason"],"gpl_only_export_ineligible")

    def test_multiple_license_conservative(self):
        self.export("EXPORT_UNUSED_SYMBOL_GPL")
        row=self.with_metadata(self.info+b"license=Proprietary\0")["modules"][0]
        self.assertEqual(row["errors"][0]["reason"],"gpl_only_export_ineligible")
        self.assertEqual(row["warnings"][0]["reason"],"unused_export")

    def test_future_gpl_warning(self):
        self.export("EXPORT_SYMBOL_GPL_FUTURE")
        r=self.with_metadata(self.info.replace(b"GPL v2",b"Proprietary"))
        self.assertTrue(r["all_observed_files_screened"])
        self.assertEqual(r["modules"][0]["warnings"][0]["reason"],"future_gpl_only_export")

    def test_missing_license(self):
        r=self.with_metadata(self.info.replace(b"license=GPL v2\0",b""))
        self.assertTrue(r["all_observed_files_screened"])
        self.assertEqual(r["modules"][0]["warnings"][0]["reason"],"license_declaration_missing")

    def test_compressed_namespace(self):
        self.export("EXPORT_SYMBOL_GPL","TEST")
        self.assertEqual(self.compressed(".xz",lzma.compress(self.raw))["modules"][0]["errors"][0]["reason"],
                         "namespace_not_declared")

if __name__=="__main__":
    unittest.main()
