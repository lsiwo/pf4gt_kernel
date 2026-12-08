#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Read-only, deliberately narrow AVB boot hash-footer audit. Not signature verification."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import sys

ROOT=Path(__file__).resolve().parents[2]
spec=importlib.util.spec_from_file_location("boot",ROOT/"tools/audit-android-boot.py")
boot=importlib.util.module_from_spec(spec)
spec.loader.exec_module(boot)

def require(ok,msg):
    if not ok: raise ValueError(msg)

def inspect(raw):
    layout=boot.inspect(raw)
    result={"layout":layout,"footer_present":False,"payload_hash_matches":None,
            "signature_verified":False,"trusted_key_verified":False,
            "external_chain_verified":False,"release_ready":False,
            "scope":"Local boot hash descriptor only; no trusted signature, chain, rollback or loader verification."}
    if raw[-64:-60]!=b"AVBf":
        result["blockers"]=["missing_avb_footer","external_chain_unverified"]
        return result
    result["footer_present"]=True
    major,minor,original,offset,size=struct.unpack_from(">IIQQQ",raw,len(raw)-60)
    require((major,minor)==(1,0) and not any(raw[-28:]),"unsupported or malformed footer")
    require(layout["layout_end"]<=original<=offset and 256<=size<=1024*1024 and offset+size<=len(raw)-64,
            "invalid footer bounds")
    h=raw[offset:offset+256]
    require(h[:4]==b"AVB0","missing vbmeta header")
    lib_major,lib_minor=struct.unpack_from(">II",h,4)
    auth,aux,algorithm=struct.unpack_from(">QQI",h,12)
    require(lib_major==1 and auth%64==0 and aux%64==0 and 256+auth+aux==size,"invalid vbmeta block sizes")
    ho,hs,so,ss,ko,ks,mo,ms,do,ds=struct.unpack_from(">10Q",h,32)
    rollback,flags,location=struct.unpack_from(">QII",h,112)
    require(all(o<=limit and n<=limit-o for o,n,limit in
            ((ho,hs,auth),(so,ss,auth),(ko,ks,aux),(mo,ms,aux),(do,ds,aux))),"vbmeta field exceeds block")
    if algorithm==0:
        require(auth==0 and hs==0 and ss==0 and ks==0,"invalid unsigned vbmeta")
    else:
        require(auth>0 and hs>0 and ss>0 and ks>0,"signed metadata missing fields")
    pos=offset+256+auth+do
    end=pos+ds
    hashes=[]
    tags=[]
    while pos<end:
        require(end-pos>=16,"truncated descriptor")
        tag,n=struct.unpack_from(">QQ",raw,pos)
        require(n%8==0 and n<=end-pos-16,"invalid descriptor bounds")
        tags.append(tag)
        require(len(tags)<=4096,"too many descriptors")
        if tag==2:
            require(n>=116,"short hash descriptor")
            image,alg,nm,sl,dl,dflags=struct.unpack_from(">Q32sIIII",raw,pos+16)
            start=pos+132
            require(nm+sl+dl<=n-116 and 0<nm<=64 and sl<=1024 and dl<=64,"invalid hash descriptor lengths")
            require(not any(raw[pos+72:pos+132]),"nonzero reserved descriptor bytes")
            name=raw[start:start+nm]
            if name==b"boot":
                require(image==original,"boot descriptor does not cover original payload")
                require(alg in (b"sha256"+bytes(26),b"sha512"+bytes(26)),"unsupported boot hash algorithm")
                kind=alg.split(b"\0",1)[0].decode("ascii")
                digest=hashlib.new(kind)
                require(dl==digest.digest_size,"missing or incorrect digest length")
                digest.update(raw[start+nm:start+nm+sl])
                digest.update(memoryview(raw)[:image])
                observed=raw[start+nm+sl:start+nm+sl+dl]
                hashes.append({"algorithm":kind,"bytes":image,"flags":dflags,
                               "matches":digest.digest()==observed})
        pos+=16+n
    require(len(hashes)==1,"expected exactly one boot hash descriptor")
    entry=hashes[0]
    blockers=["external_chain_unverified","rollback_unverified","device_boot_unverified","trusted_signature_unverified"]
    if algorithm==0: blockers.append("embedded_vbmeta_unsigned")
    if flags!=0: blockers.append("vbmeta_flags_nonzero")
    if entry["flags"]!=0: blockers.append("boot_descriptor_flags_require_review")
    if not entry["matches"]: blockers.append("payload_digest_mismatch")
    result.update(original_image_bytes=original,vbmeta_offset=offset,vbmeta_bytes=size,
                  required_libavb=[lib_major,lib_minor],algorithm_type=algorithm,
                  rollback_index=rollback,rollback_index_location=location,vbmeta_flags=flags,
                  descriptor_tags=tags,boot_hash=entry,payload_hash_matches=entry["matches"],
                  blockers=blockers)
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("image",type=Path)
    a=p.parse_args()
    try:
        require(a.image.is_file() and not a.image.is_symlink(),"invalid file")
        require(boot.PAGE<=a.image.stat().st_size<=boot.MAX_IMAGE,"image outside size limit")
        with a.image.open("rb") as f: r=inspect(f.read(boot.MAX_IMAGE+1))
        print(json.dumps(r,indent=2))
    except (OSError,ValueError,struct.error) as e:
        p.exit(2,"AVB screen failed: "+str(e)+"\n")
    # Any structurally valid but unsigned/untrusted image is still research only.
    return 0 if r["payload_hash_matches"] is True else 1

if __name__=="__main__": sys.exit(main())
