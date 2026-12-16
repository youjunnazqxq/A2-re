"""Controlled numeric missing-value experiment on the v1 table, separate from publication."""
import argparse
import gc
import time
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
import xgboost as xgb
from sklearn.model_selection import StratifiedKFold

from common import ROOT, save_json, sha256
from database.fields import FIELDS
from modeling.data import OMIT, SEED, read_wide, split_applications
from modeling.train import N_FOLDS, N_JOBS, XGB_CV, metrics

# Keep the original feature order and the same fold-specific seed in all arms.
ARMS = {
    "A": ("zero", False),
    "B": ("median", False),
    "C": ("median", True),
    "D": ("native", False),
    "E": ("native", True),
}


def indicators(data):
    # Same four definitions as modeling.features.engineering, before imputation.
    return pd.DataFrame({
        "ext_missing": data[["EXT_SOURCE_1", "EXT_SOURCE_2", "EXT_SOURCE_3"]].isna().sum(axis=1),
        "employment_missing": data.DAYS_EMPLOYED.isna(),
        "application_missing": data.drop(columns=list(OMIT | FIELDS.keys())).isna().sum(axis=1),
        "building_missing_cnt": data.filter(regex=r"_AVG$").isna().sum(axis=1),
    }, dtype=np.float32)


def load_data(wide):
    data = read_wide(wide)
    split = split_applications(data)
    if len(data.columns) != 139 or not data.SK_ID_CURR.equals(split.SK_ID_CURR):
        raise ValueError("Expected aligned v1 applications")
    counts = {k: [len(v), int(v.TARGET.sum())] for k, v in split.groupby("split")}
    data = data.loc[split.split.isin(["train", "validation"])]
    n_train = counts["train"][0]
    order = np.r_[split.index[split.split == "train"], split.index[split.split == "validation"]]
    data = data.loc[order].reset_index(drop=True)
    x = data.drop(columns=list(OMIT))
    flags = indicators(data)
    numeric = x.select_dtypes(include="number").columns
    cat = x.columns[~x.columns.isin(numeric)]
    x = x.astype({key: "float32" for key in numeric})
    meta = {
        "split_counts_rows_and_positives": counts,
        "numeric": len(numeric), "categorical": len(cat), "indicators": list(flags),
        "training_numeric_columns_with_null": int(x.iloc[:n_train][numeric].isna().any().sum()),
    }
    return x, data.TARGET.to_numpy(), flags, numeric, cat, n_train, meta


def prepare_fold(x, flags, numeric, cat, train, stop, n_train):
    # Only this fold's fit rows can determine category levels or medians.
    frames = [x.iloc[train].copy(), x.iloc[stop].copy(), x.iloc[n_train:].copy()]
    for key in cat:
        levels = sorted(frames[0][key].dropna().unique())
        for frame in frames:
            frame[key] = pd.Categorical(frame[key], categories=levels)
    medians = frames[0][numeric].median()
    if medians.isna().any():
        raise ValueError("Cannot impute an entirely missing training column")
    return frames, medians, [flags.loc[f.index] for f in frames]


def transform(frame, medians, flags, method, add_flags):
    # Never modify the source frame shared by the five arms.
    out = frame.copy(deep=False)
    if method != "native":
        for col, value in medians.items():
            if frame[col].hasnans:
                out[col] = frame[col].fillna(0 if method == "zero" else value)
    if add_flags:
        for col in flags:
            out[col] = flags[col]
    return out


def fit_arm(inputs, y_train, y_stop, seed, device):
    fit, stop, validation = inputs
    model = xgb.XGBClassifier(**XGB_CV, device=device, n_jobs=N_JOBS, random_state=seed)
    model.fit(fit, y_train, eval_set=[(stop, y_stop)], verbose=False)
    # Use only trees through the best iteration, not the patience tail.
    model.get_booster().set_param({"device": "cpu"})
    proba = model.predict_proba(validation, iteration_range=(0, model.best_iteration + 1))[:, 1]
    if not np.isfinite(proba).all():
        raise ValueError("Non-finite validation predictions")
    return proba, int(model.best_iteration + 1)


def paired_intervals(y, scores, draws=1000):
    """Paired, stratified validation bootstrap, conditional on the fitted ensembles."""
    pos, neg = np.flatnonzero(y), np.flatnonzero(1 - y)
    rng = np.random.default_rng(SEED)
    ranks = {k: np.unique(p, return_inverse=True)[1] for k, p in scores.items()}
    samples = {k: np.empty((draws, 2)) for k in scores}
    for i in range(draws):
        a, b = rng.choice(pos, len(pos)), rng.choice(neg, len(neg))
        for k, r in ranks.items():
            # Group score ties before evaluating the empirical ROC.
            n = int(r.max()) + 1
            p = np.bincount(r[a], minlength=n) / len(a)
            q = np.bincount(r[b], minlength=n) / len(b)
            cq = q.cumsum()
            samples[k][i] = (np.sum(p * (cq - 0.5*q)), np.max(cq - p.cumsum()))
    return {left+"-"+right: np.percentile(samples[left] - samples[right], [2.5, 97.5], axis=0).T.tolist()
            for left, right in ("BA", "CB", "DA", "DB", "ED", "EA", "EB", "EC", "CA", "DC")}


def run(wide: Path, output: Path, device: str):
    started = time.perf_counter()
    x, y, flags, numeric, cat, n_train, meta = load_data(wide)
    gc.collect()
    validation_y = y[n_train:]
    scores = {k: np.zeros(len(validation_y)) for k in ARMS}
    results = {k: {"imputation": m, "add_flags": f, "columns": x.shape[1] + f * flags.shape[1],
                   "folds": []} for k, (m, f) in ARMS.items()}
    print(meta, flush=True)
    folds = StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
    for fold, (train, stop) in enumerate(folds.split(x.iloc[:n_train], y[:n_train])):
        frames, medians, masks = prepare_fold(x, flags, numeric, cat, train, stop, n_train)
        for key, (method, add_flags) in ARMS.items():
            inputs = [transform(f, medians, mask, method, add_flags)
                      for f, mask in zip(frames, masks)]
            pred, trees = fit_arm(inputs, y[train], y[stop], SEED + 200 + fold, device)
            scores[key] += pred / N_FOLDS
            row = {"fold": fold + 1, "best_trees": trees, **metrics(validation_y, pred)}
            results[key]["folds"].append(row)
            print(f"{time.perf_counter()-started:.1f}s {key}", row, flush=True)
            del inputs
            gc.collect()
        del frames, masks
    for key, pred in scores.items():
        results[key]["validation"] = metrics(validation_y, pred)
        print(key, results[key]["validation"], flush=True)
    intervals = paired_intervals(validation_y, scores)
    save_json(output, {
        "wide_sha256": sha256(wide), **meta, "seed": SEED, "folds": N_FOLDS,
        "parameters": {**XGB_CV, "device": device, "n_jobs": N_JOBS},
        "versions": {"xgboost": xgb.__version__, "numpy": np.__version__,
                     "pandas": pd.__version__, "sklearn": sklearn.__version__},
        "arms": results, "paired_bootstrap_1000_ci95_auc_then_ks": intervals,
    })
    print(f"Saved {output} in {time.perf_counter()-started:.1f}s", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wide", type=Path, default=ROOT / "database/output/wide.tsv")
    parser.add_argument("--output", type=Path, default=Path(__file__).with_name("missing_results.json"))
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    args = parser.parse_args()
    run(args.wide, args.output, args.device)
