"""Invariant tests for the scheduling spike. Run: python3.12 -m unittest -v test_sim

The integration tests re-derive the caps from the per-step trace
(``int_served`` and ``bg_used``) instead of trusting the ledger's own counters.
"""

import unittest
from dataclasses import replace

import sim
from sim import (STEPS_PER_WEEK, CapacityError, CapacityLedger, Forecast, NoBackground,
                 P0HumanGated, P1Fifo, P2Greedy, P3StaticReserve, P4Pacing, Params,
                 density_floor, generate_world, simulate)

TOL = 1e-6
BASE = Params()
FORECAST = Forecast(BASE)
FLOOR = density_floor(BASE)
SEEDS = (0, 1, 2, 3, 4)


def policies():
    return [NoBackground(), P0HumanGated(), P1Fifo(), P2Greedy(), P3StaticReserve(),
            P4Pacing(FORECAST, FLOOR)]


def run(policy, seed=0, params=BASE):
    world = generate_world(params, seed)
    metrics, s = simulate(world, policy, params, FLOOR, return_sim=True)
    return world, metrics, s


def total_use(s):
    return [a + b for a, b in zip(s.int_served, s.bg_used)]


def window_sums(use, n):
    return [sum(use[max(0, t - n + 1):t + 1]) for t in range(len(use))]


def week_cumulative(use):
    out, acc = [], 0.0
    for t, x in enumerate(use):
        if t % STEPS_PER_WEEK == 0:
            acc = 0.0
        acc += x
        out.append(acc)
    return out


class LedgerTests(unittest.TestCase):
    def test_rolling_window_accounting(self):
        led = CapacityLedger(weekly_budget=1e9, window_cap=100.0, window_steps=20)
        led.begin_step(0)
        led.consume(60.0)
        led.begin_step(1)
        led.consume(40.0)
        for t in range(2, 20):           # steps 0 and 1 are both still in the window
            led.begin_step(t)
            self.assertAlmostEqual(led.window_used(), 100.0)
            self.assertAlmostEqual(led.available(), 0.0)
        led.begin_step(20)               # step 0 (60 units) has rolled out
        self.assertAlmostEqual(led.window_used(), 40.0)
        self.assertAlmostEqual(led.available(), 60.0)
        led.begin_step(21)               # step 1 (40 units) has rolled out
        self.assertAlmostEqual(led.window_used(), 0.0)
        self.assertAlmostEqual(led.available(), 100.0)

    def test_window_matches_brute_force(self):
        led = CapacityLedger(1e9, 50.0, 20)
        history = []
        for t in range(200):
            led.begin_step(t)
            x = min(led.available(), (t * 7) % 11)
            led.consume(x)
            history.append(x)
            self.assertAlmostEqual(led.window_used(), sum(history[-20:]))
            self.assertLessEqual(sum(history[-20:]), 50.0 + TOL)

    def test_weekly_reset(self):
        led = CapacityLedger(weekly_budget=30.0, window_cap=1e9, window_steps=20)
        led.begin_step(0)
        led.consume(30.0)
        for t in (1, 100, STEPS_PER_WEEK - 1):
            led.begin_step(t)
            self.assertEqual(led.available(), 0.0)     # spent budget stays spent
        led.begin_step(STEPS_PER_WEEK)
        self.assertEqual(led.week_used, 0.0)
        self.assertAlmostEqual(led.available(), 30.0)  # fresh budget, nothing carried over

    def test_unused_budget_does_not_carry_over(self):
        led = CapacityLedger(30.0, 1e9, 20)
        led.begin_step(0)
        led.consume(5.0)
        led.begin_step(STEPS_PER_WEEK)
        self.assertAlmostEqual(led.available(), 30.0)  # not 55

    def test_overdraw_is_refused(self):
        led = CapacityLedger(30.0, 10.0, 20)
        led.begin_step(0)
        with self.assertRaises(CapacityError):
            led.consume(10.5)
        led.consume(10.0)
        with self.assertRaises(CapacityError):
            led.consume(0.1)


