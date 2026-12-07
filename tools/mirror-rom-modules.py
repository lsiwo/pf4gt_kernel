#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Copy only previously observed ROM modules to a new local mirror via authorized ADB."""
import argparse
import hashlib
import importlib.util
import json
from pathlib import Path, PurePosixPath
import subprocess
import tempfile

spec = importlib.util.spec_from_file_location("audit", Path(__file__).with_name("audit-rom-modules.py"))
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)

def require(condition, message):
    if not condition:
        raise ValueError(message)

def pull(remote, dest, transport=None):
    # The validated absolute remote path is passed as one argument; no shell.
    prefix = audit.probe.adb_prefix(transport) if transport is not None else ["adb"]
    p = subprocess.run([*prefix, "pull", remote, str(dest)], capture_output=True,
                       timeout=120, check=False)
    require(p.returncode == 0, "adb pull failed")
    require(dest.is_file() and not dest.is_symlink(), "invalid downloaded file")

def mirror(report, root, fetch=pull, identity_probe=None):
    identity, roots, files = audit.observations(report)
    require(not root.exists() and not root.is_symlink(), "choose a new output directory")
    if identity_probe is None:
        identity_probe = lambda: audit.probe.identity(audit.probe.adb)
    require(identity_probe() == identity, "connected ROM identity differs from report")
    root.mkdir(mode=0o700, parents=False)
    rows = []
    for remote, expected in sorted(files.items()):
        row = {"path": remote, "expected_sha256": expected, "copied": False}
        try:
            require(expected is not None, "observed digest unavailable")
            dest = root.joinpath(*PurePosixPath(remote).parts[1:])
            dest.parent.mkdir(parents=True, exist_ok=True)
            require(not dest.exists() and not dest.is_symlink(), "destination exists")
            with tempfile.TemporaryDirectory(prefix=".pull-", dir=dest.parent) as tmp:
                candidate = Path(tmp) / "module"
                fetch(remote, candidate)
                require(candidate.is_file() and not candidate.is_symlink(), "invalid downloaded file")
                require(0 < candidate.stat().st_size <= audit.MAX_MODULE, "module size outside diagnostic limit")
                with candidate.open("rb") as f:
                    data = f.read(audit.MAX_MODULE+1)
                require(0 < len(data) <= audit.MAX_MODULE, "module size outside diagnostic limit")
                require(hashlib.sha256(data).hexdigest() == expected, "downloaded digest mismatch")
                # Exclusive creation; do not overwrite existing files.
                with dest.open("xb") as f:
                    f.write(data)
                row["copied"] = True
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            row["error"] = str(exc)
        rows.append(row)
    same_identity = identity_probe() == identity
    return {"schema": 1, "probe_evidence_sha256": report["evidence_sha256"],
            "observed_files": len(rows), "copied_files": sum(r["copied"] for r in rows),
            "identity_unchanged": same_identity,
            "all_observed_copied": same_identity and all(r["copied"] for r in rows),
            "files": rows, "release_ready": False,
            "scope": "Local copies of visible observed modules only; no complete inventory, binary provenance attestation or KMI approval."}

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--probe", required=True, type=Path)
    p.add_argument("--mirror", required=True, type=Path)
    a = p.parse_args()
    try:
        transport = audit.probe.select_transport()
        probe = audit.probe.bound_probe(transport)
        def identity():
            require(audit.probe.select_transport() == transport, "ADB transport changed")
            return audit.probe.identity(probe)
        r = mirror(json.loads(a.probe.read_text()), a.mirror,
                   fetch=lambda remote, dest: pull(remote, dest, transport),
                   identity_probe=identity)
        with (a.mirror / "copy-report.json").open("x", encoding="utf-8") as f:
            json.dump(r, f, indent=2)
            f.write("\n")
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        p.exit(2, "Copy failed: " + str(exc) + "\n")
    print("Copied", r["copied_files"], "of", r["observed_files"], "observed files. Keep local.")
    return 0 if r["all_observed_copied"] else 1

if __name__ == "__main__":
    raise SystemExit(main())
