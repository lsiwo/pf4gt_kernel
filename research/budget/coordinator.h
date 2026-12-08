/* SPDX-License-Identifier: GPL-2.0-only */
#ifndef REKERNEL_COORDINATOR_H
#define REKERNEL_COORDINATOR_H
#include "budget.h"

/*
 * Re:Adapt shadow coordinator. Single-threaded caller, zero-initialized state.
 * All timestamps share a trusted monotonic clock. Sequence is globally
 * increasing for the observation session; it is NOT an app-supplied counter.
 * Epoch is a trusted, nonzero, nondecreasing calibration-table generation.
 * Table contents and ID meaning MUST remain immutable within an epoch.
 * Output is a recommendation, not an observed/applied hardware state.
 * No actuator, hardware access, allocation, or background timer.
 */
#define RK_COORD_CONFIRM 3u
#define RK_COORD_DWELL_MS 5000u

struct rk_coord {
	uint64_t last_now, last_sample, last_seq, epoch, last_switch;
	uint32_t context, active, pending, confirmations;
	unsigned seen_clock, seen_sample, clock_fault;
};

static inline struct rk_decision rk_coord_defer(struct rk_coord *s)
{
	if (s) {
		s->active = 0;
		s->pending = 0;
		s->confirmations = 0;
	}
	return (struct rk_decision){ RK_FALLBACK, 0 };
}

static inline struct rk_decision
rk_coord_step(struct rk_coord *s, const struct rk_request *input,
	      const struct rk_profile *profiles, size_t count,
	      uint64_t now_ms, uint64_t sample_ms, uint64_t seq,
	      uint64_t epoch)
{
	struct rk_request r;
	struct rk_decision best, keep = { RK_FALLBACK, 0 };
	size_t i;
	uint64_t age;

	if (!s || s->clock_fault)
		return rk_coord_defer(s);
	if (s->seen_clock && now_ms < s->last_now) {
		s->clock_fault = 1; /* Explicit new session required. */
		return rk_coord_defer(s);
	}
	s->seen_clock = 1;
	s->last_now = now_ms;
	if (!seq || sample_ms > now_ms ||
	    (s->seen_sample && (seq <= s->last_seq ||
				sample_ms <= s->last_sample)))
		return rk_coord_defer(s);
	age = now_ms - sample_ms;
	if (s->seen_sample && sample_ms - s->last_sample > RK_MAX_SAMPLE_AGE_MS)
		rk_coord_defer(s); /* No confirmation across a telemetry gap. */
	s->seen_sample = 1;
	s->last_seq = seq;
	s->last_sample = sample_ms;
	if (!input || !epoch || epoch < s->epoch ||
	    age > RK_MAX_SAMPLE_AGE_MS)
		return rk_coord_defer(s);
	if (s->epoch != epoch || s->context != input->context) {
		rk_coord_defer(s);
		s->epoch = epoch;
		s->context = input->context;
	}
	r = *input;
	/* Preserve stricter upstream per-channel age checks. */
	if (r.age_ms < age)
		r.age_ms = (uint32_t)age;

	best = rk_choose(&r, profiles, count);
	/* Unlike the bare selector, never recommend a known missed deadline. */
	if (best.status != RK_DEADLINE_MET || !best.profile_id)
		return rk_coord_defer(s);
	if (s->active) {
		/* Recheck active profile with ALL current limits on every sample.
		 * The full-table selector above already rejected duplicate IDs.
		 */
		for (i = 0; i < count; ++i)
			if (profiles[i].id == s->active) {
				keep = rk_choose(&r, &profiles[i], 1);
				break;
			}
		if (keep.status != RK_DEADLINE_MET ||
		    keep.profile_id != s->active) {
			return rk_coord_defer(s);
		}
		if (best.profile_id == s->active) {
			s->pending = 0;
			s->confirmations = 0;
			return keep;
		}
	}
	if (s->pending != best.profile_id) {
		s->pending = best.profile_id;
		s->confirmations = 1;
	} else if (s->confirmations < RK_COORD_CONFIRM) {
		++s->confirmations;
	}
	if (s->confirmations < RK_COORD_CONFIRM ||
	    (s->active && now_ms - s->last_switch < RK_COORD_DWELL_MS))
		return keep;
	s->active = best.profile_id;
	s->last_switch = now_ms;
	s->pending = 0;
	s->confirmations = 0;
	return best;
}
#endif /* REKERNEL_COORDINATOR_H */

