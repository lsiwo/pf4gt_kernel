#!/usr/bin/env python3
"""Fetch the pinned candidate source without modifying existing work."""
import pathlib
import subprocess
import sys

URL = "https://github.com/Ingres-Centre/android_kernel_xiaomi_sm8450.git"
REV = "db5ba085d8220a0f1c7d5d27b1bebe38574a55b8"

def run(*args, cwd=None):
    return subprocess.check_output(args, cwd=cwd, text=True).strip()

def main():
    dst = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else "kernel-src").resolve()
    if dst.exists():
        raise SystemExit("Destination already exists; refusing to overwrite: " + str(dst))
    dst.mkdir(parents=True)
    run("git", "init", cwd=dst)
    run("git", "remote", "add", "origin", URL, cwd=dst)
    run("git", "fetch", "--depth=1", "origin", REV, cwd=dst)
    run("git", "checkout", "--detach", "FETCH_HEAD", cwd=dst)
    if run("git", "rev-parse", "HEAD", cwd=dst) != REV:
        raise SystemExit("Source revision mismatch")
    print("Candidate source verified:", REV)
    print("Not approved for flashing; verify vendor KMI first.")
if __name__ == "__main__":
    main()
