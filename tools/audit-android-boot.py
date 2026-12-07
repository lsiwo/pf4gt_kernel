#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read-only Android boot.img v3/v4 layout screen, not AVB verification."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

PAGE = 4096
MAX_IMAGE = 256 * 1024 * 1024
HEADER_SIZE = {3: 1580, 4: 1584}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def align(size):
    return (size + PAGE - 1) // PAGE * PAGE


def inspect(raw):
    require(PAGE <= len(raw) <= MAX_IMAGE, "invalid boot image size")
    require(raw[:8] == b"ANDROID!", "not an Android boot image")
    kernel, ramdisk, os_version, header, *reserved, version = struct.unpack_from("<9I", raw, 8)
    require(version in HEADER_SIZE and header == HEADER_SIZE[version], "unsupported boot header")
    require(not any(reserved), "nonzero reserved header fields")
    require(kernel > 0, "no kernel: init_boot or unsupported image")
    signature = struct.unpack_from("<I", raw, 1580)[0] if version == 4 else 0
    offset = PAGE
    sections = {}
    view = memoryview(raw)
    for name, size in (("kernel", kernel), ("ramdisk", ramdisk), ("boot_signature", signature)):
        if not size:
            sections[name] = None
            continue
        end = offset + size
        padded_end = offset + align(size)
        require(padded_end <= len(raw), "truncated or unpadded section: " + name)
        sections[name] = {"offset": offset, "bytes": size,
                          "sha256": hashlib.sha256(view[offset:end]).hexdigest()}
        offset = padded_end
    return {"schema": 1, "header_version": version, "header_bytes": header,
            "page_bytes": PAGE, "os_version_raw": os_version,
            "image_bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest(),
            "sections": sections, "layout_end": offset, "trailing_bytes": len(raw)-offset,
            "release_ready": False,
            "scope": "Layout and hashes only; trailing bytes uninterpreted. No signature, AVB, vendor_boot, init_boot, DTB, KMI or device boot validation."}


def read(path):
    require(path.is_file() and not path.is_symlink(), "invalid boot image path")
    require(PAGE <= path.stat().st_size <= MAX_IMAGE, "invalid boot image size")
    with path.open("rb") as f:
        return inspect(f.read(MAX_IMAGE + 1))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", type=Path)
    a = p.parse_args()
    try:
        print(json.dumps(read(a.image), indent=2))
    except (OSError, ValueError, struct.error) as exc:
        p.exit(2, "Boot layout screen failed: " + str(exc) + "\n")


if __name__ == "__main__":
    main()
