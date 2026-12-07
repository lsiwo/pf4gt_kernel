#!/usr/bin/env python3
"""Offline first-order thermal identification and bounded shadow prediction."""
import argparse
import json
import math
from pathlib import Path
from calibrate_budget import context_id, nonempty, number

def finite(v, lo, hi):
    if type(v) not in (int, float) or not math.isfinite(v) or not lo <= v <= hi:
        raise ValueError(f"value outside {lo}..{hi}: {v!r}")
    return float(v)

def decode(data):
    ident, digest = context_id(data["context"])
    if data["kind"] not in ("synthetic", "reviewed_measurements"):
        raise ValueError("invalid provenance")
    dt = number(data["interval_s"], 1, 10)
    margin = finite(data["margin_c"], 0.1, 10)
    runs, ids = [], set()
    for r in data["runs"]:
        rid = nonempty(r["run_id"])
        if rid in ids or r["role"] not in ("train", "holdout"):
            raise ValueError("invalid or duplicate run")
        ids.add(rid)
        nonempty(r["evidence"])
        ambient = finite(r["ambient_c"], 10, 35)
        samples = []
        for i, s in enumerate(r["samples"]):
            if number(s["t_s"]) != i * dt:
                raise ValueError("nonuniform sample timing")
            samples.append((finite(s["skin_c"], -10, 65),
                            finite(s["power_w"], 0, 30)))
        if len(samples) < 2 or (len(samples)-1)*dt < 180:
            raise ValueError("run shorter than 180 seconds")
        runs.append((r["role"], ambient, samples))
    train = [r for r in runs if r[0] == "train"]
    hold = [r for r in runs if r[0] == "holdout"]
    if len(train) < 3 or len(hold) < 2:
        raise ValueError("need >=3 training and >=2 independent holdout runs")
    return ident, digest, dt, margin, train, hold

def trajectory(a, b, ambient, samples):
    x = samples[0][0] - ambient
    yield x + ambient
    for _, power in samples[:-1]:
        x = a*x + b*power
        yield x + ambient

def fit(data):
    ident, digest, dt, margin, train, hold = decode(data)
    # x = skin - ambient; x_next = a*x + b*mean_input_power.
    xx = xp = pp = xy = py = 0.0
    for _, ambient, samples in train:
        for (skin, power), (following, _) in zip(samples, samples[1:]):
            x, y = skin-ambient, following-ambient
            xx += x*x; xp += x*power; pp += power*power
            xy += x*y; py += power*y
    det = xx*pp - xp*xp
    if xx <= 0 or pp <= 0 or det <= 1e-6*xx*pp:
        raise ValueError("insufficient independent heating/cooling excitation")
    a, b = (xy*pp-py*xp)/det, (py*xx-xy*xp)/det
    if not (0 < a < 1 and 0 < b <= 10):
        raise ValueError("nonphysical fitted coefficients")
    ambient_lo, ambient_hi = min(r[1] for r in train), max(r[1] for r in train)
    start_lo = min(r[2][0][0] for r in train)
    start_hi = max(r[2][0][0] for r in train)
    power_lo = min(p for _, _, s in train for _, p in s[:-1])
    power_hi = max(p for _, _, s in train for _, p in s[:-1])
    horizon = min((len(s)-1)*dt for _,_,s in train)
    def error(r):
        _, ambient, s = r
        return max(abs(actual - predicted) for (actual,_), predicted in
                   zip(s, trajectory(a,b,ambient,s)))
    train_error = max(error(r) for r in train)
    # Margin is fixed before holdout; never fit it from holdout.
    bound = train_error + margin
    if bound > 5:
        raise ValueError("training error too large for useful thermal prediction")
    hold_error = 0.0
    for r in hold:
        _, ambient, samples = r
        if not (ambient_lo <= ambient <= ambient_hi and
                start_lo <= samples[0][0] <= start_hi and
                all(power_lo <= p <= power_hi for _,p in samples[:-1]) and
                (len(samples)-1)*dt >= horizon):
            raise ValueError("holdout outside fitted domain/horizon")
        hold_error = max(hold_error, error(r))
    if hold_error > bound:
        raise ValueError("independent holdout exceeded frozen error envelope")
    return dict(schema=1, mode="shadow_only", kind=data["kind"],
                context_id=ident, context_sha256=digest, interval_s=dt,
                a=a, b=b, error_c=bound, holdout_error_c=hold_error,
                ambient_range=[ambient_lo,ambient_hi], start_range=[start_lo,start_hi],
                power_range=[power_lo,power_hi], horizon_s=horizon)

def predict(model, request):
    ident,digest = context_id(request["context"])
    if (model["schema"] != 1 or model["mode"] != "shadow_only" or
        model["context_id"] != ident or model["context_sha256"] != digest or
        model["kind"] not in ("synthetic","reviewed_measurements")):
        raise ValueError("model/context mismatch")
    if number(request["age_ms"]) > 2000 or request["vendor_thermal_ok"] is not True:
        return dict(mode="shadow_only", status="fallback", reason="stale or thermal state")
    dt = number(model["interval_s"],1,10)
    horizon = number(request["horizon_s"],1,number(model["horizon_s"],180))
    if horizon % dt:
        raise ValueError("horizon must align to sample interval")
    a,b = finite(model["a"],0,1),finite(model["b"],0,10)
    if not 0<a<1 or b<=0:
        raise ValueError("invalid thermal coefficients")
    err = finite(model["error_c"],0.1,5)
    ambient = finite(request["ambient_c"],10,35)
    start = finite(request["skin_c"],-10,65)
    power = finite(request["power_upper_w"],0,30)
    target = finite(request["target_c"],20,40)
    def inside(value,key,lo,hi):
        lower,upper = model[key]
        lower,upper = finite(lower,lo,hi),finite(upper,lo,hi)
        return lower <= value <= upper
    if not (inside(ambient,"ambient_range",10,35) and
            inside(start,"start_range",-10,65) and
            inside(power,"power_range",0,30)):
        return dict(mode="shadow_only",status="fallback",reason="outside calibration")
    # Constant upper power scenario; monotonic first-order response.
    x = start-ambient
    steady = b*power/(1-a)
    end = ambient + steady + (x-steady)*a**(horizon//dt)
    upper = max(start,end)+err
    return dict(mode="shadow_only",kind=model["kind"],
                status="within_estimated_target" if upper<=target else "risk",
                peak_upper_c=upper, horizon_s=horizon)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["fit","predict"])
    p.add_argument("input",type=Path)
    p.add_argument("output",type=Path)
    p.add_argument("--request",type=Path)
    a=p.parse_args()
    data=json.loads(a.input.read_text())
    if a.action=="predict" and not a.request:
        p.error("--request required for predict")
    result=fit(data) if a.action=="fit" else predict(data,json.loads(a.request.read_text()))
    with a.output.open("x") as f:
        json.dump(result,f,indent=2,allow_nan=False)
        f.write("\n")

if __name__=="__main__":
    main()