#ifdef RK_COORDINATOR_TEST
/* Host-only synthetic checks. Compile once with budget.c:
 * cc -std=c11 -O2 -Wall -Wextra -Werror -pedantic -DRK_COORDINATOR_TEST \
 *    -x c research/budget/coordinator.h research/budget/budget.c -o coord-test
 * ./coord-test
 */
#include <assert.h>
#include <stdio.h>
static struct rk_request request(void)
{
	return (struct rk_request){
		.context = 7, .deadline_us = 16667, .skin_mc = 35000,
		.skin_target_mc = 40000, .opp_max = {4,4,4,4,4},
		.telemetry_valid = 1, .vendor_thermal_ok = 1
	};
}
static struct rk_profile profile(uint32_t id, uint32_t energy)
{
	return (struct rk_profile){
		.id = id, .context = 7, .opp = {1,1,1,1,1}, .repeats = 3,
		.horizon_ms = 180000, .p99_us_upper = 15000,
		.energy_uj_upper = energy, .skin_mc_upper = 39000,
		.skin_start_min_mc = 30000, .skin_start_max_mc = 36000
	};
}
static unsigned checks;
static void check(struct rk_coord *s, struct rk_request *r,
		  struct rk_profile *p, size_t n, uint64_t now,
		  uint64_t sample, uint64_t seq, uint64_t epoch, uint32_t id)
{
	struct rk_decision d = rk_coord_step(s,r,p,n,now,sample,seq,epoch);
	assert(d.profile_id == id);
	assert(d.status == (id ? RK_DEADLINE_MET : RK_FALLBACK));
	++checks;
}
int main(void)
{
	struct rk_coord s = {0};
	struct rk_request r = request();
	struct rk_profile p[2] = {profile(1,100),profile(2,200)};
	/* Initial three distinct observations. */
	check(&s,&r,p,2,100,100,1,1,0);
	check(&s,&r,p,2,200,200,2,1,0);
	check(&s,&r,p,2,300,300,3,1,1);
	/* New deadline and unchanged table make another profile preferable. */
	p[0].p99_us_upper = 16000; /* Establish new table epoch below. */
	p[1].p99_us_upper = 14000;
	check(&s,&r,p,2,400,400,4,2,0);
	check(&s,&r,p,2,500,500,5,2,0);
	check(&s,&r,p,2,600,600,6,2,1);
	/* An observed current profile and hysteresis can alter selection.
	 * Keep previous recommendation while it is still feasible during dwell.
	 */
	r.current_id = 2; r.switch_margin_uj = 100;
	check(&s,&r,p,2,700,700,7,2,1);
	check(&s,&r,p,2,800,800,8,2,1);
	check(&s,&r,p,2,900,900,9,2,1);
	check(&s,&r,p,2,2000,2000,10,2,1);
	check(&s,&r,p,2,3500,3500,11,2,1);
	check(&s,&r,p,2,5100,5100,12,2,1);
	check(&s,&r,p,2,5600,5600,13,2,2);
	/* Vendor thermal veto is immediate, no dwell. */
	r.vendor_thermal_ok = 0;
	check(&s,&r,p,2,5700,5700,14,2,0);
	r.vendor_thermal_ok = 1;
	check(&s,&r,p,2,5800,5800,15,2,0);
	check(&s,&r,p,2,5900,5900,16,2,0);
	check(&s,&r,p,2,6000,6000,17,2,2);
	/* Replay, stale data, and gap cannot accumulate confirmations. */
	check(&s,&r,p,2,6100,6000,17,2,0);
	check(&s,&r,p,2,9000,6100,18,2,0);
	check(&s,&r,p,2,9100,9100,19,2,0);
	check(&s,&r,p,2,9200,9200,20,2,0);
	check(&s,&r,p,2,9300,9300,21,2,2);
	r.opp_max[3] = 0;
	check(&s,&r,p,2,9400,9400,22,2,0);
	r.opp_max[3] = 4;
	r.deadline_us = 10000;
	check(&s,&r,p,2,9500,9500,23,2,0);
	r.deadline_us = 16667;
	r.age_ms = 2001;
	check(&s,&r,p,2,9600,9600,24,2,0);
	r.age_ms = 0;
	check(&s,&r,p,2,9700,9701,25,2,0);
	/* Older calibration table and clock rollback fail closed. */
	check(&s,&r,p,2,9800,9800,26,1,0);
	check(&s,&r,p,2,9700,9700,27,2,0);
	assert(s.clock_fault);
	check(&s,&r,p,2,10000,10000,28,2,0);
	printf("ReAdapt coordinator: %u checks passed\n", checks);
	return 0;
}
#endif
