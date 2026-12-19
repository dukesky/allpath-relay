# Spike: scheduling perishable flat-rate agent capacity

**What this is.** A formulation check: can "turn idle subscription capacity into finished
background work without starving the owner" be written as a scheduling problem with
measurable outcomes, and do simple policies order in a sensible way?

**What this is not.** A forecast. Every input is invented (see the ASSUMED table). The
numbers below describe the toy model, not the owner's real weeks. No simulated gain in
this document should be read as an expected real-world gain.

Everything here was produced by `run_experiment.py` (200 seeds, the same seeds for every
policy, stdlib only, no network). Tables are pasted from its output unedited.

## 1. Formulation

Discrete time, 15-minute steps `t`, horizon 4 weeks (2688 steps).

**State** at step `t`
- capacity: units used so far this week `u_t`; use in each of the last 20 steps (the rolling 5-hour window)
- backlog: for each task its status, progress in the current attempt, attempts used, and what the scheduler can see about it (`v̂`, `ĉ`, `p̂`, deadline, dependency)
- agent slots: which task holds each of the 3 slots
- human queue: pending decisions and reviews
- clock: step of week (hour, weekday/weekend), the week's regime (busy / free), whether the owner is active right now

**Exogenous randomness** (generated up front from the seed, identical for all policies):
interactive demand `d_t`, task arrivals and their true `v, c, p`, attempt outcomes, human
check-in times, minutes per human touch.

**Actions** (what a policy decides)
1. admit or decline each arriving task
2. `a_t ≥ 0`: how many units background work may burn in this step
3. which ready task gets a free slot
4. structural switches: is every attempt gated by the human; does a task waiting for a human decision hold or release its slot

**Constraints**
- weekly budget: `Σ (i_s + b_s) ≤ W` over the steps of the current week; resets every 672 steps; nothing carries over
- rolling window: `Σ_{s=t-19..t} (i_s + b_s) ≤ S` at every step
- interactive priority: `i_t = min(d_t, headroom at the start of step t)`; background gets only what is left
- background: `b_t ≤ min(a_t, headroom after interactive)`; at most 3 slots, at most 4 units per slot per step
- an attempt cannot be preempted; it pauses when no units are allowed and resumes later
- a task needs its dependency done first, at most 3 attempts, and must finish before its deadline
- information: policies see `v̂, ĉ, p̂` only (enforced by passing a `TaskView` without the true fields)

**Objective.** There are two things to optimise and they pull against each other, so the
objective is constrained, not a single number:

> maximise E[ value of tasks completed in the horizon ]
> subject to E[ interactive units starved by background work ] ≤ ε (ε small),
> while counting human attention minutes as a cost.

Equivalent Lagrangian: `value − λ · starved units − μ · attention minutes`. We do not pick
λ or μ; we report the three components and the break-even λ between policies (T3).

In textbook terms this is two-class revenue management on two nested perishable
capacities (interactive = protected class, background = discount class) plus a stochastic
knapsack over the backlog and a single human server. P3 is a static protection level; P4
is a time-varying protection level plus a pacing curve.

**What makes it testable.** Each quantity has a real-world counterpart that could be
logged: rate-limit hits during interactive sessions (starvation), units used and expired
per week (utilisation), owner-scored value of finished tasks, minutes of review.

## 2. Parameters — ALL ASSUMED

None of these come from data. The first group is the "world"; the second is the policies.

