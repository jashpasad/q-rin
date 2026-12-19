"""Supervisory view: does coordinating migration across institutions reduce
sector-wide harvest debt?

Sector: one payment-system operator (UPI- and NACH-style switch) and three
member banks of different sizes. Some channels are two-ended: a bank's UPI
credential path and its NACH file exchange are protected only when BOTH the
bank's side and the operator's side are migrated. Each institution has its
own migration teams.

Strategies compared (true sector debt is always evaluated with both ends):
  coordinated   one joint plan optimised for total sector debt
  independent   each institution runs Q-RIN on its own, assuming the other
                end of every shared channel is already done
  mosca         each institution uses the Mosca X+Y ranking on its own

All parameters are synthetic and illustrative.
"""
import copy, json, math, random
import numpy as np
import harvest_debt_sim as M

random.seed(3); np.random.seed(3)
GRID = M.GRID
SC = list(M.SCENARIOS)
W = {s: M.SCENARIOS[s]["weight"] for s in SC}
SHARED = {"UPI credential blocks (RSA-2048)": ("UPI switch endpoint", 3, ["Operator HSM upgrade"]),
          "NACH host-to-host files": ("NACH file gateway", 2, [])}


def cum_table(r, L):
    out = {}
    for s in SC:
        rate = r * M.F(GRID / 12.0 + L, s)
        out[s] = np.concatenate([[0.0], np.cumsum((rate[1:] + rate[:-1]) / 2.0)])
    return out


def debt_at(tab, C):
    C = min(C, len(GRID) - 1)
    lo = int(math.floor(C)); hi = min(lo + 1, len(GRID) - 1); f = C - lo
    return sum(W[s] * (tab[s][lo] * (1 - f) + tab[s][hi] * f) for s in SC)


# ---------------------------------------------------------------- build sector
tasks = {}      # task id -> dict(owner, effort, preds)
exposures = []  # dict(name, owner, tab, needs=[task ids], L, r)
banks = {"Bank A": (1.0, 4), "Bank B": (0.6, 3), "Bank C": (0.3, 2)}
OP = "Operator"
teams = {OP: 3}
for b, (size, nteams) in banks.items():
    teams[b] = nteams
    for it in M.items:
        tid = f"{b}|{it['name']}"
        tasks[tid] = dict(owner=b, effort=max(1, round(it["effort"] * (0.7 + 0.3 * size))),
                          preds=[f"{b}|{p}" for p in it["preds"]], name=it["name"])
        if it["r"] > 0:
            needs = [tid]
            if it["name"] in SHARED:
                oname, oeff, opreds = SHARED[it["name"]]
                otid = f"{OP}|{oname} ({b})"
                tasks[otid] = dict(owner=OP, effort=oeff, preds=[f"{OP}|{p}" for p in opreds], name=f"{oname} ({b})")
                needs.append(otid)
            r = it["r"] * size * np.random.uniform(0.8, 1.25)
            exposures.append(dict(name=f"{b}: {it['name']}", owner=b, r=r, L=it["L"], needs=needs,
                                  tab=cum_table(r, it["L"]), shared=len(needs) > 1))
tasks[f"{OP}|Operator HSM upgrade"] = dict(owner=OP, effort=5, preds=[], name="Operator HSM upgrade")
for name, cls, vol, h, eff in [("Operator switch logs (RSA-wrapped)", "CRED", 300000, 0.002, 4),
                               ("Operator DR replication", "PAY", 40000, 0.15, 4),
                               ("Operator member portal", "KYC", 800, 0.8, 2)]:
    L, v = M.CLASSES[cls]
    tid = f"{OP}|{name}"
    tasks[tid] = dict(owner=OP, effort=eff, preds=[], name=name)
    r = vol * v * h
    exposures.append(dict(name=name, owner=OP, r=r, L=L, needs=[tid], tab=cum_table(r, L), shared=False))
OWNERS = list(teams)
BY_OWNER = {o: [t for t in tasks if tasks[t]["owner"] == o] for o in OWNERS}


def schedule_owner(order, nteams):
    """List-schedule one institution's tasks (precedence within the institution)."""
    finish, free, remaining, t_now = {}, [0.0] * nteams, list(order), 0.0
    while remaining:
        free.sort(); t_now = max(t_now, free[0])
        chosen = next((j for j in remaining if all(p in finish and finish[p] <= t_now + 1e-9 for p in tasks[j]["preds"])), None)
        if chosen is None:
            t_now = min(f for f in finish.values() if f > t_now + 1e-9); free[0] = max(free[0], t_now); continue
        end = max(free[0], t_now) + tasks[chosen]["effort"]
        finish[chosen] = end; free[0] = end; remaining.remove(chosen)
    return finish


