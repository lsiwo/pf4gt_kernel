#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("thin", Path(__file__).with_name("build-510-thin.py"))
thin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(thin)

class ConfigTest(unittest.TestCase):
    def setUp(self):
        self.full = dict(thin.REQUIRED, CONFIG_LTO_CLANG_FULL="y", CONFIG_LTO_CLANG_THIN="n")
        self.thin = dict(thin.REQUIRED, CONFIG_LTO_CLANG_FULL="n", CONFIG_LTO_CLANG_THIN="y")

    def test_exact_delta(self):
        self.assertEqual(set(thin.verify(self.full, self.thin)), thin.MODE_KEYS)

    def test_cfi_disabled(self):
        self.thin["CONFIG_CFI_CLANG"] = "n"
        with self.assertRaises(ValueError): thin.verify(self.full, self.thin)

    def test_permissive(self):
        self.thin["CONFIG_CFI_PERMISSIVE"] = "y"
        with self.assertRaises(ValueError): thin.verify(self.full, self.thin)

    def test_scs(self):
        self.thin["CONFIG_SHADOW_CALL_STACK"] = "n"
        with self.assertRaises(ValueError): thin.verify(self.full, self.thin)

    def test_thermal(self):
        self.thin["CONFIG_THERMAL"] = "n"
        with self.assertRaises(ValueError): thin.verify(self.full, self.thin)

    def test_unrelated_change(self):
        self.full["CONFIG_QCOM_KGSL"] = "m"
        self.thin["CONFIG_QCOM_KGSL"] = "y"
        with self.assertRaises(ValueError): thin.verify(self.full, self.thin)

    def test_unexpected_original_mode(self):
        with self.assertRaises(ValueError): thin.verify(self.thin, self.thin)

    def test_missing_protection(self):
        del self.thin["CONFIG_SECURITY_SELINUX"]
        with self.assertRaises(ValueError): thin.verify(self.full, self.thin)

    def test_added_key(self):
        self.thin["CONFIG_UNKNOWN"] = "y"
        with self.assertRaises(ValueError): thin.verify(self.full, self.thin)

if __name__ == "__main__":
    unittest.main()
