# Thermal Prediction Engine: research stage

Offline first-order thermal response model for the outer surface, independent of vendor thermal safety. Fit x[k+1] = a*x[k] + b*P[k], x = skin - ambient, from fixed-interval whole-device input power and surface temperature measurements. Reject singular excitation and nonphysical coefficients. A single thermal state cannot represent all internal hotspots, heat soak or changing convection. No claim of a true physical junction model or guaranteed temperature bound.

Use at least three independent training runs and two independent holdouts, each at least 180 seconds. The error envelope is the maximum absolute full-trajectory training error plus an explicit margin fixed before holdout. Reject if holdout exceeds that envelope. Do not retry margins on the same holdout and claim independent validation. No extrapolation beyond observed ambient, starting surface temperature, power and common training horizon. Domain checks do not prove all combinations were tested. Use representative excitation and thermal soak; require longer independent validation before any live control. The model forecasts constant upper input power, not actual power; the caller must establish that bound independently. No automatic application to the budget engine yet.

Input JSON: context (same exact fields as calibration), kind, interval_s (1..10 integer), margin_c (0.1..10), runs. Each run has run_id, role (train/holdout), evidence, ambient_c (constant during run), samples: t_s (uniform from zero), skin_c and power_w (mean measured power over following interval; final power unused). Use consistent whole-device electrical measurement and calibrated surface sensor, not CPU temperature. Independent traces and measurement metadata are required; provenance labels are not authentication.

Request JSON: context, age_ms, vendor_thermal_ok (boolean), horizon_s, ambient_c, skin_c, power_upper_w, target_c (20..40). Reject stale or non-normal vendor status. Outputs risk/within_estimated_target/fallback, never hardware writes.

```sh
python3 tools/thermal_model.py fit trials.json model.json
python3 tools/thermal_model.py predict model.json forecast.json --request request.json
python3 tools/test-thermal-model.py
```

All test fixtures are synthetic. 40 C measured external surface for 180 minutes remains an unverified target. Vendor protection and thermal HAL remain authoritative. No SukiSU integration or kernel binary in this stage.
