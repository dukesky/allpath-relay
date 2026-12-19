"""Run the scheduling spike: main comparison + sensitivity sweeps.

    /usr/local/bin/python3.12 run_experiment.py            # 200 seeds, all cores
    /usr/local/bin/python3.12 run_experiment.py --seeds 20 --workers 1

Deterministic: the same command always rewrites the same results.json and
prints the same tables. Every policy is run on the same seeds (paired).
"""

import argparse
import json
import math
import multiprocessing
import os
from dataclasses import asdict, replace

import sim
from sim import Params

BASE = Params()
HERE = os.path.dirname(os.path.abspath(__file__))

# ---------------------------------------------------------------------------
# Policy catalogue: label -> (kind, keyword arguments). Parameters are fixed
# here once; nothing below is tuned per seed or per scenario.
# ---------------------------------------------------------------------------
POLICIES = {
    "REF no-background": ("ref", {}),
    "P0 human-gated": ("p0", {}),
    "P1 FIFO": ("p1", {}),
    "P2 greedy": ("p2", {}),
    "P3 static reserve 0.30": ("p3", {"reserve": 0.30}),
    "P4 pacing+protection": ("p4", {}),
    # reserve-fraction sweep
    "P3 reserve 0.10": ("p3", {"reserve": 0.10}),
    "P3 reserve 0.20": ("p3", {"reserve": 0.20}),
    "P3 reserve 0.40": ("p3", {"reserve": 0.40}),
    "P3 reserve 0.50": ("p3", {"reserve": 0.50}),
    # forecast-error sweep (P4 and P4 without the burn curve)
    "P4 forecast x0.5": ("p4", {"bias": 0.5}),
    "P4 forecast x1.5": ("p4", {"bias": 1.5}),
    "P4 forecast x2.0": ("p4", {"bias": 2.0}),
    "P4 regime-blind": ("p4", {"regime_blind": True}),
    "P4-nopace": ("p4", {"use_pacing": False}),
    "P4-nopace forecast x0.5": ("p4", {"use_pacing": False, "bias": 0.5}),
    "P4-nopace forecast x2.0": ("p4", {"use_pacing": False, "bias": 2.0}),
    "P4-nopace regime-blind": ("p4", {"use_pacing": False, "regime_blind": True}),
    # ablations
    "P2 + release slot on block": ("p2", {"release_slot_on_block": True}),
    "P3 + release slot on block": ("p3", {"reserve": 0.30, "release_slot_on_block": True}),
    "P4 - release (slot held)": ("p4", {"release_slot_on_block": False}),
    "P4 - aging": ("p4", {"use_aging": False}),
    "P4 - floor": ("p4", {"floor_q": 0.0}),
    "P3 + floor q25": ("p3", {"reserve": 0.30, "floor_q": 0.25}),
    # floor sweep
    "P4 floor q10": ("p4", {"floor_q": 0.10}),
    "P4 floor q50": ("p4", {"floor_q": 0.50}),
}
MAIN = ["REF no-background", "P0 human-gated", "P1 FIFO", "P2 greedy",
        "P3 static reserve 0.30", "P4 pacing+protection"]
CORE = MAIN[1:]

SCENARIOS = {   # name -> (Params, policy labels)
    "base": (BASE, list(POLICIES)),
    "noise x0": (replace(BASE, noise=0.0), CORE),
    "noise x0.5": (replace(BASE, noise=0.5), CORE),
    "noise x2": (replace(BASE, noise=2.0), CORE),
    "volatility x0.5": (replace(BASE, volatility=0.5), MAIN),
    "volatility x2": (replace(BASE, volatility=2.0), MAIN),
    "load x0.5": (replace(BASE, load=0.5), MAIN),
    "load x2": (replace(BASE, load=2.0), MAIN),
    "attention x0.25": (replace(BASE, attention_scale=0.25), CORE),
    "attention x0.5": (replace(BASE, attention_scale=0.5), CORE),
    "attention x2": (replace(BASE, attention_scale=2.0), CORE),
    "horizon 8 weeks": (replace(BASE, n_weeks=8), MAIN),
}

# ---------------------------------------------------------------------------
# Worker
# ---------------------------------------------------------------------------
_CTX = {}   # per-process cache: forecast and floors are fitted on BASE only


def _forecast():
    if "forecast" not in _CTX:
        _CTX["forecast"] = sim.Forecast(BASE)
    return _CTX["forecast"]


def _floor(q):
    if ("floor", q) not in _CTX:
        _CTX[("floor", q)] = sim.density_floor(BASE, q)
    return _CTX[("floor", q)]