| group | parameter | value (ASSUMED) |
|---|---|---|
| time | step, horizon | 15 min, 4 weeks |
| capacity | weekly budget `W`, rolling 5 h cap `S` | 1500 units, 100 units (so `W` = 15 full windows) |
| capacity | agent slots, max burn per slot | 3 slots, 4 units per step (3 agents fill an empty window in about 2 h) |
| interactive | regime per week | busy with prob. 0.6, else free; busy means LOW interactive demand and scarce attention |
| interactive | session start prob. per idle step | 0.031 (busy), 0.145 (free), times hour-of-day weight (0 at 02–07 h, 1.0 at 09–12 h and 14–17 h, 0.9 at 20–22 h) and 0.7 at weekends |
| interactive | session length, demand while active | geometric, mean 1.5 h; lognormal, mean 4 units per step, sigma 0.6 |
| interactive | week-to-week intensity | lognormal multiplier, sigma 0.25, unknown to the scheduler |
| interactive | resulting share of `W` (measured in the sim, REF row) | 15.4% in busy weeks, 50.3% in free weeks |
| interactive | unserved demand | lost (not deferred) |
| tasks | arrivals | Poisson, 4 projects at 12 / 9 / 7 / 4 per week (about 128 tasks in 4 weeks) |
| tasks | true cost `c` per attempt | lognormal, median 20 units, sigma 0.8, clipped to 2–150 |
| tasks | true value `v` | lognormal, median 10, sigma 1.2 (heavy tail), times project factor 1.0 / 1.5 / 0.7 / 2.0, times `(c/20)^0.5` |
| tasks | success prob. per attempt `p` | Beta(6, 2) clipped to 0.30–0.98; failures are detected for free; max 3 attempts; a failed attempt burns the full `c` |
| tasks | deadline | 25% of tasks; 1–10 days after arrival; late = worthless, task dropped |
| tasks | dependency | 15% of tasks depend on an earlier task of the same project (last 7 days) |
| tasks | human decision mid-task | 30% of tasks; asked 20–80% of the way through the first attempt |
| estimates | `v̂`, `ĉ`, `p̂` | `v·exp(0.7z)`, `c·exp(0.5z)`, `p + 0.10z` clipped; unbiased, independent |
| attention | check-ins (08–23 h only) | busy week: 2 per day with 10 min each; free week: 8 per day with 20 min each |
| attention | minutes per touch | decision: lognormal median 4 min; review: median 8 min; sigma 0.5 |
| attention | queue order | decisions and gating reviews first (FIFO), then non-gating acceptance reviews |
| attention | resulting mean wait for a decision or gating review (measured) | about 10–11 h, ranging from minutes to days |
| P0 | gating | one review per attempt; slot held while waiting; ordering as P2 |
| P1–P4 | review | one non-gating acceptance review per successful task; value counted at completion ("realised") and again when reviewed ("accepted") |
| P3 | reserve fraction | 0.30 of both caps (≈ long-run mean interactive share: 0.6·15% + 0.4·49%) |
| P4 | burn curve | linear in time: total use ≤ `W` × elapsed fraction of the week |
| P4 | weekly protection | forecast of interactive demand until reset: mean + 1.2816·sd (90th percentile; Littlewood's rule if a starved unit is worth 10× a background unit) |
| P4 | 5-hour protection | 90th percentile of interactive demand over the next 5 h, by hour, weekday/weekend, and owner active now or not |
| P4 | forecast source | fitted once on 300 separate calibration weeks per regime from the same generator (a best case); told the regime each week |
| P4 | density floor | bottom quartile of estimated density on calibration tasks = 0.141 value per unit; such tasks are declined on arrival |
| P4 | aging | priority = `v̂·p̂/ĉ × (1 + age / 7 days)` |
| P4 | blocking | a task waiting for a decision releases its slot |

Policy parameters were written down before the 200-seed run and were not changed after
seeing results. Variants appear only as labelled sweeps and ablations.

Definitions used in the tables
- **starvation event**: a step in which interactive demand was not fully served. **starved units**: the shortfall. REF shows what the owner does to themselves with no background agents; T2b subtracts it.
- **make-work units**: background units spent on tasks whose TRUE density `v·p/c` is below the 0.141 floor.
- **idle-ready % w/ headroom**: of all task-hours in which a task could have absorbed work, the share in which it got none although at least 1 unit of headroom remained under both hard caps. Reserves show up here by design.
- **review min owed**: acceptance reviews still unread at the end of the horizon. "value / attn min" divides realised value by minutes spent plus minutes owed.
- cells are mean ± 95% CI half-width over 200 seeds (normal approximation). CIs cover seed-to-seed variation inside the assumed model only.

## 3. Main results (base case)

#### T1a. Main comparison (base case): value, capacity, starvation

| policy                 | realised value | accepted value | weekly util % | bg units | units wasted (failed) | starv. events | starv. units | starved % of demand |
|------------------------|----------------|----------------|---------------|----------|-----------------------|---------------|--------------|---------------------|
| REF no-background      | 0 ±0           | 0 ±0           | 28.7 ±1.3     | 0 ±0     | 0 ±0                  | 0.9 ±0.2      | 2.7 ±0.8     | 0.16 ±0.05          |
| P0 human-gated         | 2563 ±82       | 2563 ±82       | 67.9 ±1.9     | 2835 ±91 | 743 ±37               | 127.3 ±12.6   | 482.7 ±48.8  | 24.78 ±1.85         |
| P1 FIFO                | 3015 ±76       | 2570 ±98       | 93.2 ±0.9     | 4368 ±62 | 1213 ±39              | 133.0 ±14.1   | 498.4 ±54.5  | 25.88 ±2.03         |
| P2 greedy              | 3027 ±77       | 2591 ±97       | 93.2 ±0.9     | 4364 ±62 | 1209 ±39              | 133.3 ±14.1   | 498.1 ±54.4  | 25.87 ±2.02         |
| P3 static reserve 0.30 | 2585 ±71       | 2382 ±77       | 82.1 ±0.8     | 3258 ±37 | 867 ±28               | 15.2 ±2.7     | 55.9 ±10.6   | 2.80 ±0.45          |
| P4 pacing+protection   | 2833 ±81       | 2611 ±85       | 76.8 ±1.6     | 2896 ±56 | 775 ±30               | 3.3 ±0.6      | 11.3 ±2.5    | 0.59 ±0.12          |

#### T1b. Main comparison (base case): time and human attention

| policy                 | cycle mean h | cycle p90 h | human touches | attention min | review min owed | value / attn min | idle-ready % w/ headroom |
|------------------------|--------------|-------------|---------------|---------------|-----------------|------------------|--------------------------|
| REF no-background      | n/a          | n/a         | 0.0 ±0.0      | 0 ±0          | 0 ±0            | n/a              | 100.0 ±0.0               |
| P0 human-gated         | 60.4 ±2.8    | 151.3 ±8.8  | 134.2 ±3.6    | 1104 ±30      | 0 ±0            | 2.37 ±0.07       | 80.0 ±2.0                |
| P1 FIFO                | 14.5 ±1.3    | 38.2 ±2.9   | 133.8 ±2.6    | 1048 ±23      | 159 ±24         | 2.51 ±0.06       | 18.1 ±1.9                |
| P2 greedy              | 13.8 ±1.1    | 39.4 ±3.3   | 134.0 ±2.6    | 1049 ±23      | 159 ±24         | 2.51 ±0.06       | 18.4 ±1.9                |
| P3 static reserve 0.30 | 42.2 ±2.1    | 105.8 ±5.2  | 110.1 ±1.8    | 866 ±15       | 78 ±14          | 2.76 ±0.08       | 93.3 ±0.8                |
| P4 pacing+protection   | 16.5 ±1.7    | 44.6 ±5.1   | 104.9 ±1.8    | 832 ±15       | 66 ±12          | 3.18 ±0.09       | 66.0 ±2.9                |

#### T1c. Main comparison (base case): by regime, task fates

| policy                 | util % busy weeks | util % free weeks | arrived    | done       | failed x3 | expired   | declined  | make-work units | human latency h |
|------------------------|-------------------|-------------------|------------|------------|-----------|-----------|-----------|-----------------|-----------------|
| REF no-background      | 15.4 ±0.6         | 50.3 ±1.5         | 128.3 ±1.6 | 0.0 ±0.0   | 0.0 ±0.0  | 25.7 ±0.7 | 0.0 ±0.0  | 0 ±0            | n/a             |
| P0 human-gated         | 49.2 ±1.4         | 99.5 ±0.3         | 128.3 ±1.6 | 79.5 ±2.2  | 2.3 ±0.2  | 10.4 ±0.7 | 0.0 ±0.0  | 497 ±46         | 11.1 ±0.6       |
| P1 FIFO                | 90.1 ±1.2         | 99.0 ±0.5         | 128.3 ±1.6 | 115.4 ±1.3 | 3.9 ±0.3  | 0.9 ±0.2  | 0.0 ±0.0  | 1277 ±47        | 10.0 ±0.4       |
| P2 greedy              | 90.1 ±1.1         | 99.0 ±0.5         | 128.3 ±1.6 | 115.5 ±1.3 | 3.9 ±0.3  | 0.9 ±0.2  | 0.0 ±0.0  | 1266 ±46        | 9.9 ±0.4        |
| P3 static reserve 0.30 | 75.3 ±0.5         | 93.2 ±0.9         | 128.3 ±1.6 | 90.0 ±1.4  | 2.7 ±0.3  | 6.5 ±0.5  | 0.0 ±0.0  | 727 ±38         | 10.3 ±0.5       |
| P4 pacing+protection   | 67.7 ±1.7         | 93.2 ±1.3         | 128.3 ±1.6 | 85.6 ±1.3  | 2.8 ±0.3  | 0.9 ±0.2  | 32.3 ±0.8 | 285 ±24         | 10.3 ±0.5       |

#### T2. Paired differences (base case, same seeds)

| comparison                                          | realised value                 | accepted value                 | starvation units              | attention min                 | cycle mean h                  |
|-----------------------------------------------------|--------------------------------|--------------------------------|-------------------------------|-------------------------------|-------------------------------|
| P1 FIFO  minus  P0 human-gated                      | +452 ±45.2 (96% of seeds >0)   | +7 ±55.1 (59% of seeds >0)     | +15.7 ±24.8 (56% of seeds >0) | -55 ±21.4 (38% of seeds >0)   | -45.9 ±3.0 (0% of seeds >0)   |
| P2 greedy  minus  P0 human-gated                    | +464 ±45.2 (96% of seeds >0)   | +28 ±52.8 (60% of seeds >0)    | +15.4 ±24.9 (56% of seeds >0) | -55 ±21.4 (40% of seeds >0)   | -46.7 ±2.9 (1% of seeds >0)   |
| P3 static reserve 0.30  minus  P0 human-gated       | +22 ±48.3 (56% of seeds >0)    | -181 ±41.1 (29% of seeds >0)   | -426.8 ±42.8 (4% of seeds >0) | -237 ±29.3 (14% of seeds >0)  | -18.2 ±3.6 (24% of seeds >0)  |
| P4 pacing+protection  minus  P0 human-gated         | +270 ±43.9 (86% of seeds >0)   | +48 ±37.1 (58% of seeds >0)    | -471.4 ±47.8 (1% of seeds >0) | -272 ±26.5 (6% of seeds >0)   | -44.0 ±3.5 (6% of seeds >0)   |
| P2 greedy  minus  P1 FIFO                           | +12 ±8.1 (32% of seeds >0)     | +21 ±13.4 (42% of seeds >0)    | -0.3 ±4.2 (41% of seeds >0)   | +0 ±2.7 (34% of seeds >0)     | -0.7 ±0.4 (37% of seeds >0)   |
| P3 static reserve 0.30  minus  P2 greedy            | -441 ±28.5 (0% of seeds >0)    | -209 ±44.6 (18% of seeds >0)   | -442.2 ±48.5 (1% of seeds >0) | -183 ±16.5 (4% of seeds >0)   | +28.4 ±1.7 (100% of seeds >0) |
| P4 pacing+protection  minus  P2 greedy              | -194 ±31.5 (12% of seeds >0)   | +20 ±50.6 (42% of seeds >0)    | -486.8 ±53.5 (0% of seeds >0) | -217 ±16.2 (2% of seeds >0)   | +2.7 ±1.3 (56% of seeds >0)   |
| P4 pacing+protection  minus  P3 static reserve 0.30 | +247 ±40.7 (85% of seeds >0)   | +229 ±40.4 (82% of seeds >0)   | -44.6 ±9.9 (14% of seeds >0)  | -35 ±12.3 (38% of seeds >0)   | -25.7 ±2.0 (2% of seeds >0)   |
| P4 pacing+protection  minus  REF no-background      | +2833 ±81.4 (100% of seeds >0) | +2611 ±85.4 (100% of seeds >0) | +8.6 ±2.2 (55% of seeds >0)   | +832 ±14.8 (100% of seeds >0) | n/a                           |

#### T2b. Starvation attributable to background work = policy minus REF (paired, base case)

| policy                 | extra starvation events | extra starved units | interactive units served vs REF |
|------------------------|-------------------------|---------------------|---------------------------------|
| P0 human-gated         | +126.4 ±12.6            | +480.0 ±48.6        | -480.0 ±48.6                    |
| P1 FIFO                | +132.0 ±14.0            | +495.7 ±54.3        | -495.7 ±54.3                    |
| P2 greedy              | +132.3 ±14.1            | +495.4 ±54.2        | -495.4 ±54.2                    |
| P3 static reserve 0.30 | +14.2 ±2.6              | +53.2 ±10.4         | -53.2 ±10.4                     |
| P4 pacing+protection   | +2.4 ±0.5               | +8.6 ±2.2           | -8.6 ±2.2                       |

#### T3. Value gained per extra starved interactive unit (break-even price)

| A vs B                                         | value A-B | starved units A-B | A wins only if a starved unit costs less than |
|------------------------------------------------|-----------|-------------------|-----------------------------------------------|
| P2 greedy vs P3 static reserve 0.30            | +441      | +442.2            | 1.00                                          |
| P2 greedy vs P4 pacing+protection              | +194      | +486.8            | 0.40                                          |
| P3 static reserve 0.30 vs P4 pacing+protection | -247      | +44.6             | n/a (one dominates)                           |

Reading T3: P2 realises 194 more value than P4 by starving 487 more interactive units.
P2 is the better choice only if a starved interactive unit is worth less than 0.40 value
units to the owner. For scale, P2's background work yields about 0.69 value per unit.

## 4. Sensitivity

#### S1. Sensitivity: static reserve fraction (P3, base case)

| policy                | realised value | accepted value | util %    | starv. units | starved %   | cycle mean h | attention min | make-work units |
|-----------------------|----------------|----------------|-----------|--------------|-------------|--------------|---------------|-----------------|
| P2 greedy (reserve 0) | 3027 ±77       | 2591 ±97       | 93.2 ±0.9 | 498.1 ±54.4  | 25.87 ±2.02 | 13.8 ±1.1    | 1049 ±23      | 1266 ±46        |
| P3 reserve 0.10       | 2896 ±76       | 2510 ±92       | 92.1 ±0.8 | 297.6 ±38.8  | 14.78 ±1.45 | 21.6 ±1.7    | 998 ±20       | 1152 ±42        |
| P3 reserve 0.20       | 2745 ±74       | 2446 ±85       | 88.2 ±0.7 | 155.4 ±23.2  | 7.58 ±0.89  | 31.3 ±2.1    | 941 ±17       | 966 ±41         |
| P3 reserve 0.30       | 2585 ±71       | 2382 ±77       | 82.1 ±0.8 | 55.9 ±10.6   | 2.80 ±0.45  | 42.2 ±2.1    | 866 ±15       | 727 ±38         |
| P3 reserve 0.40       | 2405 ±68       | 2286 ±70       | 74.2 ±0.8 | 15.9 ±3.9    | 0.84 ±0.16  | 51.6 ±1.9    | 774 ±13       | 495 ±31         |
| P3 reserve 0.50       | 2189 ±63       | 2137 ±61       | 65.5 ±0.9 | 5.8 ±1.5     | 0.33 ±0.08  | 59.8 ±2.1    | 669 ±13       | 303 ±24         |
| P4 (for reference)    | 2833 ±81       | 2611 ±85       | 76.8 ±1.6 | 11.3 ±2.5    | 0.59 ±0.12  | 16.5 ±1.7    | 832 ±15       | 285 ±24         |

#### S2. Sensitivity: estimate noise (value, cost and p estimates)

| scenario / policy                        | realised value | accepted value | util %    | starv. units | starved %   | cycle mean h | attention min | make-work units |
|------------------------------------------|----------------|----------------|-----------|--------------|-------------|--------------|---------------|-----------------|
| noise x0 / P0 human-gated                | 2629 ±82       | 2629 ±82       | 67.4 ±1.9 | 484.4 ±49.5  | 24.82 ±1.88 | 59.9 ±2.8    | 1107 ±30      | 403 ±48         |
| noise x0 / P1 FIFO                       | 3015 ±76       | 2570 ±98       | 93.2 ±0.9 | 498.4 ±54.5  | 25.88 ±2.03 | 14.5 ±1.3    | 1048 ±23      | 1277 ±47        |
| noise x0 / P2 greedy                     | 3028 ±77       | 2593 ±98       | 93.2 ±0.9 | 495.6 ±53.8  | 25.77 ±2.00 | 13.6 ±1.1    | 1049 ±23      | 1261 ±46        |
| noise x0 / P3 static reserve 0.30        | 2616 ±73       | 2412 ±80       | 82.1 ±0.8 | 54.0 ±10.5   | 2.70 ±0.44  | 41.5 ±2.1    | 870 ±15       | 656 ±43         |
| noise x0 / P4 pacing+protection          | 2945 ±81       | 2652 ±87       | 79.0 ±1.5 | 12.0 ±2.6    | 0.64 ±0.13  | 17.7 ±1.8    | 867 ±15       | 0 ±0            |
| noise x0.5 / P0 human-gated              | 2604 ±82       | 2604 ±82       | 67.3 ±1.9 | 485.1 ±49.2  | 24.92 ±1.87 | 59.7 ±2.8    | 1101 ±30      | 429 ±47         |
| noise x0.5 / P1 FIFO                     | 3015 ±76       | 2570 ±98       | 93.2 ±0.9 | 498.4 ±54.5  | 25.88 ±2.03 | 14.5 ±1.3    | 1048 ±23      | 1277 ±47        |
| noise x0.5 / P2 greedy                   | 3029 ±77       | 2598 ±97       | 93.2 ±0.9 | 497.5 ±53.9  | 25.87 ±2.01 | 13.7 ±1.1    | 1050 ±23      | 1264 ±47        |
| noise x0.5 / P3 static reserve 0.30      | 2602 ±73       | 2396 ±77       | 82.1 ±0.8 | 55.8 ±10.6   | 2.79 ±0.45  | 41.8 ±2.1    | 870 ±15       | 680 ±41         |
| noise x0.5 / P4 pacing+protection        | 2915 ±81       | 2664 ±85       | 78.4 ±1.5 | 11.9 ±2.6    | 0.64 ±0.13  | 17.1 ±1.8    | 859 ±15       | 159 ±16         |
| noise x1 (base) / P0 human-gated         | 2563 ±82       | 2563 ±82       | 67.9 ±1.9 | 482.7 ±48.8  | 24.78 ±1.85 | 60.4 ±2.8    | 1104 ±30      | 497 ±46         |
| noise x1 (base) / P1 FIFO                | 3015 ±76       | 2570 ±98       | 93.2 ±0.9 | 498.4 ±54.5  | 25.88 ±2.03 | 14.5 ±1.3    | 1048 ±23      | 1277 ±47        |
| noise x1 (base) / P2 greedy              | 3027 ±77       | 2591 ±97       | 93.2 ±0.9 | 498.1 ±54.4  | 25.87 ±2.02 | 13.8 ±1.1    | 1049 ±23      | 1266 ±46        |
| noise x1 (base) / P3 static reserve 0.30 | 2585 ±71       | 2382 ±77       | 82.1 ±0.8 | 55.9 ±10.6   | 2.80 ±0.45  | 42.2 ±2.1    | 866 ±15       | 727 ±38         |
| noise x1 (base) / P4 pacing+protection   | 2833 ±81       | 2611 ±85       | 76.8 ±1.6 | 11.3 ±2.5    | 0.59 ±0.12  | 16.5 ±1.7    | 832 ±15       | 285 ±24         |
| noise x2 / P0 human-gated                | 2438 ±82       | 2438 ±82       | 68.7 ±1.9 | 487.7 ±49.3  | 25.03 ±1.85 | 61.2 ±2.9    | 1103 ±30      | 617 ±45         |
| noise x2 / P1 FIFO                       | 3015 ±76       | 2570 ±98       | 93.2 ±0.9 | 498.4 ±54.5  | 25.88 ±2.03 | 14.5 ±1.3    | 1048 ±23      | 1277 ±47        |
| noise x2 / P2 greedy                     | 3028 ±77       | 2592 ±98       | 93.2 ±0.9 | 497.7 ±54.0  | 25.89 ±2.01 | 13.8 ±1.2    | 1050 ±23      | 1270 ±47        |
| noise x2 / P3 static reserve 0.30        | 2513 ±70       | 2305 ±76       | 82.1 ±0.8 | 54.8 ±10.7   | 2.73 ±0.45  | 42.1 ±2.1    | 858 ±15       | 800 ±35         |
| noise x2 / P4 pacing+protection          | 2600 ±81       | 2454 ±82       | 73.0 ±1.6 | 10.2 ±2.3    | 0.53 ±0.11  | 14.6 ±1.5    | 765 ±15       | 410 ±28         |

#### S3. Sensitivity: interactive-demand volatility (P4 forecast NOT refitted)

| scenario / policy                             | realised value | accepted value | util %    | starv. units | starved %   | cycle mean h | attention min | make-work units |
|-----------------------------------------------|----------------|----------------|-----------|--------------|-------------|--------------|---------------|-----------------|
| volatility x0.5 / REF no-background           | 0 ±0           | 0 ±0           | 29.1 ±1.3 | 0.0 ±0.0     | 0.00 ±0.00  | n/a          | 0 ±0          | 0 ±0            |
| volatility x0.5 / P0 human-gated              | 2548 ±80       | 2548 ±80       | 68.1 ±1.9 | 470.9 ±47.3  | 23.89 ±1.79 | 60.9 ±2.7    | 1096 ±29      | 487 ±45         |
| volatility x0.5 / P1 FIFO                     | 3004 ±76       | 2551 ±97       | 93.6 ±0.8 | 480.7 ±52.7  | 24.65 ±1.98 | 15.2 ±1.4    | 1043 ±23      | 1273 ±47        |
| volatility x0.5 / P2 greedy                   | 3017 ±77       | 2578 ±97       | 93.6 ±0.8 | 480.8 ±52.9  | 24.61 ±1.98 | 14.3 ±1.2    | 1046 ±23      | 1262 ±46        |
| volatility x0.5 / P3 static reserve 0.30      | 2578 ±71       | 2368 ±77       | 82.5 ±0.8 | 36.1 ±7.7    | 1.77 ±0.32  | 42.6 ±2.1    | 858 ±15       | 720 ±38         |
| volatility x0.5 / P4 pacing+protection        | 2833 ±81       | 2611 ±84       | 77.3 ±1.6 | 6.2 ±1.7     | 0.30 ±0.08  | 16.7 ±1.7    | 834 ±14       | 284 ±23         |
| volatility x1 (base) / REF no-background      | 0 ±0           | 0 ±0           | 28.7 ±1.3 | 2.7 ±0.8     | 0.16 ±0.05  | n/a          | 0 ±0          | 0 ±0            |
| volatility x1 (base) / P0 human-gated         | 2563 ±82       | 2563 ±82       | 67.9 ±1.9 | 482.7 ±48.8  | 24.78 ±1.85 | 60.4 ±2.8    | 1104 ±30      | 497 ±46         |
| volatility x1 (base) / P1 FIFO                | 3015 ±76       | 2570 ±98       | 93.2 ±0.9 | 498.4 ±54.5  | 25.88 ±2.03 | 14.5 ±1.3    | 1048 ±23      | 1277 ±47        |
| volatility x1 (base) / P2 greedy              | 3027 ±77       | 2591 ±97       | 93.2 ±0.9 | 498.1 ±54.4  | 25.87 ±2.02 | 13.8 ±1.1    | 1049 ±23      | 1266 ±46        |
| volatility x1 (base) / P3 static reserve 0.30 | 2585 ±71       | 2382 ±77       | 82.1 ±0.8 | 55.9 ±10.6   | 2.80 ±0.45  | 42.2 ±2.1    | 866 ±15       | 727 ±38         |
| volatility x1 (base) / P4 pacing+protection   | 2833 ±81       | 2611 ±85       | 76.8 ±1.6 | 11.3 ±2.5    | 0.59 ±0.12  | 16.5 ±1.7    | 832 ±15       | 285 ±24         |
| volatility x2 / REF no-background             | 0 ±0           | 0 ±0           | 26.6 ±1.4 | 66.8 ±10.7   | 3.67 ±0.55  | n/a          | 0 ±0          | 0 ±0            |
| volatility x2 / P0 human-gated                | 2577 ±82       | 2577 ±82       | 67.0 ±2.0 | 542.8 ±55.3  | 28.87 ±2.02 | 59.8 ±2.9    | 1125 ±31      | 526 ±48         |
| volatility x2 / P1 FIFO                       | 3050 ±78       | 2600 ±99       | 91.9 ±0.9 | 560.6 ±58.5  | 30.38 ±2.02 | 12.9 ±1.1    | 1063 ±24      | 1292 ±47        |
| volatility x2 / P2 greedy                     | 3056 ±78       | 2619 ±99       | 91.9 ±0.9 | 557.4 ±58.6  | 30.14 ±2.01 | 12.3 ±1.0    | 1063 ±24      | 1283 ±47        |
| volatility x2 / P3 static reserve 0.30        | 2617 ±74       | 2407 ±81       | 80.8 ±0.8 | 163.7 ±20.9  | 8.80 ±0.85  | 40.0 ±2.2    | 885 ±15       | 779 ±40         |
| volatility x2 / P4 pacing+protection          | 2834 ±82       | 2617 ±86       | 74.5 ±1.6 | 94.8 ±12.7   | 5.25 ±0.62  | 15.0 ±1.6    | 835 ±15       | 286 ±24         |

#### S4. Sensitivity: mis-forecast of interactive demand (base case world)

| policy                  | realised value | accepted value | util %    | starv. units | starved %  | cycle mean h | attention min | make-work units |
|-------------------------|----------------|----------------|-----------|--------------|------------|--------------|---------------|-----------------|
| P4 forecast x0.5        | 2840 ±81       | 2624 ±85       | 76.8 ±1.6 | 18.6 ±2.9    | 1.03 ±0.15 | 15.5 ±1.7    | 834 ±15       | 285 ±24         |
| P4 pacing+protection    | 2833 ±81       | 2611 ±85       | 76.8 ±1.6 | 11.3 ±2.5    | 0.59 ±0.12 | 16.5 ±1.7    | 832 ±15       | 285 ±24         |
| P4 forecast x1.5        | 2802 ±80       | 2564 ±81       | 76.3 ±1.5 | 6.9 ±1.4     | 0.38 ±0.08 | 20.4 ±2.1    | 817 ±14       | 278 ±23         |
| P4 forecast x2.0        | 2678 ±77       | 2395 ±78       | 73.0 ±1.2 | 6.9 ±1.4     | 0.39 ±0.08 | 38.3 ±4.1    | 749 ±15       | 248 ±22         |
| P4 regime-blind         | 2840 ±81       | 2620 ±86       | 76.8 ±1.6 | 12.4 ±2.6    | 0.63 ±0.12 | 16.4 ±1.7    | 833 ±15       | 286 ±24         |
| P4-nopace forecast x0.5 | 2854 ±81       | 2648 ±85       | 76.4 ±1.5 | 83.0 ±15.4   | 3.97 ±0.61 | 8.1 ±0.5     | 850 ±15       | 295 ±24         |
| P4-nopace               | 2830 ±81       | 2608 ±84       | 76.8 ±1.6 | 23.6 ±5.7    | 1.15 ±0.23 | 11.9 ±1.1    | 837 ±15       | 289 ±24         |
| P4-nopace forecast x2.0 | 2684 ±76       | 2402 ±76       | 73.1 ±1.2 | 8.2 ±1.5     | 0.47 ±0.08 | 35.6 ±3.8    | 753 ±15       | 249 ±22         |
| P4-nopace regime-blind  | 2832 ±80       | 2613 ±83       | 76.7 ±1.6 | 41.6 ±9.4    | 1.95 ±0.38 | 10.8 ±0.8    | 840 ±15       | 292 ±24         |

#### S5. Sensitivity: backlog load (task arrival rate)

| scenario / policy                       | realised value | accepted value | util %    | starv. units | starved %   | cycle mean h | attention min | make-work units |
|-----------------------------------------|----------------|----------------|-----------|--------------|-------------|--------------|---------------|-----------------|
| load x0.5 / REF no-background           | 0 ±0           | 0 ±0           | 28.7 ±1.3 | 2.7 ±0.8     | 0.16 ±0.05  | n/a          | 0 ±0          | 0 ±0            |
| load x0.5 / P0 human-gated              | 1515 ±64       | 1515 ±64       | 62.3 ±1.6 | 137.5 ±18.2  | 7.30 ±0.82  | 33.0 ±2.3    | 784 ±16       | 589 ±33         |
| load x0.5 / P1 FIFO                     | 1607 ±65       | 1558 ±63       | 65.6 ±1.5 | 95.0 ±12.8   | 5.08 ±0.57  | 5.8 ±0.2     | 627 ±12       | 670 ±35         |
| load x0.5 / P2 greedy                   | 1607 ±65       | 1557 ±63       | 65.6 ±1.5 | 95.1 ±12.8   | 5.08 ±0.57  | 5.7 ±0.2     | 627 ±12       | 670 ±35         |
| load x0.5 / P3 static reserve 0.30      | 1532 ±61       | 1488 ±59       | 65.2 ±1.5 | 14.7 ±3.3    | 0.79 ±0.14  | 11.9 ±1.1    | 601 ±11       | 636 ±33         |
| load x0.5 / P4 pacing+protection        | 1462 ±64       | 1433 ±63       | 53.6 ±1.5 | 5.1 ±1.3     | 0.29 ±0.08  | 8.3 ±0.5     | 459 ±11       | 141 ±15         |
| load x1 (base) / REF no-background      | 0 ±0           | 0 ±0           | 28.7 ±1.3 | 2.7 ±0.8     | 0.16 ±0.05  | n/a          | 0 ±0          | 0 ±0            |
| load x1 (base) / P0 human-gated         | 2563 ±82       | 2563 ±82       | 67.9 ±1.9 | 482.7 ±48.8  | 24.78 ±1.85 | 60.4 ±2.8    | 1104 ±30      | 497 ±46         |
| load x1 (base) / P1 FIFO                | 3015 ±76       | 2570 ±98       | 93.2 ±0.9 | 498.4 ±54.5  | 25.88 ±2.03 | 14.5 ±1.3    | 1048 ±23      | 1277 ±47        |
| load x1 (base) / P2 greedy              | 3027 ±77       | 2591 ±97       | 93.2 ±0.9 | 498.1 ±54.4  | 25.87 ±2.02 | 13.8 ±1.1    | 1049 ±23      | 1266 ±46        |
| load x1 (base) / P3 static reserve 0.30 | 2585 ±71       | 2382 ±77       | 82.1 ±0.8 | 55.9 ±10.6   | 2.80 ±0.45  | 42.2 ±2.1    | 866 ±15       | 727 ±38         |
| load x1 (base) / P4 pacing+protection   | 2833 ±81       | 2611 ±85       | 76.8 ±1.6 | 11.3 ±2.5    | 0.59 ±0.12  | 16.5 ±1.7    | 832 ±15       | 285 ±24         |
| load x2 / REF no-background             | 0 ±0           | 0 ±0           | 28.7 ±1.3 | 2.7 ±0.8     | 0.16 ±0.05  | n/a          | 0 ±0          | 0 ±0            |
| load x2 / P0 human-gated                | 3971 ±124      | 3971 ±124      | 66.9 ±1.9 | 545.3 ±50.8  | 28.09 ±1.84 | 67.0 ±2.7    | 1211 ±38      | 166 ±21         |
| load x2 / P1 FIFO                       | 3671 ±88       | 2985 ±125      | 99.8 ±0.1 | 1033.1 ±59.8 | 58.44 ±1.17 | 100.2 ±3.4   | 1223 ±35      | 1569 ±47        |
| load x2 / P2 greedy                     | 5013 ±114      | 3915 ±181      | 99.7 ±0.2 | 1001.3 ±59.2 | 56.45 ±1.27 | 42.9 ±1.3    | 1300 ±42      | 732 ±39         |
| load x2 / P3 static reserve 0.30        | 4129 ±102      | 3618 ±117      | 83.8 ±0.7 | 64.1 ±11.5   | 3.21 ±0.49  | 53.7 ±1.4    | 971 ±20       | 259 ±22         |
| load x2 / P4 pacing+protection          | 4942 ±118      | 3905 ±163      | 99.1 ±0.3 | 17.8 ±2.8    | 1.05 ±0.16  | 51.1 ±3.1    | 1097 ±32      | 258 ±23         |

#### S6. Sensitivity: human attention (check-ins per day)

| scenario / policy                            | realised value | accepted value | util %    | starv. units | starved %   | cycle mean h | attention min | make-work units |
|----------------------------------------------|----------------|----------------|-----------|--------------|-------------|--------------|---------------|-----------------|
| attention x0.25 / P0 human-gated             | 1661 ±101      | 1661 ±101      | 48.2 ±2.3 | 127.2 ±16.6  | 6.39 ±0.68  | 111.2 ±5.9   | 524 ±31       | 115 ±20         |
| attention x0.25 / P1 FIFO                    | 2572 ±83       | 1309 ±118      | 82.6 ±1.6 | 499.6 ±51.6  | 26.07 ±1.85 | 56.5 ±5.1    | 589 ±37       | 1088 ±45        |
| attention x0.25 / P2 greedy                  | 2778 ±82       | 1419 ±126      | 81.3 ±1.6 | 494.5 ±51.6  | 25.60 ±1.89 | 43.5 ±3.1    | 593 ±37       | 910 ±49         |
| attention x0.25 / P3 static reserve 0.30     | 2447 ±73       | 1402 ±119      | 74.6 ±1.4 | 47.5 ±9.6    | 2.38 ±0.40  | 57.2 ±2.5    | 520 ±29       | 511 ±36         |
| attention x0.25 / P4 pacing+protection       | 2737 ±81       | 1554 ±133      | 75.7 ±1.6 | 11.6 ±2.4    | 0.62 ±0.12  | 26.0 ±1.8    | 523 ±30       | 277 ±23         |
| attention x0.5 / P0 human-gated              | 2154 ±93       | 2154 ±93       | 57.7 ±2.4 | 317.2 ±35.1  | 16.06 ±1.38 | 82.2 ±4.1    | 814 ±37       | 269 ±36         |
| attention x0.5 / P1 FIFO                     | 2917 ±74       | 2064 ±135      | 91.0 ±1.0 | 502.0 ±53.2  | 26.17 ±1.92 | 25.8 ±2.3    | 859 ±39       | 1240 ±47        |
| attention x0.5 / P2 greedy                   | 2980 ±77       | 2096 ±135      | 90.7 ±1.0 | 499.9 ±53.0  | 26.05 ±1.90 | 23.3 ±1.8    | 860 ±39       | 1187 ±46        |
| attention x0.5 / P3 static reserve 0.30      | 2582 ±72       | 1911 ±115      | 80.5 ±0.9 | 54.5 ±10.4   | 2.71 ±0.44  | 46.6 ±2.2    | 702 ±28       | 669 ±38         |
| attention x0.5 / P4 pacing+protection        | 2815 ±81       | 2151 ±122      | 76.5 ±1.6 | 11.5 ±2.4    | 0.61 ±0.12  | 19.5 ±1.6    | 693 ±26       | 282 ±24         |
| attention x1 (base) / P0 human-gated         | 2563 ±82       | 2563 ±82       | 67.9 ±1.9 | 482.7 ±48.8  | 24.78 ±1.85 | 60.4 ±2.8    | 1104 ±30      | 497 ±46         |
| attention x1 (base) / P1 FIFO                | 3015 ±76       | 2570 ±98       | 93.2 ±0.9 | 498.4 ±54.5  | 25.88 ±2.03 | 14.5 ±1.3    | 1048 ±23      | 1277 ±47        |
| attention x1 (base) / P2 greedy              | 3027 ±77       | 2591 ±97       | 93.2 ±0.9 | 498.1 ±54.4  | 25.87 ±2.02 | 13.8 ±1.1    | 1049 ±23      | 1266 ±46        |
| attention x1 (base) / P3 static reserve 0.30 | 2585 ±71       | 2382 ±77       | 82.1 ±0.8 | 55.9 ±10.6   | 2.80 ±0.45  | 42.2 ±2.1    | 866 ±15       | 727 ±38         |
| attention x1 (base) / P4 pacing+protection   | 2833 ±81       | 2611 ±85       | 76.8 ±1.6 | 11.3 ±2.5    | 0.59 ±0.12  | 16.5 ±1.7    | 832 ±15       | 285 ±24         |
| attention x2 / P0 human-gated                | 2922 ±78       | 2922 ±78       | 85.1 ±1.1 | 523.1 ±55.0  | 27.03 ±2.01 | 37.4 ±1.9    | 1470 ±18      | 969 ±46         |
| attention x2 / P1 FIFO                       | 3032 ±77       | 3012 ±77       | 93.6 ±0.9 | 496.2 ±54.5  | 25.78 ±2.03 | 11.6 ±1.2    | 1206 ±16      | 1286 ±47        |
| attention x2 / P2 greedy                     | 3039 ±77       | 3018 ±77       | 93.6 ±0.9 | 493.1 ±54.1  | 25.63 ±2.00 | 11.0 ±1.0    | 1207 ±16      | 1278 ±46        |
| attention x2 / P3 static reserve 0.30        | 2566 ±70       | 2565 ±70       | 82.5 ±0.8 | 54.7 ±10.6   | 2.73 ±0.45  | 40.5 ±2.2    | 950 ±16       | 756 ±39         |
| attention x2 / P4 pacing+protection          | 2841 ±81       | 2818 ±81       | 76.9 ±1.6 | 11.4 ±2.5    | 0.60 ±0.12  | 15.1 ±1.7    | 894 ±15       | 286 ±24         |

#### S7. Ablation: which part of P4 does what (base case)

| policy                     | realised value | accepted value | util %    | starv. units | starved %   | cycle mean h | attention min | make-work units |
|----------------------------|----------------|----------------|-----------|--------------|-------------|--------------|---------------|-----------------|
| P2 greedy                  | 3027 ±77       | 2591 ±97       | 93.2 ±0.9 | 498.1 ±54.4  | 25.87 ±2.02 | 13.8 ±1.1    | 1049 ±23      | 1266 ±46        |
| P2 + release slot on block | 3037 ±77       | 2589 ±98       | 93.4 ±0.9 | 501.2 ±55.6  | 26.01 ±2.08 | 11.8 ±0.9    | 1051 ±23      | 1281 ±47        |
| P3 static reserve 0.30     | 2585 ±71       | 2382 ±77       | 82.1 ±0.8 | 55.9 ±10.6   | 2.80 ±0.45  | 42.2 ±2.1    | 866 ±15       | 727 ±38         |
| P3 + release slot on block | 2538 ±69       | 2324 ±78       | 82.6 ±0.8 | 60.2 ±11.1   | 3.03 ±0.47  | 43.1 ±2.4    | 867 ±15       | 790 ±40         |
| P3 + floor q25             | 2644 ±74       | 2463 ±76       | 73.5 ±1.3 | 33.5 ±8.1    | 1.62 ±0.33  | 19.6 ±1.9    | 788 ±12       | 265 ±22         |
| P4 pacing+protection       | 2833 ±81       | 2611 ±85       | 76.8 ±1.6 | 11.3 ±2.5    | 0.59 ±0.12  | 16.5 ±1.7    | 832 ±15       | 285 ±24         |
| P4 - release (slot held)   | 2832 ±81       | 2616 ±85       | 76.7 ±1.5 | 11.4 ±2.5    | 0.60 ±0.12  | 16.8 ±1.7    | 832 ±15       | 282 ±23         |
| P4 - aging                 | 2832 ±81       | 2616 ±85       | 76.8 ±1.6 | 11.1 ±2.5    | 0.59 ±0.12  | 16.0 ±1.5    | 833 ±15       | 285 ±24         |
| P4 - floor                 | 2969 ±80       | 2511 ±96       | 94.4 ±0.8 | 16.7 ±2.9    | 0.94 ±0.16  | 32.7 ±2.6    | 957 ±21       | 1008 ±50        |
| P4-nopace                  | 2830 ±81       | 2608 ±84       | 76.8 ±1.6 | 23.6 ±5.7    | 1.15 ±0.23  | 11.9 ±1.1    | 837 ±15       | 289 ±24         |
| P4 floor q10               | 2967 ±80       | 2583 ±91       | 87.9 ±1.2 | 13.9 ±2.7    | 0.76 ±0.14  | 25.5 ±2.5    | 919 ±18       | 643 ±35         |
| P4 floor q50               | 2396 ±82       | 2347 ±81       | 57.4 ±1.6 | 5.0 ±1.3     | 0.28 ±0.07  | 8.1 ±0.5     | 572 ±13       | 37 ±8           |

#### S8. Horizon check: 8 weeks instead of 4 (base case otherwise)

| policy                 | realised value | accepted value | util %    | starv. units | starved %   | cycle mean h | attention min | make-work units |
|------------------------|----------------|----------------|-----------|--------------|-------------|--------------|---------------|-----------------|
| REF no-background      | 0 ±0           | 0 ±0           | 28.6 ±0.9 | 5.1 ±1.2     | 0.15 ±0.03  | n/a          | 0 ±0          | 0 ±0            |
| P0 human-gated         | 5388 ±123      | 5388 ±123      | 69.0 ±1.3 | 1062.4 ±67.3 | 29.57 ±1.23 | 90.7 ±4.2    | 2309 ±43      | 953 ±72         |
| P1 FIFO                | 6236 ±129      | 5755 ±140      | 94.3 ±0.6 | 1044.5 ±74.9 | 29.26 ±1.55 | 17.2 ±1.3    | 2303 ±32      | 2616 ±67        |
| P2 greedy              | 6256 ±130      | 5778 ±141      | 94.3 ±0.6 | 1040.3 ±74.6 | 29.14 ±1.54 | 16.0 ±1.1    | 2303 ±32      | 2593 ±67        |
| P3 static reserve 0.30 | 5479 ±116      | 5246 ±121      | 83.1 ±0.5 | 103.7 ±13.7  | 2.82 ±0.33  | 65.0 ±2.5    | 1854 ±23      | 1332 ±59        |
| P4 pacing+protection   | 5768 ±130      | 5526 ±128      | 77.2 ±1.1 | 22.1 ±3.6    | 0.62 ±0.09  | 16.2 ±1.4    | 1742 ±23      | 532 ±30         |

#### S9. Does the ordering hold? Paired differences of P4 against P3, P2, P0 in every scenario

| scenario        | value P4-P3 | starved P4-P3 | value P4-P2 | starved P4-P2 | value P4-P0 | starved P4-P0 |
|-----------------|-------------|---------------|-------------|---------------|-------------|---------------|
| base            | +247 ±41    | -45 ±10       | -194 ±31    | -487 ±53      | +270 ±44    | -471 ±48      |
| noise x0        | +329 ±35    | -42 ±10       | -83 ±28     | -484 ±53      | +316 ±41    | -472 ±49      |
| noise x0.5      | +313 ±38    | -44 ±10       | -115 ±29    | -486 ±53      | +311 ±42    | -473 ±48      |
| noise x2        | +87 ±46     | -45 ±10       | -428 ±36    | -488 ±53      | +163 ±49    | -477 ±48      |
| volatility x0.5 | +255 ±40    | -30 ±7        | -184 ±30    | -475 ±52      | +286 ±44    | -465 ±47      |
| volatility x2   | +217 ±38    | -69 ±13       | -222 ±31    | -463 ±52      | +257 ±46    | -448 ±49      |
| load x0.5       | -70 ±20     | -10 ±3        | -145 ±13    | -90 ±12       | -52 ±20     | -132 ±18      |
| load x2         | +813 ±55    | -46 ±11       | -71 ±55     | -983 ±59      | +971 ±106   | -528 ±50      |
| attention x0.25 | +290 ±42    | -36 ±9        | -41 ±37     | -483 ±51      | +1076 ±81   | -116 ±16      |
| attention x0.5  | +233 ±37    | -43 ±10       | -165 ±28    | -488 ±52      | +661 ±69    | -306 ±34      |
| attention x2    | +275 ±45    | -43 ±10       | -198 ±33    | -482 ±53      | -81 ±31     | -512 ±54      |
| horizon 8 weeks | +289 ±52    | -82 ±13       | -488 ±40    | -1018 ±74     | +380 ±63    | -1040 ±66     |

## 5. Observations

1. **The reserve decides the outcome; the ordering rule mostly does not.** With no reserve
   (P1, P2) background work takes the most value (3027) and starves about 26% of the owner's
   interactive demand (≈496 units in 4 weeks). The human-gated P0, as modelled, has no
   reserve either and starves just as much (25%). Greedy and FIFO are indistinguishable at
   base load (+12 ±8) because nearly every task gets run anyway. Greedy matters only under
   overload: at load ×2 it is worth +1342 over FIFO, and FIFO even falls below the
   human-gated baseline (3671 vs 3971).

2. **P4 beats the static reserve in most scenarios, not all.** Base case: +247 ±41 value
   (+9.6%), 11 vs 56 starved units, mean cycle time 16.5 h vs 42 h. No static fraction in
   the sweep matches it (S1): 0.10–0.40 give less value and more starvation; 0.50 starves
   less (6 vs 11 units) but realises 23% less value. The sign
   holds under estimate noise, volatility ×0.5–×2, attention ×0.25–×2, load ×2 and an
   8-week horizon (S9). It fails at load ×0.5, where P4 realises less value than P3
   (−70 ±20), P2 and P0, because it declines a quarter of the tasks while capacity is going
   unused. The edge shrinks with noisy estimates (+87 ±46 at noise ×2) and with a longer
   horizon (+9.6% at 4 weeks, +5.3% at 8), so part of it is a short-horizon effect.

3. **Negative results on P4's parts (S7).** Aging: no measurable effect. Releasing the
   slot of a blocked task: no measurable effect on value in any policy (three slots are
   never the bottleneck here; capacity is). The density floor lowers realised value
   (2833 with it, 2969 without, −4.6%); what it buys is 125 fewer attention minutes, half
   the cycle time, 5 fewer starved units (11 vs 17) and a smaller unread-review pile
   (accepted value 2611 vs 2511). "P4 without the floor" is the better policy if the goal
   is realised value under a starvation limit. The same floor appears to help P3
   (2585 → 2644, not tested as a paired difference), plausibly because P3's allowance is
   scarce and P4's is not. The burn curve adds no
   value (2833 vs 2830); it halves starvation (11 vs 24 units) and makes P4 tolerant of a
   bad forecast (forecast ×0.5: 19 starved units with the curve, 83 without), at the cost
   of about 4.6 h of cycle time. With the curve in place, P4 did not need to know whether
   the week is busy or free (12 vs 11 starved units).

4. **The win over the human-gated baseline is mostly an assumption about attention.**
   P2 realises +464 ±45 (+18%) more value than P0 and cuts mean cycle time from 60 h to
   14 h. But attention minutes are almost the same (1049 + 159 owed vs 1104), because
   every finished task still needs a review. Counting only work the owner has actually
   reviewed within the 4 weeks, the difference is not distinguishable from zero for P2
   (+28 ±53) and small for P4 (+48 ±37). The gap moves with the attention assumption: at
   attention ×0.25 P4 leads P0 by +1076; at attention ×2 P0 realises more value than P4
   (−81 ±31). The model's P0 also runs at 49% utilisation in busy weeks, far above the
   10–20% the owner reports, so it is not a calibrated stand-in for today. REF (15.4% in
   busy weeks) matches that anchor but does no background work at all.

5. **Protection is paid for in idle capacity, and it does not remove the owner's own
   cap hits.** P4 leaves 23% of the weekly budget unused and 66% of ready-task-hours idle
   while headroom existed (P3: 18% and 93%; P2: 7% and 18%). When interactive demand is
   twice as volatile as the forecast assumed, P4's starvation rises to 95 units, of which
   67 also occur with no background work at all. Over-forecasting interactive demand by
   ×2 costs 5.5% of value and more than doubles cycle time.

## 6. Limitations and what would be needed to trust this

Blunt version: this spike shows the problem can be stated and measured, and that the
policies separate in a toy world. It does not show that any of them would help in reality.

- **No real data anywhere.** `W`, `S`, the unit itself, task sizes, values, success rates
  and the owner's behaviour are all made up. The ranking flips with load and with
  attention (S5, S6), and those are exactly the things not known.
- **The capacity model is a guess.** Real subscription limits are not published in units,
  the real 5-hour window may be anchored to session start rather than rolling, there may be
  per-model sub-limits, and the cost of a task depends on model, context size and caching.
  Needed: the owner's own usage telemetry for at least 4–8 weeks (per-request usage with
  timestamps, every limit-hit event, reset times).
