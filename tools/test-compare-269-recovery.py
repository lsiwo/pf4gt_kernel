#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Synthetic recovery comparator regression tests; not hardware evidence."""
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

spec = importlib.util.spec_from_file_location("paired", Path(__file__).with_name("compare-269-recovery.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

CONFIG = b"CONFIG_ARM64=y\nCONFIG_LTO_CLANG_FULL=y\n"
EXPORTS = b"0x01234567\tmodule_layout\tvmlinux\tEXPORT_SYMBOL\t\n0x12345678\tfoo\tvmlinux\tEXPORT_SYMBOL_GPL\t\n"
PATCH = (
    b"diff --git a/drivers/devfreq/governor_memlat.c b/drivers/devfreq/governor_memlat.c\n"
    b"diff --git a/drivers/thermal/qcom/msm_lmh_dcvs.c b/drivers/thermal/qcom/msm_lmh_dcvs.c\n"
    b"diff --git a/kernel/sched/cpufreq_schedutil.c b/kernel/sched/cpufreq_schedutil.c\n"
    b"diff --git a/kernel/sched/walt/cpufreq_walt.c b/kernel/sched/walt/cpufreq_walt.c\n"
)


class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.old = Path(self.tmp.name)/"baseline"
        self.new = Path(self.tmp.name)/"candidate"
        count, digest = m.build.canonical(CONFIG)
        lock = patch.dict(m.build.LOCK, {"config_count":count, "config_canonical_sha256":digest})
        lock.start()
        self.addCleanup(lock.stop)
        self.make(self.old, False)
        self.make(self.new, True)

    def seal(self, root):
        (root/"SHA256SUMS").write_text("".join(
            hashlib.sha256((root/name).read_bytes()).hexdigest()+"  "+name+"\n"
            for name in sorted(m.FILES)), encoding="ascii")

    def make(self, root, candidate):
        root.mkdir()
        image = struct.pack("<II6QII", 0x14000000, 0, 0, 4096, 2, 0, 0, 0, m.arm64.MAGIC, 0)
        image += b"candidate" if candidate else b"baseline"
        files = {
            "Image":image, "Module.symvers":EXPORTS, "System.map":b"00000000 T test\n",
            "resolved.config":CONFIG,
            "kernel.release":(m.build.LOCK["original_release"]+"\n").encode() if candidate else b"5.10.269-gki\n",
            "source.patch":PATCH if candidate else b"",
            "image-layout.json":json.dumps(m.arm64.inspect(image)).encode(),
            "project-commit.txt":b"a"*40+b"\n",
            "donor-commit.txt":m.build.LOCK["source_commit"].encode()+b"\n",
            "toolchain-commit.txt":m.build.LOCK["clang_tree"].encode()+b"\n",
            "KERNEL-COPYING":b"synthetic fixture\n", "LICENSE":b"synthetic fixture\n"
        }
        for name, value in files.items():
            (root/name).write_bytes(value)
        self.seal(root)

    def compare(self):
        return m.compare(self.old,self.new)

    def test_valid(self):
        r=self.compare()
        self.assertTrue(r["same_build_exports_identical"])
        self.assertTrue(r["candidate_release_matches_original"])
        self.assertFalse(r["release_ready"])

    def test_crc_change(self):
        (self.new/"Module.symvers").write_bytes(EXPORTS.replace(b"0x12345678",b"0x12345679"))
        self.seal(self.new)
        self.assertFalse(self.compare()["same_build_exports_identical"])

    def test_added_export(self):
        (self.new/"Module.symvers").write_bytes(EXPORTS+b"0x11111111\tnew\tvmlinux\tEXPORT_SYMBOL\t\n")
        self.seal(self.new)
        self.assertFalse(self.compare()["same_build_exports_identical"])

    def test_removed_export(self):
        (self.new/"Module.symvers").write_bytes(EXPORTS.splitlines(keepends=True)[0])
        self.seal(self.new)
        self.assertFalse(self.compare()["same_build_exports_identical"])

    def test_modified_binary(self):
        (self.new/"Image").write_bytes(b"corrupt")
        with self.assertRaisesRegex(ValueError,"hash mismatch"):
            self.compare()

    def test_resealed_wrong_layout(self):
        (self.new/"image-layout.json").write_text("{}")
        self.seal(self.new)
        with self.assertRaisesRegex(ValueError,"layout mismatch"):
            self.compare()

    def test_resealed_wrong_config(self):
        (self.new/"resolved.config").write_bytes(CONFIG+b"CONFIG_TEST=y\n")
        self.seal(self.new)
        with self.assertRaisesRegex(ValueError,"configuration mismatch"):
            self.compare()

    def test_mixed_project_revisions(self):
        (self.new/"project-commit.txt").write_bytes(b"b"*40+b"\n")
        self.seal(self.new)
        with self.assertRaisesRegex(ValueError,"different build project revisions"):
            self.compare()

    def test_extra_patch_file(self):
        (self.new/"source.patch").write_bytes(PATCH+b"diff --git a/other.c b/other.c\n")
        self.seal(self.new)
        with self.assertRaisesRegex(ValueError,"unexpected candidate changed file"):
            self.compare()

    def test_release_mismatch_is_reported(self):
        (self.new/"kernel.release").write_bytes(b"5.10.269-other\n")
        self.seal(self.new)
        r=self.compare()
        self.assertTrue(r["same_build_exports_identical"])
        self.assertFalse(r["candidate_release_matches_original"])
        self.assertFalse(r["release_ready"])

if __name__=="__main__":
    unittest.main()
