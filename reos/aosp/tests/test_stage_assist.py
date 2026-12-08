# SPDX-License-Identifier: Apache-2.0
import hashlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
import zipfile

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import stage_assist as m

def entry(name,raw):
    return {"name":name,"size":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}

class Tests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.product=self.root/"vendor/lsiwo/reos"
        (self.product/"apps/ReShell").mkdir(parents=True)
        (self.product/"reos_ingres.mk").touch()
        (self.product/"apps/ReShell/Android.bp").touch()
        self.archive=self.root/"fixture.zip"
        self.lib=b"synthetic JNI fixture"
        self.lic=b"synthetic license"
        self.native="lib/arm64-v8a/libreassist_jni.so"
        self.write_archive()
    def write_archive(self,extra=False):
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,"w") as z:
            z.writestr("AndroidManifest.xml",b"fixture")
            z.writestr("classes.dex",b"fixture")
            z.writestr(self.native,self.lib)
            if extra: z.writestr("lib/x86/libother.so",b"bad")
        apk=buf.getvalue()
        self.lock={"schema":1,"apk":dict(entry("ReAssist-debug.apk",apk),package="org.lsiwo.reos.assist"),
                   "jni":dict(entry(self.native,self.lib),path=self.native),
                   "license":entry("LLAMA-LICENSE",self.lic)}
        with zipfile.ZipFile(self.archive,"w") as z:
            z.writestr("ReAssist-debug.apk",apk)
            z.writestr("LLAMA-LICENSE",self.lic)
    def test_import(self):
        self.assertFalse(m.install(self.root,self.archive,self.lock)["release_ready"])
        self.assertTrue((self.product/"apps/ReAssist/ReAssist.apk").is_file())
    def test_no_overwrite(self):
        m.install(self.root,self.archive,self.lock)
        with self.assertRaisesRegex(ValueError,"overwrite"): m.install(self.root,self.archive,self.lock)
    def test_wrong_hash(self):
        self.lock["apk"]["sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"hash mismatch"): m.verify_archive(self.archive,self.lock)
    def test_wrong_native_hash(self):
        self.lock["jni"]["sha256"]="0"*64
        with self.assertRaisesRegex(ValueError,"hash mismatch"): m.verify_archive(self.archive,self.lock)
    def test_extra_native(self):
        self.write_archive(extra=True)
        with self.assertRaisesRegex(ValueError,"unexpected native"): m.verify_archive(self.archive,self.lock)
    def test_product_requires_assistant(self):
        self.assertIn("PRODUCT_PACKAGES += ReShell ReAssistPreview",(ROOT/"overlay/reos_ingres.mk").read_text())

if __name__=="__main__": unittest.main()