def make_policy(label):
    kind, kw = POLICIES[label]
    kw = dict(kw)
    if kind == "ref":
        return sim.NoBackground()
    if kind == "p0":
        return sim.P0HumanGated()
    if kind == "p1":
        return sim.P1Fifo(**kw)
    if kind == "p2":
        return sim.P2Greedy(**kw)
    if kind == "p3":
        return sim.P3StaticReserve(floor=_floor(kw.pop("floor_q", 0.0)), **kw)
    floor = _floor(kw.pop("floor_q", 0.25))
    return sim.P4Pacing(_forecast(), floor, **kw)


def run_cell(job):
    scenario, seed = job
    params, labels = SCENARIOS[scenario]
    world = sim.generate_world(params, seed)
    makework = _floor(0.25)     # one fixed yardstick for "make-work" in all runs
    return [sim.simulate(world, make_policy(label), params, makework) for label in labels]


# ---------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------
def mean_ci(xs):
    """Mean and 95% CI half-width (normal approximation) over non-missing values."""
    xs = [x for x in xs if x is not None]
    n = len(xs)
    if n == 0:
        return None, None, 0
    m = sum(xs) / n
    if n < 2:
        return m, None, n
    var = sum((x - m) ** 2 for x in xs) / (n - 1)
    return m, 1.96 * math.sqrt(var / n), n


def paired(a, b):
    """Mean of (a - b) over seeds where both exist, CI half-width, share a > b."""
    d = [x - y for x, y in zip(a, b) if x is not None and y is not None]
    m, h, n = mean_ci(d)
    return m, h, n, (sum(1 for x in d if x > 0) / n if n else None)


def sig(x, digits=6):
    if x is None:
        return None
    return float(f"{x:.{digits}g}")


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------
def cell(xs, fmt="{:.1f}", scale=1.0):
    m, h, n = mean_ci(xs)
    if m is None:
        return "n/a"
    out = fmt.format(m * scale)
    if h is not None:
        out += " ±" + fmt.format(h * scale)
    return out


def table(title, header, rows):
    widths = [max(len(str(r[i])) for r in [header] + rows) for i in range(len(header))]
    line = lambda r: "| " + " | ".join(str(c).ljust(w) for c, w in zip(r, widths)) + " |"
    print(f"\n### {title}\n")
    print(line(header))
    print("|" + "|".join("-" * (w + 2) for w in widths) + "|")
    for r in rows:
        print(line(r))


def col(data, scenario, label, metric):
    return [m[metric] for m in data[scenario][label]]


COLS_A = [("value", "realised value", "{:.0f}", 1), ("value_accepted", "accepted value", "{:.0f}", 1),
          ("utilisation", "weekly util %", "{:.1f}", 100), ("bg_units", "bg units", "{:.0f}", 1),
          ("wasted_failed_units", "units wasted (failed)", "{:.0f}", 1),
          ("starve_events", "starv. events", "{:.1f}", 1), ("starve_units", "starv. units", "{:.1f}", 1),
          ("starve_share", "starved % of demand", "{:.2f}", 100)]
COLS_B = [("cycle_mean_h", "cycle mean h", "{:.1f}", 1), ("cycle_p90_h", "cycle p90 h", "{:.1f}", 1),
          ("touches", "human touches", "{:.1f}", 1), ("attention_min", "attention min", "{:.0f}", 1),
          ("attention_owed_min", "review min owed", "{:.0f}", 1),
          ("value_per_attention_min", "value / attn min", "{:.2f}", 1),
          ("idle_share", "idle-ready % w/ headroom", "{:.1f}", 100)]
COLS_C = [("utilisation_busy_weeks", "util % busy weeks", "{:.1f}", 100),
          ("utilisation_free_weeks", "util % free weeks", "{:.1f}", 100),
          ("tasks_arrived", "arrived", "{:.1f}", 1), ("tasks_done", "done", "{:.1f}", 1),
          ("tasks_failed", "failed x3", "{:.1f}", 1), ("tasks_expired", "expired", "{:.1f}", 1),
          ("tasks_declined", "declined", "{:.1f}", 1), ("makework_units", "make-work units", "{:.0f}", 1),
          ("block_latency_mean_h", "human latency h", "{:.1f}", 1)]
COLS_S = [("value", "realised value", "{:.0f}", 1), ("value_accepted", "accepted value", "{:.0f}", 1),
          ("utilisation", "util %", "{:.1f}", 100),
          ("starve_units", "starv. units", "{:.1f}", 1), ("starve_share", "starved %", "{:.2f}", 100),
          ("cycle_mean_h", "cycle mean h", "{:.1f}", 1), ("attention_min", "attention min", "{:.0f}", 1),
          ("makework_units", "make-work units", "{:.0f}", 1)]


