# SPDX-License-Identifier: GPL-2.0-only
import hashlib
import importlib.util
from pathlib import Path
import struct
import unittest

spec = importlib.util.spec_from_file_location("boot", Path(__file__).with_name("audit-android-boot.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


def sample(version=4, kernel=b"kernel", ramdisk=b"ramdisk", signature=b"signature"):
    header = bytearray(m.PAGE)
    struct.pack_into("<8s9I", header, 0, b"ANDROID!", len(kernel), len(ramdisk), 0,
                     m.HEADER_SIZE[version], 0, 0, 0, 0, version)
    if version == 4:
        struct.pack_into("<I", header, 1580, len(signature))
    else:
        signature = b""
    def pad(raw):
        return raw + bytes(m.align(len(raw))-len(raw))
    return bytes(header) + pad(kernel) + pad(ramdisk) + pad(signature)


class Tests(unittest.TestCase):
    def test_v3(self):
        r = m.inspect(sample(3))
        self.assertEqual(r["header_version"], 3)
        self.assertIsNone(r["sections"]["boot_signature"])
        self.assertFalse(r["release_ready"])

    def test_v4(self):
        r = m.inspect(sample())
        self.assertEqual(r["sections"]["ramdisk"]["offset"], 8192)
        self.assertEqual(r["sections"]["boot_signature"]["offset"], 12288)
        self.assertEqual(r["sections"]["kernel"]["sha256"], hashlib.sha256(b"kernel").hexdigest())

    def test_empty_ramdisk(self):
        r = m.inspect(sample(ramdisk=b"", signature=b""))
        self.assertIsNone(r["sections"]["ramdisk"])
        self.assertIsNone(r["sections"]["boot_signature"])

    def test_trailing(self):
        r = m.inspect(sample() + b"opaque")
        self.assertEqual(r["trailing_bytes"], 6)
        self.assertFalse(r["release_ready"])

    def test_truncated(self):
        with self.assertRaises(ValueError):
            m.inspect(sample()[:-1])

    def test_invalid_magic(self):
        with self.assertRaises(ValueError):
            m.inspect(b"VNDRBOOT" + sample()[8:])

    def test_bad_header(self):
        raw = bytearray(sample())
        struct.pack_into("<I", raw, 20, 1580)
        with self.assertRaises(ValueError):
            m.inspect(raw)

    def test_reserved(self):
        raw = bytearray(sample())
        struct.pack_into("<I", raw, 24, 1)
        with self.assertRaises(ValueError):
            m.inspect(raw)

    def test_no_kernel(self):
        with self.assertRaises(ValueError):
            m.inspect(sample(kernel=b""))

    def test_oversized_section(self):
        raw = bytearray(sample())
        struct.pack_into("<I", raw, 8, 0xffffffff)
        with self.assertRaises(ValueError):
            m.inspect(raw)


if __name__ == "__main__":
    unittest.main()