class CapInvariantTests(unittest.TestCase):
    def test_caps_never_exceeded(self):
        scenarios = [BASE, replace(BASE, load=3.0), replace(BASE, volatility=2.0)]
        for params in scenarios:
            for seed in SEEDS:
                for policy in policies():
                    with self.subTest(load=params.load, vol=params.volatility,
                                      seed=seed, policy=policy.name):
                        _, _, s = run(policy, seed, params)
                        use = total_use(s)
                        self.assertLessEqual(max(window_sums(use, params.window_steps)),
                                             params.window_cap + TOL)
                        self.assertLessEqual(max(week_cumulative(use)),
                                             params.weekly_budget + TOL)
                        self.assertGreaterEqual(min(use), 0.0)

    def test_weekly_reset_in_simulation(self):
        """Under heavy load the weekly budget runs dry, background work pauses,
        and it resumes right after the reset."""
        params = replace(BASE, load=3.0)
        _, _, s = run(P2Greedy(), 0, params)
        use, cum = total_use(s), week_cumulative(total_use(s))
        exhausted = [wk for wk in range(params.n_weeks - 1)
                     if cum[(wk + 1) * STEPS_PER_WEEK - 1] > params.weekly_budget - 1e-3]
        self.assertTrue(exhausted, "expected at least one exhausted week at load x3")
        for wk in exhausted:
            end = (wk + 1) * STEPS_PER_WEEK
            first_dry = next(t for t in range(wk * STEPS_PER_WEEK, end)
                             if cum[t] > params.weekly_budget - 1e-3)
            self.assertAlmostEqual(sum(use[first_dry + 1:end]), 0.0, places=3)
            self.assertGreater(sum(s.bg_used[end:end + 20]), 0.0)   # resumed after reset

    def test_interactive_priority(self):
        """Interactive demand gets all hard-cap headroom left at the start of the
        step; background never runs in a step where interactive was short."""
        params = replace(BASE, load=2.0)
        for seed in SEEDS:
            for policy in policies():
                with self.subTest(seed=seed, policy=policy.name):
                    world, m, s = run(policy, seed, params)
                    use = total_use(s)
                    week_so_far, starved, lost = 0.0, 0, 0.0
                    for t, demand in enumerate(world.demand):
                        if t % STEPS_PER_WEEK == 0:
                            week_so_far = 0.0
                        prior_window = sum(use[max(0, t - params.window_steps + 1):t])
                        headroom = max(0.0, min(params.window_cap - prior_window,
                                                params.weekly_budget - week_so_far))
                        self.assertAlmostEqual(s.int_served[t], min(demand, headroom), places=6)
                        if demand - s.int_served[t] > 1e-6:
                            self.assertEqual(s.bg_used[t], 0.0)
                            starved += 1
                            lost += demand - s.int_served[t]
                        week_so_far += use[t]
                    self.assertEqual(starved, m["starve_events"])
                    self.assertAlmostEqual(lost, m["starve_units"], places=4)


class DeterminismTests(unittest.TestCase):
    def test_identical_seeds_identical_results(self):
        for policy_index in range(len(policies())):
            a = run(policies()[policy_index], 7)
            b = run(policies()[policy_index], 7)
            self.assertEqual(a[0], b[0])                    # same world
            self.assertEqual(a[1], b[1])                    # same metrics, exactly
            self.assertEqual(a[2].bg_used, b[2].bg_used)    # same trace
            self.assertEqual(a[2].int_served, b[2].int_served)

    def test_different_seeds_differ(self):
        self.assertNotEqual(generate_world(BASE, 1).demand, generate_world(BASE, 2).demand)
        self.assertNotEqual(run(P2Greedy(), 1)[1], run(P2Greedy(), 2)[1])

    def test_world_is_shared_and_not_mutated(self):
        world = generate_world(BASE, 3)
        for policy in policies():
            simulate(world, policy, BASE, FLOOR)
        self.assertEqual(world, generate_world(BASE, 3))

    def test_noise_knob_changes_estimates_only(self):
        a = generate_world(BASE, 5)
        b = generate_world(replace(BASE, noise=0.0), 5)
        self.assertEqual(a.demand, b.demand)
        self.assertEqual([(t.value, t.cost, t.outcomes) for t in a.tasks],
                         [(t.value, t.cost, t.outcomes) for t in b.tasks])
        self.assertTrue(all(abs(t.obs.v_hat - t.value) < 1e-9 for t in b.tasks))
        self.assertTrue(any(abs(t.obs.v_hat - t.value) > 1e-3 for t in a.tasks))


