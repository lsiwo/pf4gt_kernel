#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Collect a read-only ingres CPUFreq, thermal, cooling, KGSL and battery baseline."""
import argparse
from datetime import datetime, timezone
import hashlib
import importlib.util
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/device-baseline.sh"
MAX_OUTPUT = 2 * 1024 * 1024
TIMEOUT = 90

spec = importlib.util.spec_from_file_location("probe_rom", ROOT / "tools/probe-rom.py")
probe = importlib.util.module_from_spec(spec)
spec.loader.exec_module(probe)


def require(condition, message):
    if not condition:
        raise ValueError(message)


def collect(transport, identity_reader, runner=subprocess.run, script=None):
    """Run the supplied read-only shell script over one pinned ADB transport."""
    prefix = probe.adb_prefix(transport)
    if script is None:
        script = SCRIPT.read_text(encoding="utf-8")
    require(isinstance(script, str) and script.strip(), "baseline script is empty")
    before = identity_reader()
    require("ingres" in (before.get("device"), before.get("vendor_device")),
            "ingres identity not confirmed before baseline")
    try:
        result = runner([*prefix, "shell", "sh", "-s"], input=script.encode("utf-8"),
                        capture_output=True, timeout=TIMEOUT, check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        raise ValueError("read-only baseline command failed") from exc
    require(result.returncode == 0, "read-only baseline command returned an error")
    raw = result.stdout
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_OUTPUT,
            "baseline output missing or outside size limit")
    try:
        output = raw.decode("utf-8").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeError as exc:
        raise ValueError("baseline output is not valid UTF-8") from exc
    lines = output.splitlines()
    require(bool(lines), "baseline output is empty")
    fields = dict(part.split("=", 1) for part in lines[0].split() if "=" in part)
    require(fields.get("device") == "ingres" or fields.get("vendor") == "ingres",
            "baseline script did not confirm ingres")
    require(before.get("kernel_release") in lines, "kernel release observation missing")
    after = identity_reader()
    require(before == after, "ROM identity changed during baseline observation")
    canonical = output.encode("utf-8")
    return {
        "schema": 1,
        "device": "ingres",
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        "identity": before,
        "identity_warnings": probe.identity_warnings(before),
        "baseline_text": output,
        "baseline_sha256": hashlib.sha256(canonical).hexdigest(),
        "release_ready": False,
        "scope": "Read-only sysfs/proc/getprop snapshot over a pinned ADB transport; no tuning, writes, flashing, binary attestation or performance claim."
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.output.exists():
        parser.error("output already exists")
    try:
        transport = probe.select_transport()
        reader = lambda: probe.identity(probe.bound_probe(transport))
        result = collect(transport, reader)
        require(probe.select_transport() == transport, "ADB transport changed during observation")
        with args.output.open("x", encoding="utf-8") as f:
            json.dump(result, f, indent=2, ensure_ascii=True)
            f.write("\n")
    except (ValueError, KeyError, TypeError, OSError) as exc:
        parser.exit(2, "Baseline failed: " + str(exc) + "\n")
    print("Local read-only baseline saved. Review the temperatures, governors and limits before sharing.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
