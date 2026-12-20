"""Reusable constrained planning helpers for the Q-RIN simulation."""

from copy import deepcopy

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import lil_matrix

import harvest_debt_sim as m


def static_cohort_first_event_probability(monthly_probability, months):
    """Probability that at least one first-event occurs in a fixed cohort.

    This assumes independent monthly trials and is for comparative modeling
    only. It is intentionally separate from the cumulative relative units.
    """
    p = float(monthly_probability)
    n = int(months)
    if not 0.0 <= p <= 1.0:
        raise ValueError("monthly_probability must be between 0 and 1")
    if n < 0:
        raise ValueError("months must be non-negative")
    return 1.0 - (1.0 - p) ** n


def solve_exact(team_capacity, horizon, deadlines=None, time_limit=60):
    """Solve the synthetic bank schedule with monthly team capacity.

    team_capacity may be an integer or a list of team counts indexed by month.
    deadlines maps task index to latest acceptable finish month.
    """
    deadlines = deadlines or {}
    effort = [it["effort"] for it in m.items]
    options = [
        (j, t)
        for j in range(m.N)
        for t in range(effort[j], min(deadlines.get(j, horizon), horizon) + 1)
    ]
    dependencies = [
        (m.IDX[name], j)
        for j, it in enumerate(m.items)
        for name in it["preds"]
    ]

    row_count = m.N + horizon + len(dependencies)
    a = lil_matrix((row_count, len(options)))
    lower = [1.0] * m.N + [-np.inf] * (horizon + len(dependencies))
    upper = []
    upper.extend([1.0] * m.N)
    if isinstance(team_capacity, list):
        upper.extend(team_capacity)
    else:
        upper.extend([team_capacity] * horizon)
    upper.extend([-effort[j] for _, j in dependencies])

    for k, (j, t) in enumerate(options):
        a[j, k] = 1
        a[m.N + t - effort[j]:m.N + t, k] = 1
        for dep_k, (predecessor, dependent) in enumerate(dependencies):
            if j == predecessor:
                a[m.N + horizon + dep_k, k] = t
            if j == dependent:
                a[m.N + horizon + dep_k, k] = -t

    cost = np.array([
        sum(
            m.debt_at(j, t, scenario) * m.SCENARIOS[scenario]["weight"]
            for scenario in m.SCENARIOS
        )
        for j, t in options
    ])

    result = milp(
        cost / 1e3,
        integrality=np.ones(len(options)),
        bounds=Bounds(0, 1),
        constraints=LinearConstraint(a.tocsr(), lower, upper),
        options={"mip_rel_gap": 0.000001, "time_limit": time_limit},
    )
    if result.x is None:
        return None

    finish = {
        j: t
        for k, (j, t) in enumerate(options)
        if result.x[k] > 0.5
    }
    if len(finish) != m.N:
        return None
    if isinstance(team_capacity, list):
        capacity = team_capacity
    else:
        capacity = [team_capacity] * horizon
    for month in range(horizon):
        active = sum(
            1
            for j, finish_month in finish.items()
            if finish_month - effort[j] <= month < finish_month
        )
        if active > capacity[month]:
            return None
    for j, it in enumerate(m.items):
        if j not in finish:
            return None
        for predecessor_name in it["preds"]:
            predecessor = m.IDX[predecessor_name]
            if finish[predecessor] > finish[j] - effort[j]:
                return None
    for j, latest in deadlines.items():
        if finish[j] > latest:
            return None
    objective = sum(
        m.debt_at(j, finish[j], scenario) * m.SCENARIOS[scenario]["weight"]
        for j in range(m.N)
        for scenario in m.SCENARIOS
    )
    bound = getattr(result, "mip_dual_bound", None)
    return {
        "finish": [finish[j] for j in range(m.N)],
        "objective": objective,
        "bound": float(bound) * 1e3 if bound is not None else None,
        "solver_gap": float(getattr(result, "mip_gap", 0.0)),
        "solver_status": int(result.status),
    }


def first_decision_set(finish, count=4):
    """Return the earliest tasks by finish month."""
    return {
        m.items[j]["name"]
        for j in sorted(range(m.N), key=lambda j: (finish[j], j))[:count]
    }


