# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import patch
import subprocess

spec=importlib.util.spec_from_file_location("probe",Path(__file__).with_name("probe-rom.py"))
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def root_rows():
    rows = []
    for path in m.ROOTS:
        rows.extend(("ROOT\t" + path + "\tvisible", "SCAN\t" + path + "\tcomplete"))
    return rows


class Tests(unittest.TestCase):
    def setUp(self):
        self.ref={"schema":1,"device":"ingres","archive":{"release":"5.10.256-reference"}}
        self.values={m.IDENTITY[k]:v for k,v in {
            "device":"ingres","vendor_device":"ingres","abi":"arm64-v8a",
            "android":"17","sdk":"37","rom_fingerprint":"test/ingres/ingres:17/build/test:user/release-keys",
            "vendor_fingerprint":"vendor/ingres:14/build/test:user/release-keys",
            "kernel_release":"5.10.256-reference"}.items()}
        self.values[m.MODULE_COMMAND]="\n".join(root_rows()+["FILE\t/vendor/lib/modules/foo.ko\t"+"a"*64])
        self.values[m.LOADED_COMMAND]="foo\nbar"

    def probe(self,cmd,timeout=15):
        return self.values.get(cmd)

    def test_single_transport(self):
        raw = "List of devices attached\nprivate-serial device product:ingres transport_id:17\n"
        self.assertEqual(m.transport_from_devices(raw), "17")

    def test_transport_rejections(self):
        header = "List of devices attached\n"
        for body in ("", "a unauthorized transport_id:1\n", "a offline transport_id:1\n",
                     "a device\n", "a device transport_id:0\n",
                     "a device transport_id:1 transport_id:2\n",
                     "a device transport_id:1\nb device transport_id:2\n",
                     "a device transport_id:1\nb offline transport_id:2\n"):
            with self.subTest(body=body), self.assertRaises(ValueError):
                m.transport_from_devices(header + body)

    def test_bound_shell_command(self):
        proc = subprocess.CompletedProcess([], 0, stdout=b"ingres\n", stderr=b"")
        with patch.object(m.subprocess, "run", return_value=proc) as run:
            self.assertEqual(m.bound_probe("17")("getprop ro.product.device"), "ingres")
            self.assertEqual(run.call_args.args[0], ["adb", "-t", "17", "shell",
                                                    "getprop ro.product.device"])

    def test_transport_disconnected(self):
        proc = subprocess.CompletedProcess([], 1, stdout=b"", stderr=b"device not found")
        with patch.object(m.subprocess, "run", return_value=proc):
            self.assertIsNone(m.bound_probe("17")("uname -r"))

    def test_collection(self):
        r=m.collect(self.probe,self.ref)
        self.assertTrue(r["evidence"]["reference_release_string_matches"])
        self.assertIsNone(r["evidence"]["reference_binary_matches"])
        self.assertFalse(r["release_ready"])
        self.assertEqual(r["evidence"]["module_inventory"]["files"][0]["sha256"],"a"*64)
        self.assertEqual(r["evidence"]["module_inventory"]["scans"][m.ROOTS[0]],"complete")
        self.assertEqual(r["evidence"]["loaded_modules"]["names"],["bar","foo"])
        self.assertEqual(r["evidence_sha256"],m.collect(self.probe,self.ref)["evidence_sha256"])

    def test_kernel_difference(self):
        self.values[m.IDENTITY["kernel_release"]]="5.10.272-other"
        self.assertFalse(m.collect(self.probe,self.ref)["evidence"]["reference_release_string_matches"])

    def test_wrong_device(self):
        self.values[m.IDENTITY["device"]]="other"
        self.values[m.IDENTITY["vendor_device"]]="other"
        with self.assertRaises(ValueError): m.collect(self.probe,self.ref)

    def test_missing_fingerprint(self):
        del self.values[m.IDENTITY["rom_fingerprint"]]
        with self.assertRaises(ValueError): m.collect(self.probe,self.ref)

    def test_unavailable_inventory(self):
        self.values[m.MODULE_COMMAND]=None
        self.values[m.LOADED_COMMAND]=None
        r=m.collect(self.probe,self.ref)["evidence"]
        self.assertEqual(r["module_inventory"]["status"],"unavailable")
        self.assertEqual(r["loaded_modules"]["status"],"unavailable")

    def test_unavailable_hash(self):
        rows=root_rows()+["FILE\t/vendor/lib/modules/foo.ko\tunavailable"]
        self.assertIsNone(m.module_rows("\n".join(rows))["files"][0]["sha256"])

    def test_nested_module_path(self):
        path="/vendor_dlkm/lib/modules/5.10.256-gki/kernel/drivers/soc/foo.ko.xz"
        rows=root_rows()+["FILE\t"+path+"\t"+"b"*64]
        result=m.module_rows("\n".join(rows))
        self.assertEqual(result["status"],"observed")
        self.assertEqual(result["files"][0]["path"],path)

    def test_bad_path_digest_duplicate(self):
        for extra in ("FILE\t/data/foo.ko\t"+"a"*64,
                      "FILE\t/vendor/lib/modules/foo.ko\tbad",
                      "FILE\t/vendor/lib/modules/sub/../foo.ko\t"+"a"*64,
                      "FILE\t/vendor/lib/modules/sub/not-a-module.txt\t"+"a"*64):
            with self.assertRaises(ValueError): m.module_rows("\n".join(root_rows()+[extra]))
        row="FILE\t/vendor/lib/modules/foo.ko\t"+"a"*64
        with self.assertRaises(ValueError): m.module_rows("\n".join(root_rows()+[row,row]))

    def test_partial_recursive_scan(self):
        rows=root_rows()
        rows=[line.replace("SCAN\t/vendor/lib/modules\tcomplete",
                           "SCAN\t/vendor/lib/modules\tunavailable") for line in rows]
        result=m.module_rows("\n".join(rows))
        self.assertEqual(result["status"],"partial")
        self.assertEqual(result["scans"]["/vendor/lib/modules"],"unavailable")

    def test_missing_scan(self):
        rows=[line for line in root_rows()
              if line != "SCAN\t"+m.ROOTS[-1]+"\tcomplete"]
        with self.assertRaises(ValueError): m.module_rows("\n".join(rows))

    def test_incomplete_roots(self):
        with self.assertRaises(ValueError): m.module_rows("\n".join(root_rows()[:-1]))

    def test_changed_identity(self):
        seen=0
        def changing(cmd,timeout=15):
            nonlocal seen
            if cmd==m.IDENTITY["kernel_release"]:
                seen+=1
                return "5.10.272" if seen>1 else self.values[cmd]
            return self.probe(cmd,timeout)
        with self.assertRaises(ValueError): m.collect(changing,self.ref)

    def test_loaded_names_only(self):
        with self.assertRaises(ValueError): m.loaded_rows("foo 123 0 - Live 0x1234")
        self.assertEqual(m.loaded_rows("")["names"],[])


if __name__=="__main__":
    unittest.main()
