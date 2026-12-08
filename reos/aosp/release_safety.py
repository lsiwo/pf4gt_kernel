# SPDX-License-Identifier: Apache-2.0
"""Conservative source-only screening. No Make evaluation, signing or device writes."""
import re
from pathlib import Path

BOARD_FILES=(
    "device/xiaomi/ingres/BoardConfig.mk",
    "device/xiaomi/sm8450-common/BoardConfigCommon.mk",
    "vendor/xiaomi/ingres/BoardConfigVendor.mk",
    "vendor/xiaomi/sm8450-common/BoardConfigVendor.mk",
)
PRODUCT_FILES=("device/xiaomi/ingres/lineage_ingres.mk", "vendor/lsiwo/reos/reos_ingres.mk")

def inspect(root):
    findings=[]
    def add(path,line,code):
        findings.append({"path":path,"line":line,"code":code})
    for path in BOARD_FILES+PRODUCT_FILES:
        p=root/path
        if not p.is_file():
            if path in BOARD_FILES: add(path,0,"board_source_missing")
            continue
        if p.stat().st_size>1024*1024:
            add(path,0,"source_too_large")
            continue
        # Handle ordinary Make continuations; never treat a clean text scan as proof.
        lines=[]
        carry=""
        first=1
        for n,line in enumerate(p.read_text(encoding="utf-8").splitlines(),1):
            line=line.split("#",1)[0].strip()
            if not carry: first=n
            if line.endswith("\\"):
                carry+=line[:-1]+" "
                continue
            lines.append((first,carry+line))
            carry=""
        if carry: add(path,first,"incomplete_make_continuation")
        for n,line in lines:
            m=re.match(r"^([A-Za-z0-9_]+)\s*[:+?]?=\s*(.*)$",line)
            if not m: continue
            key,value=m.groups()
            if key.startswith("BOARD_AVB") and "KEY_PATH" in key:
                if re.search(r"(^|[/\s])(?:testkey[^/\s]*|testkeys?|test)(?=[/\s]|$)",value,re.I):
                    add(path,n,"avb_test_key")
                elif not value or "$" in value:
                    add(path,n,"avb_key_requires_resolved_review")
            if key=="BOARD_AVB_ENABLE" and value!="true":
                add(path,n,"avb_not_explicitly_enabled")
            if key.startswith("BOARD_AVB") and "ARGS" in key:
                if "--flags" in value:
                    flags=re.findall(r"--flags(?:\s+|=)([^\s]+)",value)
                    if not flags or any(v not in ("0","0x0","0x00") for v in flags):
                        add(path,n,"avb_flags_nonzero_or_unresolved")
                if re.search(r"--(?:disable-verification|disable-verity)",value):
                    add(path,n,"avb_disable_argument")
            if key=="BOARD_KERNEL_CMDLINE" and re.search(r"(?<!\w)(?:selinux=0|androidboot\.selinux=permissive|enforcing=0)(?!\w)",value):
                add(path,n,"selinux_disabled_or_permissive")
            if key=="PRODUCT_BUILD_PROP_OVERRIDES" and ("BuildFingerprint=" in value or "BuildDesc=" in value):
                add(path,n,"donor_identity_requires_review")
            if key=="VENDOR_SECURITY_PATCH":
                add(path,n,"vendor_patch_level_requires_firmware_evidence")
    return {"findings":findings,"release_ready":False,
            "scope":"Static source screen only. Resolved AVB, signed image chain, vendor firmware, partition sizes, anti-rollback and device tests are mandatory even with no findings."}
