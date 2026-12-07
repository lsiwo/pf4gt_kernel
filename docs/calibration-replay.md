# Calibration and offline replay

This stage connects reviewed measurement summaries to the actual compiled C budget selector. It does not collect frame times or measure physical energy by itself, and does not apply OPP changes.

Input to tools/calibrate_budget.py is JSON:
- kind: synthetic or reviewed_measurements (a label, not a proof of provenance).
- context: exactly device (ingres), rom, kernel, workload, graphics, refresh, ambient, cooling, charging, opp_map_revision; all nonempty strings. Use stable descriptions including firmware, visual workload, actual ambient and the digest of a separately verified OPP mapping. A SHA-256 digest binds the bundle to this context; the C selector uses its first 32 bits, while the adapter verifies the full digest.
- margins: positive integers p99_us, energy_uj, skin_mc. These are conservative margins to be justified by measurement error and run variability, not automatic statistical confidence intervals.
- trials: list of run_id (unique), evidence (local trace or digest), profile_id (positive integer), opp (five ordered unsigned indices), role (train or holdout), duration_ms (>=180000), skin_start_mc, skin_peak_mc (milli-Celsius), p99_us (presented-frame interval), energy_uj_per_frame, valid (true). Include all attempted relevant runs and investigate invalid trials before calibration. Verify actual selected OPP profile, no charging, temperatures and workload; these cannot be inferred by the tool.

Each profile requires at least three independent training trials and one independent holdout. The longest claimed common horizon is the shortest training run. Holdout must cover that horizon, begin in the observed training temperature range, and not exceed the training maxima plus the supplied margins. The profile is rejected if the thermal upper value exceeds 40 C. No extrapolation beyond the training start range. These are observed provisional bounds, not proof of future safety or generalization. Correlated samples and operator-supplied summaries remain limitations. A 3-minute experiment is not a 3-hour release test.

```sh
cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic -shared -fPIC research/budget/budget.c -o /tmp/librkbudget.so
python3 tools/calibrate_budget.py trials.json profiles.json
python3 tools/replay_budget.py /tmp/librkbudget.so profiles.json request.json
python3 tools/test-budget-replay.py /tmp/librkbudget.so
```

Request JSON: context (same exact fields/values as input), age_ms, deadline_us, skin_mc, skin_target_mc, opp_min and opp_max (five ordered indices), current_id (0 if unknown), switch_margin_uj, telemetry_valid and vendor_thermal_ok (0 or 1). The caller must calculate real telemetry age, determine thermal status and actual OPP limits; replay does not validate the live device. Output explicitly marks estimate or fallback, and provenance. Never feed untrusted shared libraries to the replay tool.

Measure frame presentation with Perfetto FrameTimeline or equivalent supported capture and energy with a calibrated external meter where feasible. Battery telemetry is an estimate, not precise per-frame power measurement. Do not mix application rendering intervals and display presentation intervals. Retain raw traces privately. Use a matched baseline and 180-minute gaming verification before release. SukiSU 40900 and kernel KMI are still unresolved.
