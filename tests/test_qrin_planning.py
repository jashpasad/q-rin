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
        self.assertEqual(m.static_cohort_first_event_probability(0.5, 0), 0.0)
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

    def test_base_model_results_reproduce(self):
        q = m.order_qrin(iters=6000)
        mosca = m.order_mosca()
        reduction = 1.0 - m.expected_debt(q) / m.expected_debt(mosca)
        self.assertAlmostEqual(reduction, 0.5, delta=0.01)


if __name__ == "__main__":
    unittest.main()
