import unittest

from strategy.policy import Classroom, candidates, evaluate


class PolicyTest(unittest.TestCase):
    def test_validation_candidates_keep_ties_together_and_enforce_the_cap(self):
        scores = [.01, .02, .03, .03, .09, .10, .11, .12, .13, .14, .15, .16, .17, .18, .19]
        labels = [0, 0, 0, 1] + [0] * 11
        sweep = candidates(scores, labels, Classroom())
        self.assertEqual([row.passed for row in sweep.rows][:4], [0, 1, 2, 4])
        self.assertEqual((sweep.recommended.passed, sweep.recommended.threshold, sweep.recommended.cost), (2, .02, 12))
        self.assertEqual(sweep.rows[-1].passed, 15)
        self.assertFalse(sweep.rows[-1].feasible)

    def test_equal_cost_prefers_more_approvals_and_cost_only_reprices(self):
        scores = [.01] + [.05] * 11 + [.20] * 3
        labels = [0, 1] + [0] * 13
        sweep = candidates(scores, labels, Classroom())
        self.assertEqual(sweep.recommended.passed, 12)
        self.assertEqual(sweep.recommended.cost, sweep.rows[1].cost)
        at_cut = evaluate(scores, labels, .05, Classroom(pass_bad_cost=20))
        self.assertEqual((at_cut.passed, at_cut.pass_bad, at_cut.reject_good, at_cut.cost), (12, 1, 3, 23))
        self.assertEqual(evaluate(scores, labels, .049, Classroom()).passed, 1)
        self.assertIsNone(evaluate(scores, labels, -1, Classroom()).bad_rate)

    def test_approval_cap_can_require_passing_no_applications(self):
        self.assertEqual(candidates([.01] * 5, [0, 0, 0, 0, 1], Classroom()).recommended.passed, 0)
        with self.assertRaises(ValueError):
            candidates([], [], Classroom())
