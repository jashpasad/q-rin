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
    return {
        "finish": [finish[j] for j in range(m.N)],
        "objective": objective,
        "solver_gap": float(getattr(result, "mip_gap", 0.0)),
        "solver_status": int(result.status),
    }


def first_decision_set(finish, count=4):
    """Return the earliest tasks by finish month."""
    return {
        m.items[j]["name"]
        for j in sorted(range(m.N), key=lambda j: (finish[j], j))[:count]
    }


def stability_report(rate_multipliers, trials=120, seed=20261219):
    """Freeze plans from noisy rate estimates and score them on the base bank."""
    rng = np.random.default_rng(seed)
    base_plan = m.schedule(m.order_qrin(iters=2500))
    base_first = first_decision_set(base_plan)
    base_score = m.expected_debt(m.order_qrin(iters=2500))
    rows = []
    original_items = deepcopy(m.items)
    original_table = m.TABLE

    for _ in range(trials):
        factors = np.asarray([
            rng.uniform(rate_multipliers[0], rate_multipliers[1])
            for _ in range(m.N)
        ])
        for j, it in enumerate(m.items):
            it["r"] = original_items[j]["r"] * factors[j]
        m.TABLE = {
            scenario: original_table[scenario] * factors[:, None]
            for scenario in m.SCENARIOS
        }
        noisy_order = m.order_qrin(iters=2500)
        noisy_finish = m.schedule(noisy_order)
        m.items = deepcopy(original_items)
        m.TABLE = original_table
        score = m.expected_debt(noisy_order)
        rows.append({
            "cost_increase": score / base_score - 1.0,
            "first_decisions_stable": first_decision_set(noisy_finish) == base_first,
        })

    return {
        "trials": trials,
        "median_cost_increase": float(np.median([r["cost_increase"] for r in rows])) ,
        "stable_first_decision_rate": sum(r["first_decisions_stable"] for r in rows) / trials,
        "base_first_decisions": sorted(base_first),
    }