def stability_report(trials=120, seed=20261219, factor=2.0, iters=2500):
    """Plan on noisy rate estimates, then score each frozen plan on the base bank.

    Each task's rate is multiplied by a log-uniform factor in [1/factor, factor].
    The baseline plan and its score come from one planner run, so the
    comparison is like for like.
    """
    import random

    rng = np.random.default_rng(seed)
    random.seed(7)
    base_order = m.order_qrin(iters=iters)
    base_score = m.expected_debt(base_order)
    base_first = first_decision_set(m.schedule(base_order))
    original_items = deepcopy(m.items)
    original_table = m.TABLE
    rows = []
    try:
        for k in range(trials):
            random.seed(900 + k)
            factors = np.exp(rng.uniform(-np.log(factor), np.log(factor), m.N))
            for j, it in enumerate(m.items):
                it["r"] = original_items[j]["r"] * factors[j]
            m.TABLE = {s: a * factors[:, None] for s, a in original_table.items()}
            noisy_order = m.order_qrin(iters=iters)
            m.items = deepcopy(original_items)
            m.TABLE = original_table
            rows.append({
                "cost_increase": m.expected_debt(noisy_order) / base_score - 1.0,
                "first_decisions_stable": first_decision_set(m.schedule(noisy_order)) == base_first,
            })
    finally:
        m.items = deepcopy(original_items)
        m.TABLE = original_table
    return {
        "trials": trials,
        "median_cost_increase": float(np.median([r["cost_increase"] for r in rows])),
        "stable_first_decision_rate": sum(r["first_decisions_stable"] for r in rows) / trials,
        "base_first_decisions": sorted(base_first),
    }


def first_decision_set_from_schedule(sched, count=4):
    """Earliest-finishing tasks from a heuristic schedule dict {task: finish}."""
    return first_decision_set([sched[j] for j in range(m.N)], count)


def present_value_difference(price_per_team_month, extra_teams=2, months=24,
                             shift_months=12, annual_rate=0.10):
    """Extra present cost of paying for extra teams `shift_months` earlier.

    Payments are made at the end of each month. The late plan pays the same
    nominal amount, shifted later. Prices are illustrative.
    """
    d = (1 + annual_rate) ** (1 / 12) - 1
    return sum(
        extra_teams * price_per_team_month * ((1 + d) ** (-j) - (1 + d) ** (-j - shift_months))
        for j in range(1, months + 1)
    )


DEFAULT_PROTECTED = (
    "IFSC exchange order flow",
    "SWIFT cross-border messaging",
    "SFMS / RTGS / NEFT",
)


def staffing_decision(protected=None, deadline=24, prices=(3, 5, 8), time_limit=60):
    """Compare four-team, early, late and six-team staffing under service deadlines.

    Returns exposure, finish month, tasks done by the deadline and the
    present-value price of starting the extra teams early. All inputs are the
    synthetic bank; the protected services and prices are illustrative.
    """
    names = protected or DEFAULT_PROTECTED
    missing = [n for n in names if n not in m.IDX]
    if missing:
        raise KeyError("unknown task names: " + ", ".join(missing))
    deadlines = {m.IDX[n]: deadline for n in names}
    profiles = {
        "four_teams": (4, 48),
        "early_6_6_4": ([6] * 24 + [4] * 12, 36),
        "late_4_6_6": ([4] * 12 + [6] * 24, 36),
        "six_teams": (6, 36),
    }
    out = {}
    for key, (cap, horizon) in profiles.items():
        z = solve_exact(cap, horizon, deadlines, time_limit=time_limit)
        if z is None:
            out[key] = None
            continue
        out[key] = {
            "exposure": z["objective"],
            "finish": max(z["finish"]),
            "done_by_deadline": sum(f <= deadline for f in z["finish"]),
            "capacity_team_months": sum(cap) if isinstance(cap, list) else cap * horizon,
            "solver_gap": z["solver_gap"],
        }
    if out["early_6_6_4"] and out["late_4_6_6"]:
        out["early_vs_late_reduction"] = 1 - out["early_6_6_4"]["exposure"] / out["late_4_6_6"]["exposure"]
    out["pv_extra_cost_lakh"] = {p: present_value_difference(p) for p in prices}
    out["protected"] = list(names)
    out["required_team_months"] = sum(it["effort"] for it in m.items)
    return out
