import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np
import pandas as pd
from sklearn.model_selection import StratifiedKFold

from modeling.train import CAT_CV, fit_catboost_cv
from strategy.replay import _score_model


class ModelReplayTest(unittest.TestCase):
    def test_catboost_folds_replay_pruned_columns_with_unknown_categories(self):
        labels = np.tile([0, 1], 50)
        training = pd.DataFrame({
            "f1": pd.Categorical(["a", "b", None, "b"] * 25),
            "f6": labels + np.random.default_rng(7).normal(size=len(labels)),
        })
        validation = pd.DataFrame({
            "f0": [0, 1, 2, 3],
            "f6": [0.0, 1.0, 0.2, 0.9],
            "f1": pd.Categorical(["a", "b", None, "new"]),
        })
        cols = ["f1", "f6"]
        folds = list(StratifiedKFold(5).split(training, labels))
        with tempfile.TemporaryDirectory() as tmp, patch.dict(CAT_CV, iterations=5, thread_count=1):
            model, oof, expected = fit_catboost_cv(
                training, validation.loc[:, cols], labels, np.array([0, 1, 0, 1]), folds, Path(tmp), cols,
            )
            self.assertTrue(np.all((oof > 0) & (oof < 1)))
            self.assertEqual(len(set(model["members"])), 5)
            np.testing.assert_allclose(_score_model(model, validation, Path(tmp)), expected)
