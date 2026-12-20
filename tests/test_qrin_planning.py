import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "simulation"))

import harvest_debt_sim as m
import planning


class PlanningTests(unittest.TestCase):
    def test_static_cohort_probability(self):
        self.assertAlmostEqual(
            planning.static_cohort_first_event_probability(0.005, 48),
            0.21384555231570723,
        )
        self.assertEqual(planning.static_cohort_first_event_probability(0.5, 0), 0.0)
        with self.assertRaises(ValueError):
            planning.static_cohort_first_event_probability(-0.1, 12)

    def test_exact_solver_reference_schedule(self):
        result = planning.solve_exact(4, 48, time_limit=20)
        self.assertIsNotNone(result)
        self.assertEqual(len(result["finish"]), m.N)
        self.assertLess(max(result["finish"]), 49)
        self.assertLess(result["objective"], 1.475e6)
        self.assertLess(result["solver_gap"], 0.001)

    def test_exact_solver_enforces_deadline(self):
        deadlines = {m.IDX["SWIFT cross-border messaging"]: 24}
        result = planning.solve_exact(4, 48, deadlines, time_limit=20)
        self.assertIsNotNone(result)
        self.assertLessEqual(
            result["finish"][m.IDX["SWIFT cross-border messaging"]],
            24,
        )

    def test_exact_solver_respects_capacity_and_dependencies(self):
        result = planning.solve_exact(4, 48, time_limit=20)
        self.assertIsNotNone(result)
        effort = [it["effort"] for it in m.items]
        finish = result["finish"]
        for month in range(48):
            active = sum(
                1
                for j, end in enumerate(finish)
                if end - effort[j] <= month < end
            )
            self.assertLessEqual(active, 4)
        for j, it in enumerate(m.items):
            for predecessor_name in it["preds"]:
                predecessor = m.IDX[predecessor_name]
                self.assertLessEqual(
                    finish[predecessor],
                    finish[j] - effort[j],
                )

    def test_solver_reports_bound(self):
        result = planning.solve_exact(4, 48, time_limit=20)
        self.assertIsNotNone(result["bound"])
        self.assertLessEqual(result["bound"], result["objective"] * (1 + 1e-9))

    def test_staffing_decision_reproduces_finale_numbers(self):
        r = planning.staffing_decision(time_limit=30)
        self.assertEqual(r["required_team_months"], 187)
        self.assertAlmostEqual(r["early_6_6_4"]["exposure"] / 1e6, 1.307, places=3)
        self.assertAlmostEqual(r["late_4_6_6"]["exposure"] / 1e6, 1.485, places=3)
        self.assertAlmostEqual(r["early_vs_late_reduction"], 0.1196, delta=0.0005)
        self.assertEqual(r["early_6_6_4"]["finish"], 36)
        self.assertEqual(r["late_4_6_6"]["finish"], 36)
        self.assertAlmostEqual(r["four_teams"]["exposure"] / 1e6, 1.662, places=3)
        self.assertAlmostEqual(r["pv_extra_cost_lakh"][5], 19.79, delta=0.01)

    def test_present_value_difference_scales_with_price(self):
        a = planning.present_value_difference(3)
        b = planning.present_value_difference(6)
        self.assertGreater(a, 0)
        self.assertAlmostEqual(b, 2 * a)

    def test_stability_report_restores_model(self):
        before = [it["r"] for it in m.items]
        table = m.TABLE
        r = planning.stability_report(trials=2, iters=200)
        self.assertEqual(r["trials"], 2)
        self.assertEqual([it["r"] for it in m.items], before)
        self.assertIs(m.TABLE, table)

    def test_base_model_results_reproduce(self):
        q = m.order_qrin(iters=6000)
        mosca = m.order_mosca()
        reduction = 1.0 - m.expected_debt(q) / m.expected_debt(mosca)
        self.assertAlmostEqual(reduction, 0.5, delta=0.01)


if __name__ == "__main__":
    unittest.main()
