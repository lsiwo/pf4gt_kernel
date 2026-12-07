/* SPDX-License-Identifier: GPL-2.0-only */
#include "budget.h"

static int valid_request(const struct rk_request *r)
{
	unsigned int i;

	if (!r || r->telemetry_valid != 1 || r->vendor_thermal_ok != 1 ||
	    !r->context || r->age_ms > RK_MAX_SAMPLE_AGE_MS ||
	    !r->deadline_us || r->deadline_us > 1000000u ||
	    r->skin_target_mc < 20000 || r->skin_target_mc > 40000 ||
	    r->skin_mc < -20000 || r->skin_mc >= r->skin_target_mc)
		return 0;
	for (i = 0; i < RK_DOMAINS; i++)
		if (r->opp_min[i] > r->opp_max[i])
			return 0;
	return 1;
}

static int feasible(const struct rk_request *r, const struct rk_profile *p)
{
	unsigned int i;

	if (!p->id || p->context != r->context ||
	    p->repeats < RK_MIN_REPEATS ||
	    p->horizon_ms < RK_MIN_HORIZON_MS ||
	    !p->energy_uj_upper || !p->p99_us_upper ||
	    p->skin_start_min_mc > p->skin_start_max_mc ||
	    p->skin_start_min_mc < -20000 ||
	    p->skin_start_max_mc > 40000 ||
	    r->skin_mc < p->skin_start_min_mc ||
	    r->skin_mc > p->skin_start_max_mc ||
	    p->skin_mc_upper < r->skin_mc ||
	    p->skin_mc_upper > r->skin_target_mc)
		return 0;
	for (i = 0; i < RK_DOMAINS; i++)
		if (p->opp[i] < r->opp_min[i] || p->opp[i] > r->opp_max[i])
			return 0;
	return 1;
}

/* Among deadline-feasible states, energy first. Otherwise, latency first. */
static int better(const struct rk_profile *a, const struct rk_profile *b,
		  uint32_t deadline)
{
	int a_meets = a->p99_us_upper <= deadline;
	int b_meets = b->p99_us_upper <= deadline;

	if (a_meets != b_meets)
		return a_meets;
	if (!a_meets && a->p99_us_upper != b->p99_us_upper)
		return a->p99_us_upper < b->p99_us_upper;
	if (a->energy_uj_upper != b->energy_uj_upper)
		return a->energy_uj_upper < b->energy_uj_upper;
	if (a->p99_us_upper != b->p99_us_upper)
		return a->p99_us_upper < b->p99_us_upper;
	if (a->skin_mc_upper != b->skin_mc_upper)
		return a->skin_mc_upper < b->skin_mc_upper;
	return a->id < b->id;
}

struct rk_decision rk_choose(const struct rk_request *r,
			     const struct rk_profile *p, size_t count)
{
	struct rk_decision result = { RK_FALLBACK, 0 };
	const struct rk_profile *best = 0, *current = 0;
	size_t i, j;

	if (!valid_request(r) || !p || !count || count > RK_MAX_PROFILES)
		return result;

	/* Duplicate IDs make a recommendation ambiguous. Fail closed. */
	for (i = 0; i < count; i++) {
		for (j = 0; j < i; j++)
			if (p[i].id == p[j].id)
				return result;
		if (!feasible(r, &p[i]))
			continue;
		if (p[i].id == r->current_id)
			current = &p[i];
		if (!best || better(&p[i], best, r->deadline_us))
			best = &p[i];
	}
	if (!best)
		return result;

	/* Only keep a current profile if both meet the deadline and all limits. */
	if (current && current->p99_us_upper <= r->deadline_us &&
	    best->p99_us_upper <= r->deadline_us &&
	    (uint64_t)current->energy_uj_upper <=
	    (uint64_t)best->energy_uj_upper + r->switch_margin_uj)
		best = current;

	result.profile_id = best->id;
	result.status = best->p99_us_upper <= r->deadline_us ?
		RK_DEADLINE_MET : RK_DEADLINE_MISSED;
	return result;
}
