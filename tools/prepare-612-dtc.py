#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Prepare a narrow DTC Bzlmod adapter in a dedicated research workspace."""
import argparse
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

DTC = "external/qcom-dtc"
KLEAF = "build/kernel"
DTC_REV = "c1197f56b8f468effbbf5e79feae353c4280e2ea"
KLEAF_REV = "7cc82bb665d799bcb36a9a06aee8c169af98725d"
ORIGINAL = KLEAF + "/kleaf/bzlmod/bazel.MODULE.bazel"
STAGE = "rekernel_dtc_adapter"
TARGETS = ("libfdt", "dtc", "fdtget", "fdtput", "fdtdump", "fdtoverlay")
EXPORTS = ("libfdt/fdt.h", "libfdt/libfdt.h", "libfdt/libfdt_env.h")

def adapt_generators(src):
    """Use the pinned Kleaf toolchain, not the newer donor's bootstrap package."""
    prefix = "@kleaf//build/kernel/kleaf/bootstrap_hermetic_tools:"
    specs = {"dtc_lexer_srcs": ("flex",), "dtc_parser_srcs": ("bison",),
             "version_gen_header": ("sed", "sed")}
    for rule, expected in specs.items():
        pattern = r'(?ms)^genrule\(\n    name = "' + rule + r'",\n.*?^\)'
        def change(m):
            body = m[0]
            # Require the known explicit tool references and exact command uses.
            calls = re.findall(r'\$\(execpath ' + re.escape(prefix) + r'([a-z]+)\)', body)
            if tuple(calls) != expected:
                raise ValueError("unexpected generator command: " + rule)
            body, n = re.subn(r'(?ms)^    tools = \[.*?\],\n', '', body)
            if n != 1:
                raise ValueError("unexpected generator tool list: " + rule)
            body = body.replace("export PATH= ; ", "").replace("        export PATH=\n", "")
            body = re.sub(r'\$\(execpath ' + re.escape(prefix) + r'([a-z]+)\)', r'\1', body)
            if prefix in body or "export PATH=" in body:
                raise ValueError("stale bootstrap or PATH reset: " + rule)
            return "hermetic_genrule" + body[len("genrule"):]
        src, n = re.subn(pattern, change, src)
        if n != 1:
            raise ValueError("missing generator: " + rule)
    if prefix in src:
        raise ValueError("unexpected remaining bootstrap references")
    return 'load("@kleaf//build/kernel/kleaf:hermetic_tools.bzl", "hermetic_genrule")\n' + src

def adapt_build(src):
    # Preserve donor inputs, outputs and generation logic; adapt toolchain only.
    src = adapt_generators(src)
    if any(x not in src for x in ('name = "version_gen_header"', '"version_gen.h"',
                                  'name = "dtc_lexer_srcs"', 'name = "dtc_parser_srcs"')):
        raise ValueError("unexpected upstream generation rules")
    if any(f'name = "{name}"' in src for name in ("dtc_gen", "fdtoverlaymerge")):
        raise ValueError("unexpected existing Qualcomm targets")
    for name in TARGETS:
        pattern = r'(?ms)(^cc_(?:binary|library)\(\n    name = "' + name + r'",\n)(.*?)(^\)\s*$)'
        def change(m):
            body = m[2]
            body = re.sub(r'(?m)^    visibility = \[\n(?:        .*\n)*?    \],\n', '', body)
            if "visibility =" in body:
                raise ValueError("unexpected visibility declaration")
            return m[1] + '    visibility = ["//visibility:public"],\n' + body + m[3]
        src, n = re.subn(pattern, change, src)
        if n != 1:
            raise ValueError("unexpected rule for " + name)
    return src.rstrip() + '''

# Re:Kernel adapter additions: GPL-2.0-only; donor rules above retained.
# Separate distribution library; dtc's original generated sources remain intact.
cc_library(
    name = "dtc_gen",
    srcs = glob(["*.h"]) + [
        ":dtc_lexer_srcs",
        ":dtc_parser_srcs",
        ":version_gen_header",
    ],
    copts = COPTS,
    defines = ["NO_YAML"],
    includes = ["."],
    deps = [":libfdt"],
    visibility = ["//visibility:public"],
)

cc_binary(
    name = "fdtoverlaymerge",
    srcs = UTILS + ["fdtoverlaymerge.c"],
    copts = COPTS,
    defines = ["NO_YAML"],
    deps = [":libfdt"],
    visibility = ["//visibility:public"],
)

exports_files([
    "libfdt/fdt.h",
    "libfdt/libfdt.h",
    "libfdt/libfdt_env.h",
])
'''

