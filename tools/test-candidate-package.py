# SPDX-License-Identifier: GPL-2.0-only
import importlib.util
import json
import struct
from pathlib import Path
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("package", Path(__file__).with_name("verify-candidate-package.py"))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.source = {"id": 12, "head_sha": "a"*40, "status": "completed", "conclusion": "success"}
        for name in m.FILES:
            (self.root/name).write_text(name)
        (self.root/"project-commit.txt").write_text(self.source["head_sha"]+"\n")
        (self.root/"Image").write_bytes(struct.pack("<II6QII", 0, 0, 0, 128, 10, 0, 0, 0, m.arm64.MAGIC, 0) + bytes(64))
        image = m.digest(self.root/"Image")
        (self.root/"image-layout.json").write_text(json.dumps(m.arm64.read(self.root/"Image")))
        self.comparison = {"lane": "thinlto_research", "release_ready": False, "screen_passed": True,
                           "config_bytes_verified": True, "candidate_image_sha256": image,
                           "candidate_config_sha256": m.digest(self.root/"resolved.config"),
                           "candidate_full_config_sha256": m.digest(self.root/"full.config"),
                           "exports": {"candidate_sha256": m.digest(self.root/"Module.symvers")}}
        self.seal()

    def seal(self):
        (self.root/"SHA256SUMS").write_text("".join(m.digest(self.root/n)+"  "+n+"\n" for n in sorted(m.FILES)))

    def verify(self):
        return m.verify(self.root, self.comparison, self.source)

    def test_pass(self):
        self.assertTrue(self.verify()["paired_package_verified"])
        self.assertFalse(self.verify()["release_ready"])

    def test_modified_image(self):
        (self.root/"Image").write_text("changed")
        with self.assertRaisesRegex(ValueError, "checksum mismatch"):
            self.verify()

    def test_resealed_image(self):
        (self.root/"Image").write_text("changed")
        self.seal()
        with self.assertRaisesRegex(ValueError, "Image differs"):
            self.verify()

    def test_wrong_commit(self):
        self.source["head_sha"] = "b"*40
        with self.assertRaisesRegex(ValueError, "commit mismatch"):
            self.verify()

    def test_legacy(self):
        self.comparison["config_bytes_verified"] = False
        with self.assertRaises(ValueError):
            self.verify()

    def test_symlink(self):
        (self.root/"Image").unlink()
        (self.root/"Image").symlink_to(self.root/"LICENSE")
        with self.assertRaises(ValueError):
            self.verify()

    def test_extra_file(self):
        (self.root/"boot.img").touch()
        with self.assertRaises(ValueError):
            self.verify()

    def test_resealed_layout(self):
        path = self.root/"image-layout.json"
        layout = json.loads(path.read_text())
        layout["page_bytes"] = 16384
        path.write_text(json.dumps(layout))
        self.seal()
        with self.assertRaisesRegex(ValueError, "layout report mismatch"):
            self.verify()

    def test_invalid_image_with_matching_hashes(self):
        (self.root/"Image").write_bytes(bytes(128))
        self.comparison["candidate_image_sha256"] = m.digest(self.root/"Image")
        self.seal()
        with self.assertRaisesRegex(ValueError, "not a decompressed ARM64 Image"):
            self.verify()

    def test_wrong_exports(self):
        self.comparison["exports"]["candidate_sha256"] = "0"*64
        with self.assertRaisesRegex(ValueError, "exports differ"):
            self.verify()


if __name__ == "__main__":
    unittest.main()
