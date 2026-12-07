#!/usr/bin/env python3
"""Read-only, host-side Android thermal endurance logger. Python 3 + adb."""
import argparse
import csv
import pathlib
import re
import subprocess
import time

def adb(*args):
    return subprocess.check_output(["adb", *args], text=True, timeout=15).strip()

def zones():
    raw = adb("shell", 'for d in /sys/class/thermal/thermal_zone*; do [ -r "$d/type" ] || continue; printf "%s " "$d"; cat "$d/type"; done')
    return dict(line.split(maxsplit=1) for line in raw.splitlines() if len(line.split(maxsplit=1)) == 2)

def parse_temp(value, scale):
    temp = int(value) / scale
    if not -20 <= temp <= 150:
        raise ValueError("Temperature outside plausible range; verify units")
    return temp

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--list", action="store_true", help="List thermal zones and exit")
    p.add_argument("--skin-zone", help="Verified surface sensor path from --list; not CPU or battery")
    p.add_argument("--scale", type=int, choices=[1, 10, 1000], default=1000)
    p.add_argument("--minutes", type=int, default=180)
    p.add_argument("--interval", type=float, default=10)
    p.add_argument("--output", type=pathlib.Path, default=pathlib.Path("endurance.csv"))
    a = p.parse_args()
    if a.minutes <= 0 or a.interval < 2:
        p.error("positive minutes and interval >= 2 seconds required")
    if adb("shell", "getprop ro.product.device") != "ingres" and adb("shell", "getprop ro.product.vendor.device") != "ingres":
        p.error("not POCO F4 GT / ingres")
    known = zones()
    if a.list:
        for path, name in known.items():
            print(path, name)
        return
    if not a.skin_zone or not re.fullmatch(r"/sys/class/thermal/thermal_zone[0-9]+", a.skin_zone) or a.skin_zone not in known:
        p.error("select an existing verified skin sensor via --skin-zone")
    name = known[a.skin_zone]
    if not re.search(r"skin|surface|shell", name, re.I):
        p.error("zone name is not recognizably a surface sensor; use external thermometer instead")
    duration = a.minutes * 60
    with a.output.open("x", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["elapsed_s", "skin_zone", "skin_c", "battery_c", "current_ua", "voltage_uv", "status"])
        start = time.monotonic()
        peak = None
        count = 0
        while True:
            elapsed = time.monotonic() - start
            raw = adb("shell", f"cat {a.skin_zone}/temp /sys/class/power_supply/battery/temp /sys/class/power_supply/battery/current_now /sys/class/power_supply/battery/voltage_now /sys/class/power_supply/battery/status")
            values = raw.splitlines()
            if len(values) != 5:
                raise RuntimeError("Incomplete telemetry; run invalid")
            skin = parse_temp(values[0], a.scale)
            battery = parse_temp(values[1], 10)
            current, voltage = int(values[2]), int(values[3])
            status = values[4].strip()
            writer.writerow([round(elapsed, 2), name, skin, battery, current, voltage, status])
            f.flush()
            peak = skin if peak is None else max(peak, skin)
            count += 1
            if elapsed >= duration:
                break
            time.sleep(min(a.interval, max(0, duration - (time.monotonic() - start))))
        print(f"Recorded {count} samples; maximum reported skin temperature {peak:.2f} C")
        print("Internal sensor proxy only; external 40 C target is not evaluated.")
        print("Sensor is a proxy; verify with external thermometer. FPS and stability require independent measurement.")
if __name__ == "__main__":
    main()