def sector_debt(orders, view=None):
    """True sector debt; with view=owner, the debt that owner perceives when it
    assumes other institutions' tasks are already complete."""
    fin = {}
    for o in OWNERS:
        fin.update(schedule_owner(orders[o], teams[o]))
    tot = 0.0
    for e in exposures:
        if view is None:
            C = max(fin[t] for t in e["needs"])
        else:
            own = [fin[t] for t in e["needs"] if tasks[t]["owner"] == view]
            if not own:
                continue
            C = max(own)
        tot += debt_at(e["tab"], C)
    return tot


def seed_order(owner):
    w = {t: 0.0 for t in BY_OWNER[owner]}
    for e in exposures:
        for t in e["needs"]:
            if t in w:
                w[t] += e["r"] * sum(W[s] * float(M.F(e["L"] + 1, s)) for s in SC)
    for t in BY_OWNER[owner]:            # enablers inherit dependants' weight
        for u in BY_OWNER[owner]:
            if t in tasks[u]["preds"]:
                w[t] += w[u]
    return sorted(BY_OWNER[owner], key=lambda t: -w[t] / tasks[t]["effort"])


def local_search(orders, objective, owners, iters):
    best = objective(orders)
    for _ in range(iters):
        o = random.choice(owners)
        cand = dict(orders); lst = cand[o][:]
        a, b = random.sample(range(len(lst)), 2)
        if random.random() < 0.5:
            lst[a], lst[b] = lst[b], lst[a]
        else:
            x = lst.pop(a); lst.insert(b, x)
        cand[o] = lst
        v = objective(cand)
        if v < best:
            best, orders = v, cand
    return orders


def mosca_order(owner):
    L = {}
    for e in exposures:
        for t in e["needs"]:
            L[t] = max(L.get(t, 0), e["L"])
    return sorted(BY_OWNER[owner], key=lambda t: -(L.get(t, 0) + tasks[t]["effort"] / 12))


if __name__ == "__main__":
    seeds = {o: seed_order(o) for o in OWNERS}
    coord = local_search(seeds, sector_debt, OWNERS, 6000)
    indep = {}
    for o in OWNERS:
        indep[o] = local_search(seeds, lambda od, o=o: sector_debt(od, view=o), [o], 2500)[o]
    mosca = {o: mosca_order(o) for o in OWNERS}
    res = {k: sector_debt(v) for k, v in [("coordinated", coord), ("independent", indep), ("mosca", mosca)]}

    def shared_debt(orders):
        fin = {}
        for o in OWNERS:
            fin.update(schedule_owner(orders[o], teams[o]))
        return sum(debt_at(e["tab"], max(fin[t] for t in e["needs"])) for e in exposures if e["shared"])

    def op_finish(orders):
        f = schedule_owner(orders[OP], teams[OP])
        return {tasks[t]["name"]: round(f[t], 1) for t in BY_OWNER[OP]}

    out = dict(total=res, shared={k: shared_debt(v) for k, v in [("coordinated", coord), ("independent", indep), ("mosca", mosca)]},
               operator_schedule_coordinated=op_finish(coord), operator_schedule_independent=op_finish(indep),
               n_tasks=len(tasks), n_exposures=len(exposures), n_shared=sum(e["shared"] for e in exposures))
    json.dump(out, open("sector_results.json", "w"), indent=1)
    print(f"tasks {len(tasks)}, exposures {len(exposures)}, shared channels {out['n_shared']}")
    for k, v in res.items():
        print(f"  {k:12s} sector debt {v:12.0f}   shared-channel debt {out['shared'][k]:10.0f}")
    print(f"Coordination saves {1 - res['coordinated'] / res['independent']:.1%} vs independent Q-RIN plans, "
          f"{1 - res['coordinated'] / res['mosca']:.1%} vs independent Mosca rankings")
    print(f"Shared-channel debt: coordinated saves {1 - out['shared']['coordinated'] / out['shared']['independent']:.1%} vs independent")
    print("Operator schedule (coordinated):", out["operator_schedule_coordinated"])
    print("Operator schedule (independent):", out["operator_schedule_independent"])
