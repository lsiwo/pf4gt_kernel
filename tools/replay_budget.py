#!/usr/bin/env python3
"""Replay a shadow decision using the compiled C selector, never sysfs."""
import argparse
import ctypes as C
import json
from pathlib import Path
from calibrate_budget import context_id, number, vector

U, I, V = C.c_uint32, C.c_int32, C.c_uint32 * 5

class Profile(C.Structure):
    _fields_ = [("id", U), ("context", U), ("opp", V), ("repeats", U),
                ("horizon_ms", U), ("p99_us_upper", U), ("energy_uj_upper", U),
                ("skin_mc_upper", I), ("skin_start_min_mc", I), ("skin_start_max_mc", I)]

class Request(C.Structure):
    _fields_ = [("context", U), ("age_ms", U), ("deadline_us", U),
                ("skin_mc", I), ("skin_target_mc", I), ("opp_min", V), ("opp_max", V),
                ("current_id", U), ("switch_margin_uj", U), ("telemetry_valid", U),
                ("vendor_thermal_ok", U)]

class Decision(C.Structure):
    _fields_ = [("status", C.c_int), ("profile_id", U)]

def replay(library, bundle, request):
    ident, digest = context_id(request["context"])
    if (bundle["schema"] != 1 or bundle["mode"] != "shadow_only" or
        bundle["context_sha256"] != digest or bundle["context_id"] != ident):
        raise ValueError("context/schema mismatch")
    if bundle["kind"] not in ("synthetic", "reviewed_measurements"):
        raise ValueError("unknown provenance")
    entries = bundle["profiles"]
    if not isinstance(entries, list) or len(entries) > 256:
        raise ValueError("invalid profile count")
    items = []
    for p in entries:
        if p["context"] != ident:
            raise ValueError("profile context mismatch")
        items.append(Profile(number(p["id"], 1), ident, V(*vector(p["opp"])),
            number(p["repeats"]), number(p["horizon_ms"]),
            number(p["p99_us_upper"], 1), number(p["energy_uj_upper"], 1),
            number(p["skin_mc_upper"], -20000, 150000),
            number(p["skin_start_min_mc"], -20000, 40000),
            number(p["skin_start_max_mc"], -20000, 40000)))
    r = Request(ident, number(request["age_ms"]), number(request["deadline_us"]),
                number(request["skin_mc"], -20000, 150000),
                number(request["skin_target_mc"], 20000, 40000),
                V(*vector(request["opp_min"])), V(*vector(request["opp_max"])),
                number(request["current_id"]), number(request["switch_margin_uj"]),
                number(request["telemetry_valid"], 0, 1),
                number(request["vendor_thermal_ok"], 0, 1))
    lib = C.CDLL(str(Path(library).resolve()))
    lib.rk_choose.argtypes = [C.POINTER(Request), C.POINTER(Profile), C.c_size_t]
    lib.rk_choose.restype = Decision
    arr = (Profile * len(items))(*items)
    d = lib.rk_choose(C.byref(r), arr, len(items))
    if d.status not in (0, 1, 2):
        raise RuntimeError("unexpected selector status")
    return dict(mode="shadow_only", kind=bundle["kind"], profile_id=d.profile_id,
                status=("fallback", "deadline_met_estimate", "deadline_missed_estimate")[d.status])

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("library", type=Path, help="trusted locally compiled selector")
    p.add_argument("bundle", type=Path)
    p.add_argument("request", type=Path)
    a = p.parse_args()
    print(json.dumps(replay(a.library, json.loads(a.bundle.read_text()),
                            json.loads(a.request.read_text())), indent=2))

if __name__ == "__main__":
    main()
