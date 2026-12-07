/* SPDX-License-Identifier: GPL-2.0-only */
#include "budget.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

static struct rk_request req(void)
{
	struct rk_request r = {
		.context = 7, .age_ms = 100, .deadline_us = 16667,
		.skin_mc = 35000, .skin_target_mc = 40000,
		.opp_max = {4,4,4,4,4},
		.telemetry_valid = 1, .vendor_thermal_ok = 1
	};
	return r;
}

static struct rk_profile prof(uint32_t id, uint32_t energy, uint32_t latency)
{
	struct rk_profile p = {
		.id = id, .context = 7, .opp = {1,1,1,1,1},
		.repeats = 3, .horizon_ms = 180000,
		.p99_us_upper = latency, .energy_uj_upper = energy,
		.skin_mc_upper = 39000,
		.skin_start_min_mc = 30000, .skin_start_max_mc = 36000
	};
	return p;
}

static unsigned checks;
static void check(struct rk_request *r, struct rk_profile *p, size_t n,
		  uint32_t id, enum rk_status status)
{
	struct rk_decision d = rk_choose(r, p, n);
	assert(d.profile_id == id && d.status == status);
	checks++;
}

int main(void)
{
	struct rk_request r = req();
	struct rk_profile p[3] = {prof(1, 200, 15000),
				 prof(2, 100, 16000), prof(3, 60, 20000)};
	check(&r, p, 3, 2, RK_DEADLINE_MET);
	r.current_id = 1; r.switch_margin_uj = 100;
	check(&r, p, 3, 1, RK_DEADLINE_MET);
	r.switch_margin_uj = 99;
	check(&r, p, 3, 2, RK_DEADLINE_MET);
	r.current_id = 3; r.switch_margin_uj = UINT32_MAX;
	check(&r, p, 3, 2, RK_DEADLINE_MET);
	r = req(); r.deadline_us = 10000;
	check(&r, p, 3, 1, RK_DEADLINE_MISSED);
	r = req(); p[1].skin_mc_upper = 40001;
	check(&r, p, 3, 1, RK_DEADLINE_MET);
	p[1] = prof(2, 100, 16000);
	p[1].opp[3] = 5;
	check(&r, p, 3, 1, RK_DEADLINE_MET);
	p[1] = prof(2, 100, 16000);
	p[1].context = 8;
	check(&r, p, 3, 1, RK_DEADLINE_MET);
	p[1] = prof(2, 100, 16000);
	p[1].repeats = 2;
	check(&r, p, 3, 1, RK_DEADLINE_MET);
	p[1] = prof(2, 100, 16000);
	p[1].horizon_ms = 179999;
	check(&r, p, 3, 1, RK_DEADLINE_MET);
	p[1] = prof(2, 100, 16000);
	p[1].skin_start_max_mc = 34999;
	check(&r, p, 3, 1, RK_DEADLINE_MET);
	p[1] = prof(2, 100, 16000);
	r.age_ms = 2001;
	check(&r, p, 3, 0, RK_FALLBACK);
	r = req(); r.vendor_thermal_ok = 0;
	check(&r, p, 3, 0, RK_FALLBACK);
	r = req(); r.telemetry_valid = 0;
	check(&r, p, 3, 0, RK_FALLBACK);
	r = req(); r.skin_mc = 40000;
	check(&r, p, 3, 0, RK_FALLBACK);
	r = req(); r.skin_target_mc = 41000;
	check(&r, p, 3, 0, RK_FALLBACK);
	r = req(); r.opp_min[0] = 5;
	check(&r, p, 3, 0, RK_FALLBACK);
	r = req(); r.opp_max[0] = 0;
	check(&r, p, 3, 0, RK_FALLBACK);
	r = req(); p[1].id = 1;
	check(&r, p, 3, 0, RK_FALLBACK);
	p[1] = prof(2, 100, 16000);
	check(&r, p, 0, 0, RK_FALLBACK);
	check(&r, p, RK_MAX_PROFILES+1, 0, RK_FALLBACK);
	check(0, p, 3, 0, RK_FALLBACK);
	check(&r, 0, 3, 0, RK_FALLBACK);
	/* Every combination of five domain limits must remain respected. */
	for (unsigned mask = 0; mask < 32; mask++) {
		r = req();
		for (unsigned i = 0; i < RK_DOMAINS; i++)
			r.opp_max[i] = (mask & (1u << i)) ? 0u : 4u;
		check(&r, p, 3, mask ? 0 : 2,
		      mask ? RK_FALLBACK : RK_DEADLINE_MET);
	}
	printf("budget selector: %u checks passed\n", checks);
	return 0;
}
