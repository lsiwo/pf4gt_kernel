#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Re:ABI offline CRC comparison for uncompressed ARM64 little-endian modules."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct

WANTED = {"__versions", "__version_ext_crcs", "__version_ext_names"}

def require(ok, message):
    if not ok:
        raise ValueError(message)

def name(raw):
    s = raw.decode("ascii")
    require(bool(s) and len(s) <= 4096 and re.fullmatch(r"[A-Za-z0-9_.$]+", s),
            "invalid symbol name")
    return s

def elf_layout(raw):
    require(len(raw) >= 64 and raw[:7] == b"\x7fELF\x02\x01\x01",
            "expected ELF64 little-endian")
    h = struct.unpack_from("<16sHHIQQQIHHHHHH", raw)
    require(h[1:4] == (1, 183, 1) and h[8] == 64, "expected AArch64 ET_REL")
    off, entsize, count, strings = h[6], h[11], h[12], h[13]
    require(entsize == 64 and 0 < count < 0xff00 and 0 < strings < count
            and off >= 64 and off + count * entsize <= len(raw),
            "unsupported or invalid ELF section table")
    headers = [struct.unpack_from("<IIQQQQIIQQ", raw, off+i*entsize) for i in range(count)]
    def content(sh):
        require(sh[1] != 8 and sh[4] <= len(raw) and sh[5] <= len(raw)-sh[4],
                "invalid ELF section extent")
        return raw[sh[4]:sh[4]+sh[5]]
    require(headers[strings][1] == 3, "invalid section name table")
    names = content(headers[strings])
    return headers, content, names

def sections(raw):
    headers, content, names = elf_layout(raw)
    result = {}
    for sh in headers:
        start = sh[0]
        end = names.find(b"\0", start)
        require(start < len(names) and end >= start, "invalid section name")
        label = names[start:end].decode("ascii")
        if label in WANTED:
            require(label not in result and sh[1] == 1, "duplicate or invalid version section")
            result[label] = content(sh)
    return result

def undefined_symbols(raw):
    """Read final ET_REL SHT_SYMTAB, not modpost's pre-final-link inputs."""
    headers, content, _ = elf_layout(raw)
    tables = [sh for sh in headers if sh[1] == 2]
    require(len(tables) == 1, "expected one ELF symbol table")
    table = tables[0]
    link = table[6]
    require(0 < link < len(headers) and headers[link][1] == 3,
            "invalid symbol string table link")
    strings = content(headers[link])
    data = content(table)
    require(table[9] == 24 and len(data) >= 24 and len(data) % 24 == 0,
            "invalid ELF symbol record size")
    require(data[:24] == bytes(24), "invalid null symbol")
    result = {}
    for off in range(24, len(data), 24):
        index, info, other, section, value, size = struct.unpack_from("<IBBHQQ", data, off)
        require(section != 0xffff, "extended symbol section index unsupported")
        if section != 0:
            continue
        bind = info >> 4
        require(bind in (1, 2), "unsupported undefined symbol binding")
        end = strings.find(bytes(1), index)
        require(0 < index < len(strings) and end > index, "invalid undefined symbol name")
        symbol = name(strings[index:end])
        # Do not inherit modpost's pre-final-link exceptions: final ARM64
        # loader does not ignore __this_module or _GLOBAL_OFFSET_TABLE_.
        if bind == 1 or symbol not in result:
            result[symbol] = "strong" if bind == 1 else "weak"
    return result

def compare_imports(imports, records, exports):
    errors, warnings = [], []
    for symbol, binding in sorted(imports.items()):
        if symbol not in exports:
            item = {"symbol": symbol, "binding": binding,
                    "reason": "import_export_missing"}
            if binding == "weak" and symbol not in records:
                warnings.append(item)
            else:
                errors.append(item)
        elif symbol not in records:
            errors.append({"symbol": symbol, "binding": binding,
                           "reason": "import_crc_missing",
                           "owner": exports[symbol]["owner"]})
    return errors, warnings