- **Interactive demand is synthetic.** A two-state chain with a hand-drawn hour profile.
  Starved demand is simply lost; a real owner would wait, retry or change behaviour. The
  "10× a background unit" price of a starved unit is an assumption. Needed: replay of
  recorded interactive traces in place of `interactive_path`, and the owner's stated cost
  of being rate-limited mid-session.
- **Task value has no labels.** Values are lognormal draws. Estimates are unbiased,
  independent and multiplicative; real estimates (human or model) are likely biased and
  correlated, for example systematically over-rating tidy make-work. The floor and the
  greedy rule are only as good as `v̂`. Needed: 100–200 real backlog items scored by the
  owner after completion, and measured calibration of `v̂`, `ĉ`, `p̂` against outcomes.
- **Success is modelled too kindly for autonomy.** Failures are detected instantly and
  for free, a "success" is always worth its full value, wrong-but-plausible output and
  negative-value changes do not exist, and human gating does not improve quality. Real
  autonomous output needs verification, and that is where attention goes. This biases
  P1–P4 upward against P0.
- **Human attention is a stylised queue.** Check-ins are random and independent of the
  backlog, review time does not depend on task size, context switching is free. "Realised
  value" counts work nobody has looked at yet; "accepted value" depends on the 4-week
  cut-off. Neither is the right measure of usefulness.
