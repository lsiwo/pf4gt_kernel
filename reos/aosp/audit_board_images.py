#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Conservative offline vendor_boot v4 and uncompressed DTBO v0 layout screen."""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

LIMITS={"vendor_boot":0x06000000,"dtbo":0x01800000}
def require(ok,msg):
    if not ok: raise ValueError(msg)
def sha(raw): return hashlib.sha256(raw).hexdigest()
def align(n,page): return (n+page-1)//page*page

def fdt(raw):
    require(len(raw)>=40,"short FDT")
    magic,total,so,st,ro,ver,last,_,szstrings,szstruct=struct.unpack_from(">10I",raw)
    require(magic==0xd00dfeed and 40<=total<=len(raw),"invalid FDT magic or size")
    require(ver==17 and last<=17,"unsupported FDT version")
    require(40<=so<=total and 40<=st<=total and 40<=ro<=total-16,"FDT offsets outside bounds")
    require(so%4==0 and ro%8==0 and szstruct<=total-so and szstrings<=total-st,"FDT block bounds")
    require(szstruct>=4 and (so+szstruct<=st or st+szstrings<=so),"FDT structure and strings overlap")
    return {"bytes":total,"sha256":sha(raw[:total])}

def vendor(raw):
    require(4096<=len(raw)<=LIMITS["vendor_boot"] and raw[:8]==b"VNDRBOOT","invalid vendor_boot")
    version,page,_,_,ram=struct.unpack_from("<5I",raw,8)
    require(version==4 and page==4096,"expected ingres vendor_boot v4 with 4 KiB pages")
    header,dtb=struct.unpack_from("<II",raw,2096)
    table,count,entry,config=struct.unpack_from("<4I",raw,2112)
    require(header==2128 and ram>0 and dtb>0,"invalid vendor boot header or missing section")
    require(0<count<=1024 and entry==108 and table==count*entry,"invalid ramdisk table")
    start=align(header,page)
    sections={}
    for name,size in (("ramdisk",ram),("dtb",dtb),("table",table),("bootconfig",config)):
        end=start+size
        require(end<=len(raw) and start+align(size,page)<=len(raw),"truncated "+name)
        sections[name]={"offset":start,"bytes":size,"sha256":sha(memoryview(raw)[start:end])}
        start+=align(size,page)
    fragments=[]
    for i in range(count):
        pos=sections["table"]["offset"]+i*entry
        size,off,kind=struct.unpack_from("<III",raw,pos)
        require(0<size<=ram and off<=ram-size,"ramdisk fragment outside bounds")
        require(kind in (0,1,2,3),"unknown ramdisk type")
        name=raw[pos+12:pos+44].split(b"\0",1)[0]
        require(all(32<=c<127 for c in name),"invalid ramdisk name")
        board=list(struct.unpack_from("<16I",raw,pos+44))
        fragments.append({"offset":off,"bytes":size,"type":kind,"name":name.decode("ascii"),"board_id":board,
                          "sha256":sha(memoryview(raw)[sections["ramdisk"]["offset"]+off:sections["ramdisk"]["offset"]+off+size])})
    ordered=sorted(fragments,key=lambda x:x["offset"])
    cursor=0
    for frag in ordered:
        require(frag["offset"]==cursor,"ramdisk fragments overlap or leave gaps")
        cursor+=frag["bytes"]
    require(cursor==ram,"ramdisk table does not cover payload")
    # Vendor DTB may contain multiple concatenated blobs. Screen the first header only.
    dtb_offset=sections["dtb"]["offset"]
    first=fdt(raw[dtb_offset:dtb_offset+dtb])
    return {"header_version":version,"page_bytes":page,"sections":sections,"fragments":fragments,
            "first_fdt":first,"layout_end":start,"trailing_bytes":len(raw)-start}

def dtbo(raw):
    require(32<=len(raw)<=LIMITS["dtbo"],"invalid dtbo size")
    magic,total,header,entry,count,offset,page,version=struct.unpack_from(">8I",raw)
    require(magic==0xd7b7ab1e and version==0,"unsupported DTBO magic/version (v0 only)")
    require(header==32 and entry==32 and 0<count<=1024 and page==4096,"unsupported table layout")
    require(header<=offset<=total<=len(raw) and count*entry<=total-offset,"invalid DTBO table bounds")
    end=offset+count*entry
    entries=[]
    for i in range(count):
        size,start,ident,rev,*custom=struct.unpack_from(">8I",raw,offset+i*entry)
        require(end<=start<=total and 40<=size<=total-start,"DTBO payload outside bounds")
        blob=fdt(raw[start:start+size])
        require(blob["bytes"]==size,"DTBO FDT size mismatch")
        entries.append({"offset":start,"bytes":size,"id":ident,"rev":rev,"custom":custom,"sha256":blob["sha256"]})
    # Identical shared payloads are valid; reject partial overlap.
    ranges=sorted(set((x["offset"],x["offset"]+x["bytes"]) for x in entries))
    require(all(a[1]<=b[0] for a,b in zip(ranges,ranges[1:])),"partially overlapping DTBO payloads")
    return {"version":version,"page_bytes":page,"entries":entries,"layout_end":total,"trailing_bytes":len(raw)-total}

def inspect(kind,raw):
    require(kind in LIMITS,"unknown partition type")
    payload=vendor(raw) if kind=="vendor_boot" else dtbo(raw)
    return {"partition":kind,"bytes":len(raw),"sha256":sha(raw),"layout":payload,
            "avb_footer_present":raw[-64:-60]==b"AVBf","release_ready":False,
            "scope":"Strict donor-oriented structural screen only; no DT node semantics, all DTBs, signatures, rollback, hardware or boot verification."}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("kind",choices=LIMITS)
    p.add_argument("image",type=Path)
    a=p.parse_args()
    try:
        require(a.image.is_file() and not a.image.is_symlink() and 0<a.image.stat().st_size<=LIMITS[a.kind],"invalid input file")
        with a.image.open("rb") as f: r=inspect(a.kind,f.read(LIMITS[a.kind]+1))
        print(json.dumps(r,indent=2))
    except (OSError,ValueError,struct.error) as e:
        p.exit(2,"Layout screen failed: "+str(e)+"\n")
if __name__=="__main__": main()
