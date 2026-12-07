# SPDX-License-Identifier: GPL-2.0-only
import gzip
import importlib.util
from pathlib import Path
import struct
import unittest

spec = importlib.util.spec_from_file_location("extract", Path(__file__).with_name("extract-269-config.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Tests(unittest.TestCase):
    def setUp(self):
        self.config = b"CONFIG_ARM64=y\n"
        self.image = b"kernel" + b"IKCFG_ST" + gzip.compress(self.config) + b"IKCFG_ED"
        self.seal()

    def seal(self):
        header = bytearray(4096)
        struct.pack_into("<8s9I", header, 0, b"ANDROID!", len(self.image), 0, 0, 1584, 0, 0, 0, 0, 4)
        self.raw = bytes(header) + self.image
        self.lock = {"original_boot_sha256": m.sha(self.raw), "original_kernel_sha256": m.sha(self.image), "config_raw_sha256": m.sha(self.config)}

    def test_exact(self):
        self.assertEqual(m.extract(self.raw, self.lock), self.config)

    def test_modified_boot(self):
        with self.assertRaisesRegex(ValueError, "boot hash mismatch"):
            m.extract(self.raw+b"x", self.lock)

    def test_wrong_kernel_hash(self):
        self.lock["original_kernel_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "kernel hash mismatch"):
            m.extract(self.raw, self.lock)

    def test_wrong_config_hash(self):
        self.lock["config_raw_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "config hash mismatch"):
            m.extract(self.raw, self.lock)

    def test_duplicate_markers(self):
        self.image += b"IKCFG_ST"
        self.seal()
        with self.assertRaisesRegex(ValueError, "ambiguous"):
            m.extract(self.raw, self.lock)

    def test_extra_gzip_stream(self):
        self.image = b"IKCFG_ST" + gzip.compress(self.config) + gzip.compress(b"x") + b"IKCFG_ED"
        self.seal()
        with self.assertRaisesRegex(ValueError, "compressed config"):
            m.extract(self.raw, self.lock)


if __name__ == "__main__":
    unittest.main()