- **P0 is not the real status quo.** It is "background agents with a gate on every
  attempt", it uses 49% of capacity in busy weeks, and it starves the owner as badly as
  P1/P2. Comparisons against it say little about today's workflow.
- **Short horizon, cold start.** 4 weeks from an empty backlog, with truncation at the
  end. The 8-week check (S8) keeps the ordering but changes the sizes.
- **P4 is flattered and the baselines are not tuned.** P4's forecast is fitted on the same
  generator that produces the test weeks; the sweep covers scale errors and regime
  blindness, not a wrong daily shape or drift. P3's 0.30 comes from the true mean share.
  None of the policies is optimal and no optimal benchmark was computed, so "P4 beats P3"
  means "this P4 beats this P3".
- **Structure left out.** One pool, one model, fixed slot rate, no context limits, no cost
  of parallel agents interfering, at most one decision per task, deadlines are hard.
- **Statistics.** CIs are over seeds only; they say nothing about parameter uncertainty.
  Many comparisons, no multiplicity correction. Results are byte-identical across runs on
  this machine; another platform's math library could change the last digits.

Minimum to move from "formulated" to "believed": (1) telemetry replay for capacity and
interactive demand; (2) measured limits and reset behaviour; (3) owner-labelled task
values and outcomes; (4) a shadow-mode pilot that logs what each policy would have done
and every real rate-limit hit; (5) success thresholds written down before the pilot.