def adapt_module(src):
    if 'new_kleaf_local_repository = use_repo_rule(' not in src or re.search(r'name\s*=\s*"dtc"', src):
        raise ValueError("unexpected Kleaf module")
    return src.rstrip() + '''

# Re:Kernel research integration; no global visibility overrides.
new_kleaf_local_repository(
    name = "dtc",
    path = "rekernel_dtc_adapter/src",
    build_file = "rekernel_dtc_adapter/BUILD.dtc",
)
'''

def verify(root, rel, rev):
    checkout = root / rel
    if not checkout.resolve().is_relative_to(root):
        raise ValueError("checkout outside workspace")
    def git(*args):
        return subprocess.check_output(["git", "-C", str(checkout), *args], text=True).strip()
    if (Path(git("rev-parse", "--show-toplevel")).resolve() != checkout.resolve()
            or git("rev-parse", "HEAD") != rev or git("status", "--porcelain")):
        raise ValueError("expected exact clean checkout: " + rel)

def stage(root):
    root = root.resolve()
    verify(root, DTC, DTC_REV)
    verify(root, KLEAF, KLEAF_REV)
    dest = root / STAGE
    module = root / "MODULE.bazel"
    if dest.exists() or dest.is_symlink():
        raise ValueError("adapter already exists; use a fresh workspace")
    if not module.is_symlink() or module.resolve() != (root / ORIGINAL).resolve():
        raise ValueError("expected original MODULE.bazel link")
    donor = root / DTC
    required = ("BUILD.bazel", "fdtoverlaymerge.c", "version_gen.h.in", "METADATA",
                "METADATA_version.sed", "dtc-lexer.l", "dtc-parser.y", *EXPORTS)
    if any(not (donor / f).is_file() for f in required):
        raise ValueError("missing DTC source")
    build = adapt_build((donor / "BUILD.bazel").read_text())
    mod = adapt_module((root / ORIGINAL).read_text())
    tmp = Path(tempfile.mkdtemp(prefix=".rk-dtc-", dir=root))
    try:
        (tmp / "src").mkdir()
        for item in donor.iterdir():
            if item.name.startswith(".") or item.name in ("BUILD", "BUILD.bazel", "WORKSPACE", "WORKSPACE.bazel", "MODULE.bazel", "MODULE.bazel.lock"):
                continue
            if not item.resolve().is_relative_to(donor.resolve()):
                raise ValueError("donor symlink escapes checkout")
            # Absolute links are local to this dedicated workspace.
            (tmp / "src" / item.name).symlink_to(item, target_is_directory=item.is_dir())
        (tmp / "BUILD.dtc").write_text(build)
        (tmp / "MODULE.bazel").write_text(mod)
        tmp.rename(dest)
    finally:
        if tmp.exists():
            shutil.rmtree(tmp)
    return dest

def switch(root, restore=False):
    root = root.resolve()
    verify(root, DTC, DTC_REV)
    verify(root, KLEAF, KLEAF_REV)
    module = root / "MODULE.bazel"
    generated = root / STAGE / "MODULE.bazel"
    original = root / ORIGINAL
    if (not generated.is_file() or generated.is_symlink()
            or not generated.resolve().is_relative_to(root)
            or generated.read_text() != adapt_module(original.read_text())
            or (root / STAGE / "BUILD.dtc").read_text() != adapt_build((root / DTC / "BUILD.bazel").read_text())):
        raise ValueError("adapter content does not match pinned sources")
    before, after = (generated, original) if restore else (original, generated)
    if not module.is_symlink() or module.resolve() != before.resolve():
        raise ValueError("unexpected current MODULE.bazel link; no change")
    # Replace only the root link, not the upstream MODULE file.
    with tempfile.TemporaryDirectory(prefix=".rk-module-", dir=root) as d:
        new = Path(d) / "link"
        new.symlink_to(os.path.relpath(after, root))
        os.replace(new, module)

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("action", choices=["stage", "activate", "restore"])
    p.add_argument("workspace", type=Path)
    a = p.parse_args()
    if a.action == "stage":
        print(stage(a.workspace))
    else:
        switch(a.workspace, a.action == "restore")
    print("Research adapter only; Bazel query/build and device validation still required.")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
