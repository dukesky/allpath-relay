"""Spike: scheduling perishable flat-rate agent capacity (stdlib-only simulation).

This is a FORMULATION CHECK, not a forecast. Every number in ``Params`` is an
assumption. See RESULTS.md for the formulation and the limitations.

Model in one paragraph
----------------------
Time advances in 15-minute steps over a 4-week horizon. A subscription gives a
weekly budget ``W`` (hard reset every 7 days, unused units expire) and a rolling
5-hour cap ``S`` (sum of use over the last 20 steps). The owner's interactive
use and the background agents draw from the same two pools; interactive demand
is always served first inside a step. Background tasks arrive by Poisson
processes; the scheduler sees only noisy estimates. A policy decides (a) which
task gets a free agent slot, (b) how many units background work may burn this
step, (c) whether a task is admitted at all, and (d) whether the human must
gate every attempt.

Order of events inside one step ``t``
-------------------------------------
1. capacity ledger rolls (window slides, weekly reset on step % 672 == 0)
2. tasks past their deadline expire
3. new tasks arrive and are admitted or declined
4. the human may "check in" and work through the attention queue
5. interactive demand is served (priority) -- shortfalls are starvation
6. background: fill free slots, then burn up to the policy's allowance
7. bookkeeping for the idle-while-capacity-available metric

Everything exogenous (interactive demand, human check-ins, tasks, attempt
outcomes, minutes per human touch) is generated up front from the seed and is
identical across policies, so policy comparisons are paired.
"""

from __future__ import annotations

import math
import random
from collections import deque, namedtuple
from dataclasses import dataclass

STEP_MINUTES = 15
STEPS_PER_HOUR = 4
STEPS_PER_DAY = 96
STEPS_PER_WEEK = 672
EPS = 1e-9

BUSY, FREE, BLIND = "busy", "free", "blind"

# Relative likelihood that the owner starts an interactive session, by hour of
# day (0..23). ASSUMED shape: nothing 02-07h, peaks 09-12h, 14-17h, 20-22h.
HOUR_WEIGHT = (0.3, 0.1, 0.0, 0.0, 0.0, 0.0, 0.0, 0.2, 0.6, 1.0, 1.0, 1.0,
               0.6, 0.8, 1.0, 1.0, 1.0, 0.8, 0.5, 0.6, 0.9, 0.9, 0.7, 0.5)
WEEKEND_WEIGHT = 0.7


# --------------------------------------------------------------------------
# Parameters (ALL ASSUMED)
# --------------------------------------------------------------------------
@dataclass(frozen=True)
class Params:
    # horizon
    n_weeks: int = 4
    # capacity
    weekly_budget: float = 1500.0      # W, units per week
    window_cap: float = 100.0          # S, units per rolling 5 hours
    window_steps: int = 20             # 5 hours of 15-minute steps
    n_slots: int = 3                   # concurrent background agents
    slot_rate: float = 4.0             # max units one agent burns per step
    # interactive demand
    p_busy_week: float = 0.6
    session_start_busy: float = 0.031  # per idle step, times hour/day weights
    session_start_free: float = 0.145
    session_mean_steps: float = 6.0    # mean session length (1.5 h)
    demand_mean: float = 4.0           # units per active step
    demand_sigma: float = 0.6          # lognormal sigma of per-step demand
    week_intensity_sigma: float = 0.25 # lognormal sigma of a per-week multiplier
    volatility: float = 1.0            # scales the two sigmas above (sweep knob)
    # background tasks
    project_rates: tuple = (12.0, 9.0, 7.0, 4.0)       # arrivals per week
    project_value_mult: tuple = (1.0, 1.5, 0.7, 2.0)
    load: float = 1.0                  # scales all arrival rates (sweep knob)
    value_median: float = 10.0
    value_sigma: float = 1.2           # heavy tail: top 10% carry ~47% of value
    value_cost_exponent: float = 0.5   # bigger tasks tend to be worth more
    cost_median: float = 20.0
    cost_sigma: float = 0.8
    cost_min: float = 2.0
    cost_max: float = 150.0
    p_alpha: float = 6.0               # success prob per attempt ~ Beta(6, 2)
    p_beta: float = 2.0
    p_min: float = 0.30
    p_max: float = 0.98
    max_attempts: int = 3              # first try + 2 retries
    p_deadline: float = 0.25
    deadline_days: tuple = (1.0, 10.0)
    p_dependency: float = 0.15
    dependency_lookback_days: float = 7.0
    p_decision: float = 0.30           # task needs one human decision mid-task
    decision_frac: tuple = (0.2, 0.8)  # where in the attempt the question comes
    # what the scheduler sees
    noise: float = 1.0                 # scales the three noise levels (sweep knob)
    value_est_sigma: float = 0.7
    cost_est_sigma: float = 0.5
    p_est_sd: float = 0.10
    # human attention
    checkins_per_day_busy: float = 2.0
    checkins_per_day_free: float = 8.0
    checkin_budget_busy: float = 10.0  # minutes of attention per check-in
    checkin_budget_free: float = 20.0
    attention_scale: float = 1.0       # scales check-ins per day (sweep knob)
    waking_hours: tuple = (8, 23)      # check-ins only in [8:00, 23:00)
    decision_minutes_median: float = 4.0
    review_minutes_median: float = 8.0
    minutes_sigma: float = 0.5

    @property
    def n_steps(self) -> int:
        return self.n_weeks * STEPS_PER_WEEK