def version_records(parts):
    basic, extended = {}, {}
    if "__versions" in parts:
        raw = parts["__versions"]
        require(len(raw)%64 == 0, "invalid basic modversion size")
        for off in range(0,len(raw),64):
            crc, field = struct.unpack_from("<Q56s",raw,off)
            n, sep, padding = field.partition(b"\0")
            require(sep and not any(padding) and crc <= 0xffffffff, "invalid basic version record")
            symbol = name(n)
            require(symbol not in basic, "duplicate basic version record")
            basic[symbol] = crc
    present = {"__version_ext_crcs", "__version_ext_names"} & parts.keys()
    if present:
        require(len(present)==2, "incomplete extended modversions")
        crcs = parts["__version_ext_crcs"]
        names = parts["__version_ext_names"]
        require(len(crcs)%4 == 0 and names.endswith(b"\0"), "invalid extended version table")
        count = len(crcs)//4
        require(count > 0, "empty extended version table")
        # C string initializer can append one terminal NUL beyond explicit symbol terminators.
        fields = names.split(b"\0")
        require(fields[-1] == b"", "unterminated names")
        fields.pop()
        if len(fields)==count+1 and fields[-1]==b"":
            fields.pop()
        require(len(fields)==count, "extended names/CRC count mismatch")
        for n,(crc,) in zip(fields, struct.iter_unpack("<I",crcs)):
            symbol=name(n)
            require(symbol not in extended, "duplicate extended version record")
            extended[symbol]=crc
        for symbol,crc in basic.items():
            require(extended.get(symbol)==crc, "basic/extended version disagreement")
    records=extended if present else basic
    require("module_layout" in records, "missing module_layout version")
    return records

def symvers(raw):
    exports={}
    for i,line in enumerate(raw.splitlines(),1):
        if not line.strip():
            continue
        fields=line.split("\t")
        require(len(fields)==5, f"invalid Module.symvers line {i}")
        crc,symbol,owner,kind,namespace=fields
        require(re.fullmatch(r"0x[0-9a-fA-F]{8}",crc) and owner
                and kind in ("EXPORT_SYMBOL","EXPORT_SYMBOL_GPL"), f"invalid export line {i}")
        name(symbol.encode("ascii"))
        require(symbol not in exports, "ambiguous exported symbol: "+symbol)
        exports[symbol]={"crc":int(crc,16),"owner":owner,"kind":kind,"namespace":namespace}
    require("module_layout" in exports, "Module.symvers lacks module_layout")
    require(exports["module_layout"]["owner"]=="vmlinux", "module_layout must be kernel-owned")
    return exports

def compare(records,exports):
    errors=[]
    for symbol,crc in sorted(records.items()):
        if symbol not in exports:
            errors.append({"symbol":symbol,"reason":"export_missing"})
        elif crc!=exports[symbol]["crc"]:
            errors.append({"symbol":symbol,"reason":"crc_mismatch",
                           "module_crc":f"0x{crc:08x}","export_crc":f"0x{exports[symbol]['crc']:08x}"})
    return errors

def inspect(root, symvers_path, check_imports=False):
    root=root.resolve()
    require(root.is_dir(), "module root missing")
    raw=symvers_path.read_bytes()
    exports=symvers(raw.decode("utf-8"))
    results=[]
    for path in sorted(root.rglob("*.ko")):
        require(path.is_file() and not path.is_symlink() and path.resolve().is_relative_to(root),
                "unsafe module path")
        data=path.read_bytes()
        row={"file":str(path.relative_to(root)),"sha256":hashlib.sha256(data).hexdigest()}
        try:
            records=version_records(sections(data))
            row.update(recorded_symbols=len(records),errors=compare(records,exports))
            if check_imports:
                imports=undefined_symbols(data)
                errors,warnings=compare_imports(imports,records,exports)
                row["errors"].extend(errors)
                row.update(undefined_symbols=len(imports),
                           strong_imports=sum(b=="strong" for b in imports.values()),
                           warnings=warnings)
        except (ValueError,struct.error) as exc:
            row.update(recorded_symbols=0,errors=[{"reason":"invalid_module","detail":str(exc)}])
        results.append(row)
    require(bool(results), "empty module inventory")
    require(not any(root.rglob("*.ko.xz")) and not any(root.rglob("*.ko.zst"))
            and not any(root.rglob("*.ko.gz")), "compressed module inventory unsupported")
    return {"ok":all(not x["errors"] for x in results),
            "symvers_sha256":hashlib.sha256(raw).hexdigest(),"modules":results,
            "check_imports":check_imports,
            "scope":("recorded CRC and undefined symbol inventory; provider loading, KMI allowlist, signatures or boot not validated"
                     if check_imports else "recorded CRC entries only; not all undefined symbols, provider loading, KMI allowlist, signatures or boot"),
            "release_ready":False}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--modules",required=True,type=Path)
    p.add_argument("--symvers",required=True,type=Path)
    p.add_argument("--check-imports",action="store_true",help="strict final ELF import coverage check")
    a=p.parse_args()
    try:
        report=inspect(a.modules,a.symvers,a.check_imports)
    except (ValueError,OSError,struct.error) as exc:
        p.exit(2,"Invalid evidence: "+str(exc)+"\n")
    print(json.dumps(report,indent=2))
    return 0 if report["ok"] else 1

if __name__=="__main__":
    raise SystemExit(main())
