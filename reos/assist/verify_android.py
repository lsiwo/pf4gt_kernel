#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Verify Android AArch64 PIE metadata. Static checks do not prove execution."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import sys

ALLOWED = {"libc.so","libm.so","libdl.so","liblog.so","libandroid.so"}
PAGE = 16384

def require(ok, message):
    if not ok:
        raise ValueError(message)

def inspect(raw, dynamic):
    require(len(raw)>=64 and raw[:7]==b"\x7fELF\x02\x01\x01","not little-endian ELF64")
    etype,machine,version,entry,phoff,_,_,ehsize,phentsize,phnum,_,_,_=struct.unpack_from("<HHIQQQIHHHHHH",raw,16)
    require(etype==3 and machine==183 and version==1 and entry!=0,"not AArch64 PIE")
    require(ehsize==64 and phentsize==56 and 0<phnum<=128 and phoff+phnum*phentsize<=len(raw),"invalid program headers")
    interp=[]
    loads=[]
    for i in range(phnum):
        typ,flags,off,va,_,filesz,memsz,align=struct.unpack_from("<IIQQQQQQ",raw,phoff+i*phentsize)
        require(off<=len(raw) and filesz<=len(raw)-off,"segment outside file")
        if typ==3:
            interp.append(raw[off:off+filesz])
        if typ==1:
            require(filesz<=memsz and align>=PAGE and align&(align-1)==0 and (va-off)%align==0,"LOAD is not 16 KiB compatible")
            require(flags&3!=3,"writable executable segment")
            loads.append(align)
    require(interp==[b"/system/bin/linker64\x00"],"not Android dynamic linker")
    require(bool(loads),"missing LOAD segments")
    needed=re.findall(r"\(NEEDED\).*?\[([^\]\r\n]+)\]",dynamic)
    require("libc.so" in needed and set(needed)<=ALLOWED,"unexpected shared dependencies")
    require(not re.search(r"\((?:RPATH|RUNPATH|TEXTREL)\)",dynamic),"unexpected dynamic search path or TEXTREL")
    return {"architecture":"aarch64","elf":"ELF64 PIE","interpreter":"/system/bin/linker64","load_alignments":loads,
            "needed":sorted(set(needed)),"sha256":hashlib.sha256(raw).hexdigest(),
            "android_runtime_tested":False,"release_ready":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("binary",type=Path)
    p.add_argument("readelf",type=Path)
    a=p.parse_args()
    try:
        require(a.binary.stat().st_size<=128*1024*1024,"oversized binary")
        r=inspect(a.binary.read_bytes(),a.readelf.read_text())
    except (OSError,ValueError,struct.error) as e:
        p.exit(2,"ELF verification failed: "+str(e)+"\n")
    print(json.dumps(r,indent=2))
    return 0
if __name__=="__main__":
    sys.exit(main())