def metric_table(data, title, rows, cols, first="policy"):
    """rows: list of (row label, scenario, policy label)."""
    body = [[name] + [cell(col(data, sc, lab, k), fmt, scale) for k, _, fmt, scale in cols]
            for name, sc, lab in rows]
    table(title, [first] + [h for _, h, _, _ in cols], body)


def print_tables(data, n_seeds):
    print(f"# Spike results: {n_seeds} seeds, 4-week horizon, paired across policies")
    print("# cells are mean ±95% CI half-width over seeds; all inputs are ASSUMED")
    base = lambda labs: [(lab, "base", lab) for lab in labs]
    metric_table(data, "T1a. Main comparison (base case): value, capacity, starvation", base(MAIN), COLS_A)
    metric_table(data, "T1b. Main comparison (base case): time and human attention", base(MAIN), COLS_B)
    metric_table(data, "T1c. Main comparison (base case): by regime, task fates", base(MAIN), COLS_C)

    pairs = [("P1 FIFO", "P0 human-gated"), ("P2 greedy", "P0 human-gated"),
             ("P3 static reserve 0.30", "P0 human-gated"), ("P4 pacing+protection", "P0 human-gated"),
             ("P2 greedy", "P1 FIFO"), ("P3 static reserve 0.30", "P2 greedy"),
             ("P4 pacing+protection", "P2 greedy"), ("P4 pacing+protection", "P3 static reserve 0.30"),
             ("P4 pacing+protection", "REF no-background")]
    rows = []
    for a, b in pairs:
        r = [f"{a}  minus  {b}"]
        for k, fmt in (("value", "{:+.0f}"), ("value_accepted", "{:+.0f}"), ("starve_units", "{:+.1f}"),
                       ("attention_min", "{:+.0f}"), ("cycle_mean_h", "{:+.1f}")):
            m, h, n, share = paired(col(data, "base", a, k), col(data, "base", b, k))
            r.append("n/a" if m is None else f"{fmt.format(m)} ±{h:.1f} ({share * 100:.0f}% of seeds >0)")
        rows.append(r)
    table("T2. Paired differences (base case, same seeds)",
          ["comparison", "realised value", "accepted value", "starvation units", "attention min",
           "cycle mean h"], rows)

    rows = []
    for lab in CORE:
        r = [lab]
        for k in ("starve_events", "starve_units", "interactive_units"):
            m, h, n, share = paired(col(data, "base", lab, k), col(data, "base", "REF no-background", k))
            r.append(f"{m:+.1f} ±{h:.1f}")
        rows.append(r)
    table("T2b. Starvation attributable to background work = policy minus REF (paired, base case)",
          ["policy", "extra starvation events", "extra starved units", "interactive units served vs REF"], rows)

    rows = []
    for a, b in (("P2 greedy", "P3 static reserve 0.30"), ("P2 greedy", "P4 pacing+protection"),
                 ("P3 static reserve 0.30", "P4 pacing+protection")):
        dv = paired(col(data, "base", a, "value"), col(data, "base", b, "value"))[0]
        ds = paired(col(data, "base", a, "starve_units"), col(data, "base", b, "starve_units"))[0]
        rows.append([f"{a} vs {b}", f"{dv:+.0f}", f"{ds:+.1f}",
                     f"{dv / ds:.2f}" if abs(ds) > 1e-9 and dv / ds > 0 else "n/a (one dominates)"])
    table("T3. Value gained per extra starved interactive unit (break-even price)",
          ["A vs B", "value A-B", "starved units A-B", "A wins only if a starved unit costs less than"], rows)

    metric_table(data, "S1. Sensitivity: static reserve fraction (P3, base case)",
                 [("P2 greedy (reserve 0)", "base", "P2 greedy")]
                 + [(f"P3 reserve {r:.2f}", "base",
                     "P3 static reserve 0.30" if r == 0.30 else f"P3 reserve {r:.2f}")
                    for r in (0.10, 0.20, 0.30, 0.40, 0.50)]
                 + [("P4 (for reference)", "base", "P4 pacing+protection")], COLS_S)
    for knob, levels in (("noise", ("noise x0", "noise x0.5", "base", "noise x2")),
                         ("volatility", ("volatility x0.5", "base", "volatility x2")),
                         ("load", ("load x0.5", "base", "load x2")),
                         ("attention", ("attention x0.25", "attention x0.5", "base", "attention x2"))):
        rows = []
        for sc in levels:
            for lab in SCENARIOS[sc][1] if sc != "base" else SCENARIOS[levels[0]][1]:
                rows.append((f"{sc if sc != 'base' else knob + ' x1 (base)'} / {lab}", sc, lab))
        titles = {"noise": "S2. Sensitivity: estimate noise (value, cost and p estimates)",
                  "volatility": "S3. Sensitivity: interactive-demand volatility (P4 forecast NOT refitted)",
                  "load": "S5. Sensitivity: backlog load (task arrival rate)",
                  "attention": "S6. Sensitivity: human attention (check-ins per day)"}
        metric_table(data, titles[knob], rows, COLS_S, first="scenario / policy")
        if knob == "volatility":
            metric_table(data, "S4. Sensitivity: mis-forecast of interactive demand (base case world)",
                         base(["P4 forecast x0.5", "P4 pacing+protection", "P4 forecast x1.5",
                               "P4 forecast x2.0", "P4 regime-blind", "P4-nopace forecast x0.5",
                               "P4-nopace", "P4-nopace forecast x2.0", "P4-nopace regime-blind"]), COLS_S)
    metric_table(data, "S7. Ablation: which part of P4 does what (base case)",
                 base(["P2 greedy", "P2 + release slot on block", "P3 static reserve 0.30",
                       "P3 + release slot on block", "P3 + floor q25", "P4 pacing+protection",
                       "P4 - release (slot held)", "P4 - aging", "P4 - floor", "P4-nopace",
                       "P4 floor q10", "P4 floor q50"]), COLS_S)
    metric_table(data, "S8. Horizon check: 8 weeks instead of 4 (base case otherwise)",
                 [(lab, "horizon 8 weeks", lab) for lab in MAIN], COLS_S)

    rows = []
    for sc in SCENARIOS:
        r = [sc]
        for a, b in (("P4 pacing+protection", "P3 static reserve 0.30"),
                     ("P4 pacing+protection", "P2 greedy"), ("P4 pacing+protection", "P0 human-gated")):
            for k, fmt in (("value", "{:+.0f}"), ("starve_units", "{:+.0f}")):
                m, h, n, share = paired(col(data, sc, a, k), col(data, sc, b, k))
                r.append(f"{fmt.format(m)} ±{h:.0f}")
        rows.append(r)
    table("S9. Does the ordering hold? Paired differences of P4 against P3, P2, P0 in every scenario",
          ["scenario", "value P4-P3", "starved P4-P3", "value P4-P2", "starved P4-P2",
           "value P4-P0", "starved P4-P0"], rows)


