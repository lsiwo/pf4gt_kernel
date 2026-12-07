/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef REKERNEL_BUDGET_H
#define REKERNEL_BUDGET_H
#include <stdint.h>
#include <stddef.h>

#define RK_DOMAINS 5u /* LITTLE, MID, PRIME, GPU, DDR */
#define RK_MAX_PROFILES 256u
#define RK_MAX_SAMPLE_AGE_MS 2000u
#define RK_MIN_REPEATS 3u
#define RK_MIN_HORIZON_MS 180000u

enum rk_status {
	RK_FALLBACK = 0, RK_DEADLINE_MET = 1, RK_DEADLINE_MISSED = 2
};

struct rk_profile {
	uint32_t id; /* nonzero, stable identity */
	uint32_t context; /* calibrated workload/environment identity */
	uint32_t opp[RK_DOMAINS]; /* ordered indices, never frequencies */
	uint32_t repeats;
	uint32_t horizon_ms;
	uint32_t p99_us_upper;
	uint32_t energy_uj_upper; /* per presented frame */
	int32_t skin_mc_upper; /* predicted maximum incl. model uncertainty */
	int32_t skin_start_min_mc;
	int32_t skin_start_max_mc;
};

struct rk_request {
	uint32_t context;
	uint32_t age_ms;
	uint32_t deadline_us;
	int32_t skin_mc;
	int32_t skin_target_mc;
	uint32_t opp_min[RK_DOMAINS];
	uint32_t opp_max[RK_DOMAINS];
	uint32_t current_id;
	uint32_t switch_margin_uj;
	uint32_t telemetry_valid; /* explicit 1 */
	uint32_t vendor_thermal_ok; /* explicit 1; fail closed */
};

struct rk_decision {
	enum rk_status status;
	uint32_t profile_id; /* zero = defer to stock */
};

/* Pure shadow policy. Does not access hardware or allocate memory. */
struct rk_decision rk_choose(const struct rk_request *r,
			     const struct rk_profile *p, size_t count);
#endif
