#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Read-only screen of a decompressed ARM64 Image header, not Android boot.img."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

MAX_IMAGE = 256 * 1024 * 1024
MAGIC = 0x644d5241

def require(condition, message):
    if not condition:
        raise ValueError(message)

def inspect(raw):
    require(64 <= len(raw) <= MAX_IMAGE, "invalid Image file size")
    code0, code1, offset, size, flags, r2, r3, r4, magic, pe = struct.unpack_from("<II6QII", raw)
    require(magic == MAGIC, "not a decompressed ARM64 Image")
    require(size >= 64, "missing or invalid modern effective Image size")
    require(not flags & ~15 and not (r2 or r3 or r4), "unsupported reserved fields")
    require(not flags & 1 and (flags >> 1) & 3 == 1, "expected little-endian 4K pages for ingres")
    require(offset <= (1 << 64)-1-size, "load extent overflow")
    if pe:
        require(raw[:2] == b"MZ" and 64 <= pe <= len(raw)-24
                and raw[pe:pe+4] == b"PE\0\0", "invalid PE signature or offset")
        require(struct.unpack_from("<H", raw, pe+4)[0] == 0xaa64, "expected ARM64 PE machine")
    return {"schema": 1, "sha256": hashlib.sha256(raw).hexdigest(),
            "file_bytes": len(raw), "effective_image_bytes": size,
            "file_minus_effective_bytes": len(raw)-size, "text_offset": offset,
            "flags": flags, "page_bytes": 4096, "little_endian": True,
            "relocatable_physical_placement": bool(flags & 8),
            "pe_offset": pe, "pe_signature_present": bool(pe),
            "release_ready": False,
            "scope": "Header and file hash only; effective memory size is not a file boundary. No boot image, PE integrity, DTB, signature, code, KMI or device validation."}

def read(path):
    require(path.is_file() and not path.is_symlink(), "invalid Image path")
    require(64 <= path.stat().st_size <= MAX_IMAGE, "invalid Image file size")
    with path.open("rb") as f:
        return inspect(f.read(MAX_IMAGE+1))

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("image", type=Path)
    p.add_argument("--reference", type=Path, help="compare another raw Image, not certify equivalence")
    a = p.parse_args()
    try:
        r = read(a.image)
        if a.reference:
            ref = read(a.reference)
            r["reference_sha256"] = ref["sha256"]
            r["header_differences"] = {k: [ref[k], r[k]] for k in
                ("text_offset", "flags", "effective_image_bytes", "file_bytes", "pe_offset")
                if ref[k] != r[k]}
    except (OSError, ValueError, struct.error) as exc:
        p.exit(2, "Image screen failed: " + str(exc) + "\n")
    print(json.dumps(r, indent=2))

if __name__ == "__main__":
    main()