# ---------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, default=200)
    ap.add_argument("--workers", type=int, default=os.cpu_count() or 1)
    ap.add_argument("--out", default=os.path.join(HERE, "results.json"))
    args = ap.parse_args()

    jobs = [(sc, seed) for sc in SCENARIOS for seed in range(args.seeds)]
    if args.workers > 1:
        with multiprocessing.Pool(args.workers) as pool:
            out = pool.map(run_cell, jobs, chunksize=8)     # order-preserving
    else:
        out = [run_cell(j) for j in jobs]

    data = {sc: {lab: [] for lab in labels} for sc, (_, labels) in SCENARIOS.items()}
    for (sc, _), results in zip(jobs, out):
        for lab, metrics in zip(SCENARIOS[sc][1], results):
            data[sc][lab].append(metrics)

    summary = {}
    for sc, by_label in data.items():
        summary[sc] = {}
        for lab, runs in by_label.items():
            summary[sc][lab] = {}
            for k in runs[0]:
                m, h, n = mean_ci([r[k] for r in runs])
                summary[sc][lab][k] = {"mean": sig(m), "ci95": sig(h), "n": n}
    result = {
        "note": "Simulation with ASSUMED parameters. Formulation check, not a forecast.",
        "seeds": args.seeds,
        "base_params": asdict(BASE),
        "scenario_overrides": {sc: {k: v for k, v in asdict(p).items() if v != asdict(BASE)[k]}
                               for sc, (p, _) in SCENARIOS.items()},
        "policies": {lab: {"kind": kind, **kw} for lab, (kind, kw) in POLICIES.items()},
        "fitted": {"density_floor_q25": sig(_floor(0.25)), "forecast_quantile": 0.90},
        "summary": summary,
    }
    with open(args.out, "w") as f:
        json.dump(result, f, indent=1, sort_keys=True)
        f.write("\n")

    print_tables(data, args.seeds)
    print(f"\nwrote {args.out}")


if __name__ == "__main__":
    main()
