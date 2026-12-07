#!/usr/bin/env python3
"""Exercise actual DTC overlay-merge and application binaries, not a simulator."""
import argparse
from pathlib import Path
import subprocess
import tempfile

def run(*args, cwd):
    return subprocess.check_output([str(x) for x in args], cwd=cwd, text=True).strip()

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("bin_dir", type=Path)
    a = p.parse_args()
    b = a.bin_dir.resolve()
    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        sources = {
            "base": '/dts-v1/; / { compatible = "rekernel,test"; target: node { original = <7>; }; };',
            "a": '/dts-v1/; /plugin/; &target { first = <11>; };',
            "b": '/dts-v1/; /plugin/; &target { second = <22>; };',
        }
        for name, source in sources.items():
            (root/f"{name}.dts").write_text(source+"\n")
            run(b/"dtc", "-@", "-I", "dts", "-O", "dtb", "-o",
                f"{name}.dtb", f"{name}.dts", cwd=root)
        run(b/"fdtoverlaymerge", "-i", "a.dtb", "-o", "merged.dtbo", "b.dtb", cwd=root)
        run(b/"fdtoverlay", "-i", "base.dtb", "-o", "merged.dtb", "merged.dtbo", cwd=root)
        run(b/"fdtoverlay", "-i", "base.dtb", "-o", "sequential.dtb", "a.dtb", "b.dtb", cwd=root)
        for output in ("merged.dtb", "sequential.dtb"):
            for prop, expected in (("original", "7"), ("first", "11"), ("second", "22")):
                actual = run(b/"fdtget", "-t", "u", output, "/node", prop, cwd=root)
                if actual != expected:
                    raise RuntimeError(f"{output}: {prop}: {actual} != {expected}")
        print("DTC synthetic overlay merge/apply: six property checks passed.")
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
