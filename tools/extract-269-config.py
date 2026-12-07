#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Extract exact, hash-locked local original config; never modify boot.img."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import zlib

LOCK = Path(__file__).resolve().parents[1] / "sources/ingres-boot-recovery.lock.json"
MAX_BOOT = 256 * 1024 * 1024
MAX_CONFIG = 8_000_000


def require(ok, message):
    if not ok:
        raise ValueError(message)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def extract(raw, lock):
    require(4096 <= len(raw) <= MAX_BOOT, "invalid boot size")
    require(sha(raw) == lock["original_boot_sha256"], "original boot hash mismatch")
    magic, kernel, ramdisk, os_version, header, *reserved, version = struct.unpack_from("<8s9I", raw)
    require(magic == b"ANDROID!" and version == 4 and header == 1584 and not any(reserved), "unexpected boot header")
    require(0 < kernel <= len(raw)-4096, "invalid kernel extent")
    image = raw[4096:4096+kernel]
    require(sha(image) == lock["original_kernel_sha256"], "original kernel hash mismatch")
    start = image.find(b"IKCFG_ST")
    end = image.find(b"IKCFG_ED", start+8)
    require(start >= 0 and end > start+8 and image.count(b"IKCFG_ST") == 1 and image.count(b"IKCFG_ED") == 1, "ambiguous config markers")
    decoder = zlib.decompressobj(16+zlib.MAX_WBITS)
    config = decoder.decompress(image[start+8:end], MAX_CONFIG+1)
    require(len(config) <= MAX_CONFIG and decoder.eof and not decoder.unused_data and not decoder.unconsumed_tail, "invalid or oversized compressed config")
    require(sha(config) == lock["config_raw_sha256"], "original config hash mismatch")
    return config


def read(path, lock):
    require(path.is_file() and not path.is_symlink(), "invalid boot path")
    with path.open("rb") as f:
        return extract(f.read(MAX_BOOT+1), lock)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("boot", type=Path)
    p.add_argument("config", type=Path)
    a = p.parse_args()
    try:
        config = read(a.boot, json.loads(LOCK.read_text()))
        with a.config.open("xb") as f:
            f.write(config)
    except (ValueError, OSError, KeyError, zlib.error, struct.error) as exc:
        p.exit(2, "Original config extraction failed: " + str(exc) + "\n")
    print("Verified original config SHA256:", sha(config))


if __name__ == "__main__":
    main()
