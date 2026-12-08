# SPDX-License-Identifier: Apache-2.0
import importlib.util
import json
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("power_probe",Path(__file__).resolve().parents[1]/"probe_power.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)
REF=json.loads(m.audit.LOCK.read_text())
def fixture():
    rows=[]
    for i,cpus in [(0,"0 1 2 3"),(4,"4 5 6"),(7,"7")]:
        for k,v in [("related_cpus",cpus),("scaling_available_frequencies","300000 1000000"),("scaling_cur_freq","300000"),("scaling_min_freq","300000"),("scaling_max_freq","1000000")]:
            rows.append(f"CPU\t/sys/devices/system/cpu/cpufreq/policy{i}/{k}\t{v}")
    for k,v in [("gpu_available_frequencies"," ".join(map(str,REF["gpu_frequency_sets_hz"][0]))),("gpuclk","220000000"),("min_gpuclk","220000000"),("max_gpuclk","818000000"),("gpubusy","3 10")]:
        rows.append(f"GPU\t/sys/class/kgsl/kgsl-3d0/{k}\t{v}")
    rows.extend(["THERMAL\t/sys/class/thermal/thermal_zone0/type\tcpu-0","THERMAL\t/sys/class/thermal/thermal_zone0/temp\t42500"])
    return "\n".join(rows)
class Tests(unittest.TestCase):
    def test_exact(self):
        r=m.parse(fixture())
        self.assertEqual(m.comparison(r,REF)["comparison"]["gpu_status"],"exact_base_set")
    def test_ddr_provider(self):
        prefix="DDR\t/sys/devices/system/cpu/bus_dcvs/DDR/"
        extra="\n".join(prefix+k+"\t"+v for k,v in [("available_frequencies","547000 768000"),("hw_min_freq","547000"),("hw_max_freq","768000"),("cur_freq","0")])
        r=m.parse(fixture()+"\n"+extra)
        self.assertEqual(r["ddr"]["cur_freq"],[0])
    def test_ddr_partial(self):
        with self.assertRaisesRegex(ValueError,"incomplete DDR"): m.parse(fixture()+"\nDDR\t/sys/devices/system/cpu/bus_dcvs/DDR/cur_freq\t0")
    def test_raw_thermal(self):
        self.assertEqual(m.parse(fixture())["thermal"][0]["temp"],42500)
    def test_unavailable(self):
        r=m.parse(fixture().replace("300000 1000000","unavailable"))
        self.assertEqual(m.comparison(r,REF)["status"],"incomplete_or_mismatched")
    def test_duplicates(self):
        with self.assertRaisesRegex(ValueError,"duplicate"): m.parse(fixture()+"\n"+fixture().splitlines()[0])
    def test_incomplete(self):
        with self.assertRaisesRegex(ValueError,"incomplete"): m.parse(fixture().rsplit("\n",1)[0])
    def test_wrong_path(self):
        with self.assertRaisesRegex(ValueError,"path"): m.parse(fixture().replace("/gpuclk","/arbitrary"))
    def test_bounds(self):
        with self.assertRaisesRegex(ValueError,"bounds"): m.parse(fixture().replace("300000 1000000","9000000"))
    def test_collect(self):
        values={v:"ingres" for v in m.rom.IDENTITY.values()}
        values[m.rom.IDENTITY["abi"]]="arm64-v8a"
        values[m.COMMAND]=fixture()
        r=m.collect(lambda cmd,timeout=15:values.get(cmd),REF)
        self.assertFalse(r["hardware_write_allowed"])
        self.assertFalse(r["release_ready"])
if __name__=="__main__": unittest.main()
