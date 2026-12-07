#!/usr/bin/env python3
"""Read-only verification of the partial modern ingres source snapshot."""
import argparse
import json
from pathlib import Path
import re
import subprocess

LOCK = Path(__file__).resolve().parents[1] / "sources/ingres-modern.lock.json"

def git(path, *args):
    return subprocess.check_output(["git", "-C", str(path), *args],
                                   text=True, stderr=subprocess.DEVNULL).strip()

def inspect(root, lock):
    root = root.resolve()
    rows = []
    seen = set()
    for entry in lock["projects"]:
        name = entry["path"]
        revision = entry["revision"]
        path = (root / name).resolve()
        if (path == root or not path.is_relative_to(root) or name in seen or
                not re.fullmatch(r"[0-9a-f]{40}", revision)):
            raise ValueError("invalid lock path or revision")
        seen.add(name)
        try:
            if Path(git(path, "rev-parse", "--show-toplevel")).resolve() != path:
                raise ValueError("not a separate checkout")
            head = git(path, "rev-parse", "HEAD")
            dirty = bool(git(path, "status", "--porcelain"))
            status = "match" if head == revision and not dirty else "mismatch"
            rows.append(dict(path=name, status=status, head=head, dirty=dirty))
        except (OSError, subprocess.CalledProcessError, ValueError):
            rows.append(dict(path=name, status="unavailable"))
    return rows

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("workspace", type=Path)
    p.add_argument("--lock", type=Path, default=LOCK)
    a = p.parse_args()
    lock = json.loads(a.lock.read_text())
    rows = inspect(a.workspace, lock)
    print(json.dumps(dict(scope=lock["scope"], check=rows,
                          unresolved=lock["unresolved"]), indent=2))
    return 0 if all(r["status"] == "match" for r in rows) else 1

if __name__ == "__main__":
    raise SystemExit(main())
