# SPDX-License-Identifier: Apache-2.0
import sys
import unittest
from pathlib import Path
import io
import zipfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import migration as m
DATA=b"/dev/block/by-name/metadata /metadata ext4 noatime wait,check\n/dev/block/by-name/userdata /data f2fs inlinecrypt wait,fileencryption=aes-256-xts:aes-256-cts:v2+wrappedkey_v0,keydirectory=/metadata/vold/metadata_encryption\n"
class Tests(unittest.TestCase):
    def source(self):
        le={"identity":{"device":"ingres","vendor_device":"ingres","android":"17","rom_fingerprint":"fixture/source"},
            "boot_properties":{"model":"21121210G","slot":"_a","platform":"taro","crypto_state":"encrypted","crypto_type":"file"},
            "duplicate_block_alias":False,"partitions":{n:{"status":"matches_donor_size"} for n in m.layout.NAMES}}
        lr={"evidence":le,"evidence_sha256":m.digest(m.canonical(le))}
        e={"layout":lr,"properties":{"build_id":"CP2A.260605.016","timestamp":"100","security_patch":"2026-06-05","virtual_ab":"true","ab_update":"true"},
           "fstab":m.fstab(DATA)}
        return {"schema":1,"device":"ingres","evidence":e,"evidence_sha256":m.digest(m.canonical(e))}
    def target(self):
        return {"fstab":m.fstab(DATA),"system":{"ro.build.version.release":"17","ro.build.id":"CP4A.261205.010","ro.build.fingerprint":"fixture/target","ro.build.date.utc":"101","ro.build.version.security_patch":"2026-12-05"}}
    def test_match_not_approval(self):
        r=m.compare(self.source(),self.target())
        self.assertTrue(r["static_migration_contract_matched"])
        self.assertFalse(r["data_preservation_verified"])
        self.assertFalse(r["release_ready"])
    def test_encryption_change(self):
        t=self.target()
        t["fstab"]["/data"]["fs_mgr"]["fileencryption"]="different"
        with self.assertRaisesRegex(ValueError,"encryption contract"): m.compare(self.source(),t)
    def test_timestamp(self):
        t=self.target()
        t["system"]["ro.build.date.utc"]="99"
        with self.assertRaisesRegex(ValueError,"downgrade"): m.compare(self.source(),t)
    def test_source_digest(self):
        s=self.source()
        s["evidence"]["properties"]["timestamp"]="0"
        with self.assertRaisesRegex(ValueError,"digest differs"): m.compare(s,self.target())
    def test_fstab_duplicate(self):
        with self.assertRaisesRegex(ValueError,"ambiguous"): m.fstab(DATA+DATA)
    def archive(self,extra="",image=False):
        b=io.BytesIO()
        with zipfile.ZipFile(b,"w") as z:
            z.writestr("META/misc_info.txt","ab_update=true\nvirtual_ab=true\nuse_dynamic_partitions=true\navb_enable=true\nsuper_partition_size=9126805504\ndynamic_partition_list="+" ".join(sorted(m.DYNAMIC))+"\n"+extra)
            z.writestr("META/ab_partitions.txt","\n".join(sorted(m.AB))+"\n")
            z.writestr("VENDOR/etc/fstab.qcom",DATA)
            z.writestr("SYSTEM/build.prop","ro.build.id=fixture\n")
            if image: z.writestr("IMAGES/userdata.img",b"fixture")
        return b
    def test_target(self):
        with zipfile.ZipFile(self.archive()) as z: self.assertEqual(set(m.inspect_target(z)["partitions"]),m.AB)
    def test_data_image(self):
        with zipfile.ZipFile(self.archive(image=True)) as z:
            with self.assertRaisesRegex(ValueError,"unexpected data"): m.inspect_target(z)
    def test_avb_flags(self):
        with zipfile.ZipFile(self.archive("avb_vbmeta_args=--flags 3\n")) as z:
            with self.assertRaisesRegex(ValueError,"unsafe AVB"): m.inspect_target(z)
if __name__=="__main__": unittest.main()
