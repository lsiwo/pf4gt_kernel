# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
import argparse
import json
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("preflight", Path(__file__).with_name("preflight-r1.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Tests(unittest.TestCase):
    def setUp(self):
        self.package = {"paired_package_verified": True, "release_ready": False}
        self.boot = {"header_version": 4, "release_ready": False}
        self.modules = {"all_observed_files_screened": True, "release_ready": False,
                        "loaded_name_coverage": {"all_loaded_names_screened": True}}

        self.config = {"selected_config_matches": True, "release_ready": False}

    def result(self):
        return m.summarize(self.package, self.boot, self.modules, self.config)

    def test_reference_config_difference(self):
        self.config["selected_config_matches"] = False
        self.assertFalse(self.result()["local_screen_passed"])

    def test_pass_is_not_release(self):
        r = self.result()
        self.assertTrue(r["local_screen_passed"])
        self.assertFalse(r["release_ready"])

    def test_package_failure(self):
        self.package["paired_package_verified"] = False
        self.assertFalse(self.result()["local_screen_passed"])

    def test_module_failure(self):
        self.modules["all_observed_files_screened"] = False
        self.assertFalse(self.result()["local_screen_passed"])

    def test_unavailable_loaded_names(self):
        self.modules["loaded_name_coverage"] = {}
        self.assertFalse(self.result()["local_screen_passed"])

    def test_unsupported_boot(self):
        self.boot["header_version"] = 2
        self.assertFalse(self.result()["local_screen_passed"])

    def test_false_release_claim(self):
        self.boot["release_ready"] = True
        with self.assertRaises(ValueError):
            self.result()

    def test_json_shape(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "report.json"
            path.write_text("[]")
            with self.assertRaises(ValueError):
                m.read_json(path)



class IntegrationTests(unittest.TestCase):
    def setUp(self):
        package_test = m.load("test-candidate-package").Tests()
        module_test = m.load("test-audit-rom-modules").Tests()
        self.addCleanup(package_test.doCleanups)
        self.addCleanup(module_test.doCleanups)
        package_test.setUp()
        module_test.setUp()
        self.pkg, self.mod = package_test, module_test
        self.mod.payload["loaded_modules"] = {"status": "observed", "names": ["foo"]}
        self.mod.seal()
        self.pkg.comparison["exports"]["candidate_sha256"] = m.load("audit-rom-modules").digest(self.mod.table)
        (self.pkg.root/"Module.symvers").write_bytes(self.mod.table)
        config_audit = m.load("audit-rom-config")
        self.ref = m.read_json(config_audit.LOCK)
        self.write_config(self.ref["selected_config"])
        local = self.mod.root
        self.args = argparse.Namespace(package=self.pkg.root, mirror=local,
            boot=local/"boot.img", comparison=local/"comparison.json",
            source_run=local/"source-run.json", probe=local/"probe.json")
        self.args.boot.write_bytes(m.load("test-android-boot").sample())
        self.args.source_run.write_text(json.dumps(self.pkg.source))
        self.write_reports()

    def write_config(self, values):
        raw = "".join(f"{key}={value}\n" for key, value in sorted(values.items())).encode()
        path = self.pkg.root/"resolved.config"
        path.write_bytes(raw)
        import hashlib
        self.pkg.comparison["candidate_config_sha256"] = hashlib.sha256(raw).hexdigest()
        self.pkg.seal()

    def write_reports(self):
        self.args.comparison.write_text(json.dumps(self.pkg.comparison))
        self.args.probe.write_text(json.dumps(self.mod.report))

    def test_end_to_end(self):
        result = m.evaluate(self.args)
        self.assertTrue(result["local_screen_passed"])
        self.assertFalse(result["release_ready"])

    def test_config_difference_end_to_end(self):
        values = dict(self.ref["selected_config"])
        values["CONFIG_QCOM_KGSL"] = "y" if values["CONFIG_QCOM_KGSL"] != "y" else "m"
        self.write_config(values)
        self.write_reports()
        result = m.evaluate(self.args)
        self.assertFalse(result["local_screen_passed"])
        self.assertFalse(result["checks"]["selected_reference_config_matches"])
        self.assertTrue(any(row["key"] == "CONFIG_QCOM_KGSL" for row in result["reference_config"]["differences"]))

    def test_modified_rom_module(self):
        self.mod.path.write_bytes(b"changed")
        self.assertFalse(m.evaluate(self.args)["local_screen_passed"])

    def test_missing_loaded_name(self):
        self.mod.payload["loaded_modules"]["names"] = ["other"]
        self.mod.seal()
        self.write_reports()
        self.assertFalse(m.evaluate(self.args)["local_screen_passed"])

    def test_incorrect_boot(self):
        self.args.boot.write_bytes(bytes(4096))
        with self.assertRaises(ValueError):
            m.evaluate(self.args)

    def test_resealed_export_mismatch(self):
        (self.pkg.root/"Module.symvers").write_bytes(self.mod.table+b"\n")
        self.pkg.seal()
        with self.assertRaisesRegex(ValueError, "exports differ"):
            m.evaluate(self.args)


if __name__ == "__main__":
    unittest.main()