# --------------------------------------------------------------------------
# Exogenous world
# --------------------------------------------------------------------------
# What a policy is allowed to see about a task (estimates only).
TaskView = namedtuple(
    "TaskView", "id project arrival v_hat c_hat p_hat density_hat deadline dep")


@dataclass(frozen=True)
class Task:
    id: int
    project: int
    arrival: int                 # step
    value: float                 # true value v (hidden from the scheduler)
    cost: float                  # true cost c per attempt (hidden)
    p_success: float             # true success probability per attempt (hidden)
    outcomes: tuple              # pre-drawn success/failure of attempts 1..3
    deadline: int | None         # step by which it must be complete, or None
    dep: int | None              # id of a task that must complete first
    decision_at: float | None    # units into attempt 1 where a decision is needed
    decision_minutes: float
    review_minutes: tuple        # minutes to review attempt k
    obs: TaskView                # the scheduler's view

    @property
    def true_density(self) -> float:
        return self.value * self.p_success / self.cost


@dataclass(frozen=True)
class World:
    seed: int
    regimes: tuple               # per week: BUSY or FREE
    demand: tuple                # interactive demand per step (units)
    checkin_budget: tuple        # attention minutes available per step (0 = none)
    tasks: tuple


def _clip(x, lo, hi):
    return lo if x < lo else hi if x > hi else x