class PolicyInvariantTests(unittest.TestCase):
    def test_task_accounting(self):
        for seed in SEEDS:
            for policy in policies():
                with self.subTest(seed=seed, policy=policy.name):
                    _, m, s = run(policy, seed)
                    self.assertAlmostEqual(sum(r.units for r in s.runs), sum(s.bg_used), places=4)
                    for r in s.runs:
                        self.assertLessEqual(r.attempts, BASE.max_attempts)
                        self.assertLessEqual(r.units, BASE.max_attempts * r.task.cost + TOL)
                        if r.status == sim.DONE:
                            dl = r.task.deadline
                            self.assertTrue(dl is None or r.done_step <= dl)
                        if r.start_step is not None and r.task.dep is not None:
                            dep = s.runs[r.task.dep]       # dependency finished first
                            self.assertEqual(dep.status, sim.DONE)
                            self.assertLessEqual(dep.done_step, r.start_step)
                    done_value = sum(r.task.value for r in s.runs if r.status == sim.DONE)
                    self.assertAlmostEqual(done_value, m["value"], places=6)
                    self.assertLessEqual(m["value_accepted"], m["value"] + TOL)

    def test_no_background_policy_does_nothing(self):
        _, m, s = run(NoBackground(), 0)
        self.assertEqual(sum(s.bg_used), 0.0)
        self.assertEqual(m["value"], 0.0)

    def test_static_reserve_is_respected(self):
        for reserve in (0.1, 0.3, 0.5):
            _, _, s = run(P3StaticReserve(reserve), 1, replace(BASE, load=2.0))
            use = total_use(s)
            win, cum = window_sums(use, BASE.window_steps), week_cumulative(use)
            for t, bg in enumerate(s.bg_used):
                if bg > 0.0:
                    self.assertLessEqual(win[t], (1 - reserve) * BASE.window_cap + TOL)
                    self.assertLessEqual(cum[t], (1 - reserve) * BASE.weekly_budget + TOL)

    def test_p4_never_runs_below_floor_and_paces(self):
        _, m, s = run(P4Pacing(FORECAST, FLOOR), 2, replace(BASE, load=2.0))
        self.assertGreater(m["tasks_declined"], 0)
        for r in s.runs:
            if r.task.obs.density_hat < FLOOR:
                self.assertEqual(r.status, sim.DECLINED)
                self.assertEqual(r.units, 0.0)
        cum = week_cumulative(total_use(s))
        for t, bg in enumerate(s.bg_used):       # never ahead of the linear burn curve
            if bg > 0.0:
                target = BASE.weekly_budget * ((t % STEPS_PER_WEEK) + 1) / STEPS_PER_WEEK
                self.assertLessEqual(cum[t], target + TOL)

    def test_p0_gates_every_attempt(self):
        _, m, s = run(P0HumanGated(), 0)
        self.assertEqual(m["value"], m["value_accepted"])
        self.assertEqual(m["attention_owed_min"], 0)
        resolved = sum(r.attempts + (r.status == sim.DONE) for r in s.runs)
        self.assertGreaterEqual(m["touches"], resolved)   # one review per resolved attempt

    def test_policies_only_see_estimates(self):
        self.assertEqual(set(sim.TaskView._fields),
                         {"id", "project", "arrival", "v_hat", "c_hat", "p_hat",
                          "density_hat", "deadline", "dep"})


if __name__ == "__main__":
    unittest.main()
