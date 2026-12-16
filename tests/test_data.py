import unittest

import pandas as pd

from analysis.groups import dimensions, summarize
from modeling.data import split_applications
from modeling.train import prefer_model


class ApplicationDataTest(unittest.TestCase):
    def test_using_only_validation_auc_prefers_the_baseline_when_exactly_equal(self):
        self.assertEqual(prefer_model({"history": .79, "baseline": .79}), "baseline")
        self.assertEqual(prefer_model({"history": .790001, "baseline": .79}), "history")

    def test_fixed_stratified_assignment_has_no_overlap_or_import_order_dependency(self):
        applications = pd.DataFrame({"SK_ID_CURR": range(1000, 1100), "TARGET": [0, 1] * 50})
        assignment = split_applications(applications)
        pd.testing.assert_frame_equal(assignment, split_applications(applications.iloc[::-1]))
        self.assertCountEqual(assignment.SK_ID_CURR, applications.SK_ID_CURR)
        self.assertEqual(assignment.groupby("split").size().to_dict(), {"train": 70, "validation": 15, "holdout": 15})
        self.assertEqual(assignment.loc[assignment.split == "train", "TARGET"].sum(), 35)
        self.assertEqual(sorted(assignment.groupby("split").TARGET.sum()), [7, 8, 35])

    def test_group_boundaries_keep_unknown_and_equal_cut_points_in_the_denominator(self):
        population = pd.DataFrame({
            "AMT_INCOME_TOTAL": [100_000, 100_001, 200_000, 300_000, 300_001, None],
            "EXT_SOURCE_2": [.25, .25001, .50, .75, .75001, None],
            "OCCUPATION_TYPE": ["A", "B", "B", "A", "B", None],
            "has_bureau": [1, 1, 1, 0, 0, 0],
            "TARGET": [0, 1, 0, 1, 0, 1],
        })
        labeled = dimensions(population).assign(TARGET=population.TARGET)
        self.assertEqual(labeled.income.tolist(), ["≤10万", "10万–20万", "10万–20万", "20万–30万", ">30万", "未知"])
        self.assertEqual(labeled.external.tolist(), ["≤0.25", "0.25–0.50", "0.25–0.50", "0.50–0.75", ">0.75", "未知"])
        jobs = {r["group"]: r for r in summarize(labeled, "job")}
        self.assertEqual((jobs["未知"]["n"], jobs["未知"]["bad"]), (1, 1))
        self.assertAlmostEqual(jobs["未知"]["lo"], .20654, places=4)
        self.assertEqual(jobs["未知"]["hi"], 1)