def interactive_path(p: Params, regimes, rng: random.Random, n_steps: int):
    """Owner's interactive demand per step.

    A two-state (idle/active) chain: an idle owner starts a session with a
    probability shaped by hour of day, weekday/weekend, the week's regime and a
    per-week intensity multiplier; a session continues with a fixed probability.
    While active, demand per step is lognormal with mean ``demand_mean``.
    """
    sigma = p.demand_sigma * p.volatility
    mu = math.log(p.demand_mean) - sigma * sigma / 2.0
    wsig = p.week_intensity_sigma * p.volatility
    p_continue = 1.0 - 1.0 / p.session_mean_steps
    demand = [0.0] * n_steps
    active = False
    base = mult = 0.0
    for t in range(n_steps):
        siw = t % STEPS_PER_WEEK
        if siw == 0:
            regime = regimes[min(t // STEPS_PER_WEEK, len(regimes) - 1)]
            base = p.session_start_busy if regime == BUSY else p.session_start_free
            mult = math.exp(wsig * rng.gauss(0.0, 1.0) - wsig * wsig / 2.0)
        hour = (siw % STEPS_PER_DAY) // STEPS_PER_HOUR
        weekend = siw // STEPS_PER_DAY >= 5
        u, z = rng.random(), rng.gauss(0.0, 1.0)   # always drawn: keeps streams aligned
        if active:
            active = u < p_continue
        else:
            w = HOUR_WEIGHT[hour] * (WEEKEND_WEIGHT if weekend else 1.0)
            active = u < base * mult * w
        if active:
            demand[t] = math.exp(mu + sigma * z)
    return demand


def checkin_path(p: Params, regimes, rng: random.Random, n_steps: int):
    """Human-attention process: random check-ins during waking hours.

    Each check-in brings a fixed budget of attention minutes (smaller and rarer
    in busy weeks). Request latency is not drawn directly; it emerges from this
    process and from the queue, and ranges from minutes to days.
    """
    lo, hi = p.waking_hours
    waking_steps = (hi - lo) * STEPS_PER_HOUR
    budget = [0.0] * n_steps
    for t in range(n_steps):
        siw = t % STEPS_PER_WEEK
        hour = (siw % STEPS_PER_DAY) // STEPS_PER_HOUR
        busy = regimes[t // STEPS_PER_WEEK] == BUSY
        u = rng.random()
        if lo <= hour < hi:
            per_day = p.checkins_per_day_busy if busy else p.checkins_per_day_free
            if u < p.attention_scale * per_day / waking_steps:
                budget[t] = p.checkin_budget_busy if busy else p.checkin_budget_free
    return budget


def generate_tasks(p: Params, seed, n_steps: int):
    """Poisson arrivals per project; true attributes and noisy estimates."""
    rng = random.Random(f"{seed}/tasks")
    est = random.Random(f"{seed}/estimates")   # separate stream: the noise knob
    arrivals = []                              # never changes the true tasks
    for k, rate in enumerate(p.project_rates):
        lam = rate * p.load / STEPS_PER_WEEK
        t = rng.expovariate(lam)
        while t < n_steps:
            arrivals.append((int(t), k))
            t += rng.expovariate(lam)
    arrivals.sort()
    tasks = []
    lookback = int(p.dependency_lookback_days * STEPS_PER_DAY)
    for i, (arr, k) in enumerate(arrivals):
        cost = _clip(p.cost_median * math.exp(p.cost_sigma * rng.gauss(0, 1)),
                     p.cost_min, p.cost_max)
        value = (p.value_median * p.project_value_mult[k]
                 * math.exp(p.value_sigma * rng.gauss(0, 1))
                 * (cost / p.cost_median) ** p.value_cost_exponent)
        prob = _clip(rng.betavariate(p.p_alpha, p.p_beta), p.p_min, p.p_max)
        outcomes = tuple(rng.random() < prob for _ in range(p.max_attempts))
        u_dl, d_days = rng.random(), rng.uniform(*p.deadline_days)
        deadline = arr + int(d_days * STEPS_PER_DAY) if u_dl < p.p_deadline else None
        u_dep, u_pick = rng.random(), rng.random()
        dep = None
        if u_dep < p.p_dependency:
            earlier = [x.id for x in tasks
                       if x.project == k and x.arrival >= arr - lookback]
            if earlier:
                dep = earlier[int(u_pick * len(earlier))]
        u_dec, frac = rng.random(), rng.uniform(*p.decision_frac)
        decision_at = frac * cost if u_dec < p.p_decision else None
        dec_min = p.decision_minutes_median * math.exp(p.minutes_sigma * rng.gauss(0, 1))
        rev_min = tuple(p.review_minutes_median * math.exp(p.minutes_sigma * rng.gauss(0, 1))
                        for _ in range(p.max_attempts))
        zv, zc, zp = est.gauss(0, 1), est.gauss(0, 1), est.gauss(0, 1)
        v_hat = value * math.exp(p.noise * p.value_est_sigma * zv)
        c_hat = cost * math.exp(p.noise * p.cost_est_sigma * zc)
        p_hat = _clip(prob + p.noise * p.p_est_sd * zp, 0.05, 0.99)
        obs = TaskView(i, k, arr, v_hat, c_hat, p_hat, v_hat * p_hat / c_hat, deadline, dep)
        tasks.append(Task(i, k, arr, value, cost, prob, outcomes, deadline, dep,
                          decision_at, dec_min, rev_min, obs))
    return tasks


def generate_world(p: Params, seed) -> World:
    n = p.n_steps
    r = random.Random(f"{seed}/regime")
    regimes = tuple(BUSY if r.random() < p.p_busy_week else FREE for _ in range(p.n_weeks))
    demand = interactive_path(p, regimes, random.Random(f"{seed}/interactive"), n)
    checkins = checkin_path(p, regimes, random.Random(f"{seed}/attention"), n)
    tasks = generate_tasks(p, seed, n)
    return World(seed, regimes, tuple(demand), tuple(checkins), tuple(tasks))


# --------------------------------------------------------------------------
# Capacity ledger (the two hard caps)
# --------------------------------------------------------------------------
class CapacityError(RuntimeError):
    pass


class CapacityLedger:
    """Tracks the weekly budget and the rolling window; refuses to exceed either.

    ``window_used()`` at step t is the total consumed in steps t-(n-1) .. t.
    The weekly counter resets on steps that are multiples of 672.
    """

    def __init__(self, weekly_budget, window_cap, window_steps):
        self.weekly_budget = weekly_budget
        self.window_cap = window_cap
        self.week_used = 0.0
        self._previous = deque([0.0] * (window_steps - 1), maxlen=window_steps - 1)
        self._previous_sum = 0.0
        self._current = 0.0
        self.t = -1

    def begin_step(self, t):
        if self.t >= 0:
            self._previous.append(self._current)   # oldest step falls out
        self._previous_sum = sum(self._previous)   # re-summed: no float drift
        self._current = 0.0
        self.t = t
        if t % STEPS_PER_WEEK == 0:
            self.week_used = 0.0

    def window_used(self):
        return self._previous_sum + self._current

    def available(self):
        return max(0.0, min(self.window_cap - self.window_used(),
                            self.weekly_budget - self.week_used))

    def consume(self, x):
        if x < 0 or x > self.available() + EPS:
            raise CapacityError(f"step {self.t}: cannot consume {x}")
        self._current += x
        self.week_used += x


# --------------------------------------------------------------------------
# Interactive-demand forecast (used only by P4)
# --------------------------------------------------------------------------
class Forecast:
    """Empirical forecast of the owner's interactive demand.

    Stands in for "learned from past telemetry": it is fitted once on separate
    calibration weeks drawn from the base-case generator (never on experiment
    seeds). For each regime (and a regime-blind mixture) it stores
      * mean and sd of demand remaining until the weekly reset, per step of week
      * the q-quantile of demand over the next 19 steps, by hour of day,
        weekday/weekend and whether the owner is active right now.
    """

    def __init__(self, p: Params, n_weeks=300, quantile=0.90):
        n = STEPS_PER_WEEK + p.window_steps
        paths = {}
        for regime in (BUSY, FREE):
            paths[regime] = [
                interactive_path(p, (regime, regime),
                                 random.Random(f"calibration/{regime}/{i}"), n)
                for i in range(n_weeks)]
        n_busy = round(n_weeks * p.p_busy_week)
        paths[BLIND] = paths[BUSY][:n_busy] + paths[FREE][:n_weeks - n_busy]
        self.quantile = quantile
        self.rem_mean, self.rem_sd, self.win_q, self.win_q_active = {}, {}, {}, {}
        for regime, ps in paths.items():
            self._fit(regime, ps, p.window_steps)

    def _fit(self, regime, paths, window_steps):
        W = STEPS_PER_WEEK
        s1, s2 = [0.0] * W, [0.0] * W
        buckets, active_all = {}, []
        for d in paths:
            prefix = [0.0]
            for x in d:
                prefix.append(prefix[-1] + x)
            for s in range(W):
                rem = prefix[W] - prefix[s + 1]            # steps s+1 .. 671
                s1[s] += rem
                s2[s] += rem * rem
                fwd = prefix[s + window_steps] - prefix[s + 1]   # next 19 steps
                active = d[s] > 0.0
                hour = (s % STEPS_PER_DAY) // STEPS_PER_HOUR
                weekend = s // STEPS_PER_DAY >= 5
                buckets.setdefault((hour, weekend, active), []).append(fwd)
                if active:
                    active_all.append(fwd)
        n = len(paths)
        self.rem_mean[regime] = [a / n for a in s1]
        self.rem_sd[regime] = [math.sqrt(max(0.0, b / n - (a / n) ** 2))
                               for a, b in zip(s1, s2)]
        self.win_q_active[regime] = _quantile(active_all, self.quantile)
        self.win_q[regime] = {k: _quantile(v, self.quantile)
                              for k, v in buckets.items() if len(v) >= 30}

    def remaining_week(self, regime, step_in_week):
        return self.rem_mean[regime][step_in_week], self.rem_sd[regime][step_in_week]

    def next_window(self, regime, hour, weekend, active):
        q = self.win_q[regime].get((hour, weekend, active))
        if q is None:   # too few samples (e.g. active at 04:00): pooled fallback
            q = self.win_q_active[regime] if active else 0.0
        return q


def _quantile(xs, q):
    """Nearest-rank quantile; 0.0 for an empty list."""
    if not xs:
        return 0.0
    ys = sorted(xs)
    return ys[min(len(ys) - 1, max(0, math.ceil(q * len(ys)) - 1))]


def density_floor(p: Params, quantile=0.25, n_worlds=50):
    """Value-density floor = a quantile of estimated density on calibration tasks."""
    if quantile <= 0:
        return 0.0
    xs = [t.obs.density_hat
          for i in range(n_worlds)
          for t in generate_tasks(p, f"calibration/{i}", p.n_steps)]
    return _quantile(xs, quantile)


# --------------------------------------------------------------------------
# Policies
# --------------------------------------------------------------------------
class View:
    """What a policy may look at when deciding (no hidden task fields)."""
    __slots__ = ("t", "step_in_week", "hour", "weekend", "regime", "owner_active",
                 "week_used", "window_used", "weekly_budget", "window_cap")


class Policy:
    """Interface. A policy answers four questions.

    admit(task)      -> may this task ever run?
    allowance(view)  -> max background units this step (the simulator clips it
                        to the hard-cap headroom left after interactive use)
    priority(task)   -> which ready task gets a free slot (higher first)
    plus two flags:
      gate_every_attempt    -> the human must review each attempt (P0)
      release_slot_on_block -> a task waiting for a human decision gives its
                               agent slot back instead of holding it
    """
    name = "policy"
    gate_every_attempt = False
    release_slot_on_block = False

    def admit(self, task: TaskView, view: View) -> bool:
        return True

    def allowance(self, view: View) -> float:
        return math.inf

    def priority(self, task: TaskView, view: View) -> float:
        raise NotImplementedError


class NoBackground(Policy):
    """REF: no background agents at all. Shows the owner's self-inflicted cap hits."""
    name = "REF no-background"

    def allowance(self, view):
        return 0.0

    def priority(self, task, view):
        return 0.0


class P1Fifo(Policy):
    """P1: autonomous, first come first served, no reserve."""
    name = "P1 FIFO"

    def __init__(self, release_slot_on_block=False):
        self.release_slot_on_block = release_slot_on_block

    def priority(self, task, view):
        return -task.arrival


class P2Greedy(Policy):
    """P2: autonomous, greedy by estimated value density v_hat * p_hat / c_hat."""
    name = "P2 greedy"

    def __init__(self, release_slot_on_block=False):
        self.release_slot_on_block = release_slot_on_block

    def priority(self, task, view):
        return task.density_hat


class P0HumanGated(P2Greedy):
    """P0: status quo. Same ordering as P2 (the human picks what looks best), but
    every attempt waits in the human's queue for review before the task can
    continue or complete, and the agent slot is held while it waits."""
    name = "P0 human-gated"
    gate_every_attempt = True


class P3StaticReserve(P2Greedy):
    """P3: P2 plus a static reserve. Background may only burn while total use
    stays below (1 - reserve) of BOTH the 5-hour cap and the weekly budget.

    reserve = 0.30 by default: the long-run mean interactive share of the
    weekly budget under the assumed demand model (0.6 * 15% + 0.4 * 49% = 29%),
    rounded.  ``floor`` is 0 for P3 proper; it exists only for the ablation
    row "P3 + floor".
    """
    name = "P3 greedy+static reserve"

    def __init__(self, reserve=0.30, release_slot_on_block=False, floor=0.0):
        super().__init__(release_slot_on_block)
        self.reserve = reserve
        self.floor = floor

    def admit(self, task, view):
        return task.density_hat >= self.floor

    def allowance(self, view):
        keep = 1.0 - self.reserve
        return max(0.0, min(keep * view.window_cap - view.window_used,
                            keep * view.weekly_budget - view.week_used))


class P4Pacing(Policy):
    """P4: pacing with a shrinking protection level.

    Weekly pool. Background may burn only while total use stays below BOTH
      * the target burn curve  W * (elapsed fraction of the week)   [pacing]
      * W - protection, where protection = forecast of interactive demand
        still to come before the reset (mean + z * sd). It shrinks to zero as
        the reset approaches, releasing capacity that is about to expire.
    5-hour pool. Background must leave room for the q-quantile of interactive
    demand over the next 5 hours (near zero at night, large while the owner is
    in a session).
    Admission. Tasks whose estimated density is below ``floor`` never run.
    Ordering. density_hat * (1 + age / age_scale): a week of waiting doubles
    priority so nothing above the floor starves.
    Blocking. A task waiting for a human decision releases its slot.

    Fixed from first principles, not tuned:
      z = 1.2816 and the forecast's q = 0.90 -> Littlewood's rule with one unit
        of starved interactive use valued at 10x a background unit;
      linear burn curve -> exhausts the budget exactly at the reset;
      age_scale = 7 days -> one reset cycle;
      floor = bottom quartile of estimated density on calibration tasks.
    ``bias`` and ``regime_blind`` deliberately corrupt the forecast (sweep).
    The ``use_*`` switches exist only for the ablation table.
    """
    name = "P4 pacing+shrinking protection"

    def __init__(self, forecast: Forecast, floor: float, z=1.2816, age_days=7.0,
                 bias=1.0, regime_blind=False, use_pacing=True, use_aging=True,
                 release_slot_on_block=True):
        self.forecast, self.floor, self.z = forecast, floor, z
        self.age_scale = age_days * STEPS_PER_DAY
        self.bias, self.regime_blind = bias, regime_blind
        self.use_pacing, self.use_aging = use_pacing, use_aging
        self.release_slot_on_block = release_slot_on_block

    def admit(self, task, view):
        return task.density_hat >= self.floor

    def allowance(self, view):
        regime = BLIND if self.regime_blind else view.regime
        mean, sd = self.forecast.remaining_week(regime, view.step_in_week)
        weekly_limit = view.weekly_budget - self.bias * (mean + self.z * sd)
        if self.use_pacing:
            elapsed = (view.step_in_week + 1) / STEPS_PER_WEEK
            weekly_limit = min(weekly_limit, view.weekly_budget * elapsed)
        protect_window = self.bias * self.forecast.next_window(
            regime, view.hour, view.weekend, view.owner_active)
        return max(0.0, min(weekly_limit - view.week_used,
                            view.window_cap - protect_window - view.window_used))

    def priority(self, task, view):
        if not self.use_aging:
            return task.density_hat
        return task.density_hat * (1.0 + (view.t - task.arrival) / self.age_scale)


# --------------------------------------------------------------------------
# Simulation
# --------------------------------------------------------------------------
# task states
WAITING, RUNNING, BLOCKED, AWAIT_REVIEW, RESUMABLE = "waiting", "running", "blocked", "await_review", "resumable"
DONE, FAILED, EXPIRED, DECLINED, CANCELLED = "done", "failed", "expired", "declined", "cancelled"
TERMINAL_BAD = (FAILED, EXPIRED, DECLINED, CANCELLED)
HEADROOM_UNIT = 1.0   # "capacity was available" = at least this much hard-cap headroom


class _Run:
    """Mutable per-simulation state of one task."""
    __slots__ = ("task", "status", "attempts", "progress", "units", "decision_done",
                 "slot", "start_step", "done_step", "unblocked_step")

    def __init__(self, task):
        self.task = task
        self.status = WAITING
        self.attempts = 0          # finished (failed) attempts so far
        self.progress = 0.0        # units into the current attempt
        self.units = 0.0           # all units ever spent on this task
        self.decision_done = task.decision_at is None
        self.slot = None
        self.start_step = None     # step of the first unit of work
        self.done_step = None
        self.unblocked_step = 0


class Simulation:
    def __init__(self, world: World, policy: Policy, p: Params, makework_density=0.0):
        self.w, self.policy, self.p = world, policy, p
        self.makework_density = makework_density
        self.ledger = CapacityLedger(p.weekly_budget, p.window_cap, p.window_steps)
        self.runs = [_Run(t) for t in world.tasks]
        self.live = []                       # arrived, not finished
        self.slots = [None] * p.n_slots
        self.blocking_q = deque()            # decisions and gating reviews (FIFO)
        self.review_q = deque()              # non-gating acceptance reviews (FIFO)
        self.next_arrival = 0
        self.view = View()
        self.view.weekly_budget, self.view.window_cap = p.weekly_budget, p.window_cap
        n = p.n_steps
        # per-step trace (also what the tests check the caps against)
        self.int_served = [0.0] * n
        self.bg_used = [0.0] * n
        # counters
        self.m = dict(value=0.0, value_accepted=0.0, wasted_failed=0.0, abandoned=0.0,
                      makework=0.0, starve_events=0, starve_units=0.0, touches=0,
                      attention_min=0.0, ready_steps=0, idle_steps=0)
        self.cycle_hours = []
        self.block_latency_hours = []

    # ---- main loop -------------------------------------------------------
    def run(self):
        for t in range(self.p.n_steps):
            self.ledger.begin_step(t)
            self._expire(t)
            self._arrive(t)
            if self.w.checkin_budget[t] > 0.0:
                self._human_checkin(t, self.w.checkin_budget[t])
            self._serve_interactive(t)
            worked = self._background(t)
            self._count_idle(worked)
            self.live = [r for r in self.live if r.status not in TERMINAL_BAD and r.status != DONE]
        return self._metrics()

    def _update_view(self, t):
        v, siw = self.view, t % STEPS_PER_WEEK
        v.t, v.step_in_week = t, siw
        v.hour = (siw % STEPS_PER_DAY) // STEPS_PER_HOUR
        v.weekend = siw // STEPS_PER_DAY >= 5
        v.regime = self.w.regimes[t // STEPS_PER_WEEK]
        v.owner_active = self.w.demand[t] > 0.0
        v.week_used, v.window_used = self.ledger.week_used, self.ledger.window_used()

    # ---- step phases -----------------------------------------------------
    def _expire(self, t):
        for r in self.live:
            dl = r.task.deadline
            if dl is not None and t >= dl and r.status not in (DONE,) + TERMINAL_BAD:
                self.m["abandoned"] += r.progress
                self._finish(r, EXPIRED)

    def _arrive(self, t):
        tasks = self.w.tasks
        if self.next_arrival < len(tasks) and tasks[self.next_arrival].arrival == t:
            self._update_view(t)
        while self.next_arrival < len(tasks) and tasks[self.next_arrival].arrival == t:
            r = self.runs[self.next_arrival]
            self.next_arrival += 1
            if self.policy.admit(r.task.obs, self.view):
                self.live.append(r)
            else:
                r.status = DECLINED

    def _human_checkin(self, t, budget):
        """Blocking items first (they unblock agents), then acceptance reviews.
        An item is started whenever any budget is left, so the last item of a
        check-in may overrun."""
        for queue in (self.blocking_q, self.review_q):
            while budget > 0.0 and queue:
                kind, r, minutes, created = queue.popleft()
                if kind != "accept" and r.status not in (BLOCKED, AWAIT_REVIEW):
                    continue               # task expired while waiting: no touch
                budget -= minutes
                self.m["touches"] += 1
                self.m["attention_min"] += minutes
                if kind == "accept":
                    self.m["value_accepted"] += r.task.value
                    continue
                self.block_latency_hours.append((t - created) / STEPS_PER_HOUR)
                if kind == "decision":
                    r.decision_done = True
                    r.unblocked_step = t
                    r.status = RUNNING if r.slot is not None else RESUMABLE
                else:                      # gating review of a finished attempt (P0)
                    self._resolve_attempt(r, t, accepted=True)

    def _serve_interactive(self, t):
        demand = self.w.demand[t]
        if demand <= 0.0:
            return
        served = min(demand, self.ledger.available())
        if served > 0.0:
            self.ledger.consume(served)
            self.int_served[t] = served
        if demand - served > EPS:
            self.m["starve_events"] += 1
            self.m["starve_units"] += demand - served

    def _background(self, t):
        """Returns the set of task ids that received work this step."""
        worked = set()
        self._update_view(t)
        allow = min(self.policy.allowance(self.view), self.ledger.available())
        if allow <= EPS:
            return worked
        self._fill_slots()
        for r in list(self.slots):
            if r is None or r.status != RUNNING or allow <= EPS:
                continue
            task = r.task
            target = task.cost if r.decision_done else min(task.decision_at, task.cost)
            x = min(self.p.slot_rate, target - r.progress, allow)
            if x > 0.0:
                self.ledger.consume(x)
                self.bg_used[t] += x
                allow -= x
                if r.start_step is None:
                    r.start_step = t
                r.progress += x
                r.units += x
                worked.add(task.id)
                if task.true_density < self.makework_density:
                    self.m["makework"] += x
            if not r.decision_done and r.progress >= task.decision_at - EPS:
                r.status = BLOCKED
                self.blocking_q.append(("decision", r, task.decision_minutes, t))
                if self.policy.release_slot_on_block:
                    self._free_slot(r)
            elif r.progress >= task.cost - EPS:
                if self.policy.gate_every_attempt:
                    r.status = AWAIT_REVIEW
                    self.blocking_q.append(("review", r, task.review_minutes[r.attempts], t))
                else:
                    self._resolve_attempt(r, t + 1, accepted=False)
        return worked

    def _fill_slots(self):
        free = [i for i, s in enumerate(self.slots) if s is None]
        if not free:
            return
        resumable = sorted((r for r in self.live if r.status == RESUMABLE),
                           key=lambda r: (r.unblocked_step, r.task.id))
        ready = [r for r in self.live if r.status == WAITING and self._deps_ok(r)]
        ready.sort(key=lambda r: (-self.policy.priority(r.task.obs, self.view), r.task.id))
        for r in resumable + ready:
            if not free:
                break
            r.slot = free.pop(0)
            self.slots[r.slot] = r
            r.status = RUNNING

    def _count_idle(self, worked):
        headroom = self.ledger.available() >= HEADROOM_UNIT
        for r in self.live:
            if r.status in (RUNNING, RESUMABLE) or (r.status == WAITING and self._deps_ok(r)):
                self.m["ready_steps"] += 1
                if headroom and r.task.id not in worked:
                    self.m["idle_steps"] += 1

    # ---- task transitions ------------------------------------------------
    def _deps_ok(self, r):
        dep = r.task.dep
        if dep is None:
            return True
        status = self.runs[dep].status
        if status in TERMINAL_BAD:
            self._finish(r, CANCELLED)
            return False
        return status == DONE

    def _resolve_attempt(self, r, step, accepted):
        """The attempt's outcome becomes known at ``step``."""
        task = r.task
        if task.outcomes[r.attempts]:
            self.m["value"] += task.value
            self.cycle_hours.append((step - task.arrival) / STEPS_PER_HOUR)
            if accepted:
                self.m["value_accepted"] += task.value
            else:
                self.review_q.append(("accept", r, task.review_minutes[r.attempts], step))
            r.done_step = step
            self._finish(r, DONE)
            return
        self.m["wasted_failed"] += task.cost
        r.attempts += 1
        r.progress = 0.0
        if r.attempts >= self.p.max_attempts:
            self._finish(r, FAILED)
        else:                              # back to the queue for a retry
            self._free_slot(r)
            r.status = WAITING

    def _finish(self, r, status):
        self._free_slot(r)
        r.status = status

    def _free_slot(self, r):
        if r.slot is not None:
            self.slots[r.slot] = None
            r.slot = None

    # ---- results ---------------------------------------------------------
    def _metrics(self):
        p, m = self.p, self.m
        owed = sum(minutes for kind, _, minutes, _ in self.review_q)
        total_min = m["attention_min"] + owed
        int_demand = sum(self.w.demand)
        int_served, bg = sum(self.int_served), sum(self.bg_used)
        count = lambda s: sum(1 for r in self.runs if r.status == s)
        used = {BUSY: 0.0, FREE: 0.0}
        weeks = {BUSY: 0, FREE: 0}
        for wk, regime in enumerate(self.w.regimes):
            a, b = wk * STEPS_PER_WEEK, (wk + 1) * STEPS_PER_WEEK
            used[regime] += sum(self.int_served[a:b]) + sum(self.bg_used[a:b])
            weeks[regime] += 1
        util = lambda g: used[g] / (p.weekly_budget * weeks[g]) if weeks[g] else None
        return {
            "value": m["value"],
            "value_accepted": m["value_accepted"],
            "utilisation": (int_served + bg) / (p.weekly_budget * p.n_weeks),
            "utilisation_busy_weeks": util(BUSY),
            "utilisation_free_weeks": util(FREE),
            "bg_units": bg,
            "interactive_units": int_served,
            "interactive_demand": int_demand,
            "wasted_failed_units": m["wasted_failed"],
            "abandoned_units": m["abandoned"],
            "makework_units": m["makework"],
            "starve_events": m["starve_events"],
            "starve_units": m["starve_units"],
            "starve_share": m["starve_units"] / int_demand if int_demand > 0 else None,
            "cycle_mean_h": _mean(self.cycle_hours),
            "cycle_p90_h": _quantile(self.cycle_hours, 0.90) if self.cycle_hours else None,
            "touches": m["touches"],
            "attention_min": m["attention_min"],
            "attention_owed_min": owed,
            "value_per_attention_min": m["value"] / total_min if total_min > 0 else None,
            "idle_share": m["idle_steps"] / m["ready_steps"] if m["ready_steps"] else None,
            "block_latency_mean_h": _mean(self.block_latency_hours),
            "tasks_arrived": len(self.runs),
            "tasks_done": count(DONE),
            "tasks_failed": count(FAILED),
            "tasks_expired": count(EXPIRED),
            "tasks_declined": count(DECLINED),
            "tasks_cancelled": count(CANCELLED),
        }


def _mean(xs):
    return sum(xs) / len(xs) if xs else None


def simulate(world: World, policy: Policy, p: Params, makework_density=0.0, return_sim=False):
    """Run one policy on one world. ``makework_density`` only labels a metric."""
    sim = Simulation(world, policy, p, makework_density)
    metrics = sim.run()
    return (metrics, sim) if return_sim else metrics
