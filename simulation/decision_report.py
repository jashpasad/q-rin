"""Staffing decision under service deadlines (synthetic bank).

Prints and saves the comparison behind the finale's "fund two extra teams early
or late?" slide: exposure, finish month and tasks done by month 24 for four
teams, early (6/6/4), late (4/6/6) and six teams, plus the present-value price
of starting the extra teams early. Run from simulation/:

    python decision_report.py

All figures are relative exposure units on the synthetic bank. The protected
services, deadline and prices are illustrative, not an institution's inputs.
"""
import json

import planning


def main():
    r = planning.staffing_decision()
    print("Protected by month 24:", ", ".join(r["protected"]))
    print("Work needed:", r["required_team_months"], "team-months")
    print(f"{'plan':<14}{'capacity':>9}{'finish':>8}{'done<=24':>10}{'exposure (M)':>14}")
    for key in ("four_teams", "early_6_6_4", "late_4_6_6", "six_teams"):
        z = r[key]
        if z is None:
            print(f"{key:<14} infeasible")
            continue
        print(f"{key:<14}{z['capacity_team_months']:>9}{z['finish']:>8}{z['done_by_deadline']:>10}{z['exposure'] / 1e6:>14.3f}")
    print(f"Early vs late: {100 * r['early_vs_late_reduction']:.2f}% less exposure")
    for price, pv in r["pv_extra_cost_lakh"].items():
        print(f"At Rs {price} lakh per team-month, starting early costs Rs {pv:.1f} lakh more in present value")
    with open("decision_report.json", "w") as f:
        json.dump(r, f, indent=1, default=float)


if __name__ == "__main__":
    main()