## 7. Reproduce

```
cd <repo>/prototype/spike_scheduler_sim
/usr/local/bin/python3.12 -m unittest -v test_sim     # 18 tests, about 7 s
/usr/local/bin/python3.12 run_experiment.py           # 200 seeds, about 1 minute on 10 cores
```

`run_experiment.py` rewrites `results.json` and prints every table above. Two consecutive
runs (10 workers, then 4 workers) gave identical stdout and identical `results.json`
(sha256 `07f03e41411b0462ab73dd973e61a99c462ebcbf51cadea612faf53ee213c1e3`).
`--seeds N` and `--workers N` are available for quick checks.

Test output:

```
test_caps_never_exceeded (test_sim.CapInvariantTests.test_caps_never_exceeded) ... ok
test_interactive_priority (test_sim.CapInvariantTests.test_interactive_priority)
Interactive demand gets all hard-cap headroom left at the start of the ... ok
test_weekly_reset_in_simulation (test_sim.CapInvariantTests.test_weekly_reset_in_simulation)
Under heavy load the weekly budget runs dry, background work pauses, ... ok
test_different_seeds_differ (test_sim.DeterminismTests.test_different_seeds_differ) ... ok
test_identical_seeds_identical_results (test_sim.DeterminismTests.test_identical_seeds_identical_results) ... ok
test_noise_knob_changes_estimates_only (test_sim.DeterminismTests.test_noise_knob_changes_estimates_only) ... ok
test_world_is_shared_and_not_mutated (test_sim.DeterminismTests.test_world_is_shared_and_not_mutated) ... ok
test_overdraw_is_refused (test_sim.LedgerTests.test_overdraw_is_refused) ... ok
test_rolling_window_accounting (test_sim.LedgerTests.test_rolling_window_accounting) ... ok
test_unused_budget_does_not_carry_over (test_sim.LedgerTests.test_unused_budget_does_not_carry_over) ... ok
test_weekly_reset (test_sim.LedgerTests.test_weekly_reset) ... ok
test_window_matches_brute_force (test_sim.LedgerTests.test_window_matches_brute_force) ... ok
test_no_background_policy_does_nothing (test_sim.PolicyInvariantTests.test_no_background_policy_does_nothing) ... ok
test_p0_gates_every_attempt (test_sim.PolicyInvariantTests.test_p0_gates_every_attempt) ... ok
test_p4_never_runs_below_floor_and_paces (test_sim.PolicyInvariantTests.test_p4_never_runs_below_floor_and_paces) ... ok
test_policies_only_see_estimates (test_sim.PolicyInvariantTests.test_policies_only_see_estimates) ... ok
test_static_reserve_is_respected (test_sim.PolicyInvariantTests.test_static_reserve_is_respected) ... ok
test_task_accounting (test_sim.PolicyInvariantTests.test_task_accounting) ... ok

----------------------------------------------------------------------
Ran 18 tests in 6.885s

OK
```

Files: `sim.py` (model and policies), `run_experiment.py` (experiment and tables),
`test_sim.py` (invariants), `results.json` (all means, CIs and parameters).
