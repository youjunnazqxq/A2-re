"""Compare missing-value handling on the frozen, published five-fold Top-450 XGBoost models.

Prediction-only sensitivity test: the five published formal models remain fixed, and only
the validation-set missing-value handling changes across arms A-H.
"""
import argparse
import gc
import json
import time
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn
import xgboost as xgb
from sklearn.model_selection import StratifiedKFold

from common import PRIVATE, ROOT, save_json, sha256
from database.fields import FIELDS
from modeling.data import SEED, encode, read_wide, split_applications
from modeling.features import (
    apply_target_encoding, engineering, history_path, oof_target_encoding, supplement,
)
from modeling.train import N_FOLDS, XGB_CV, metrics, score_member

GROUP_COLS = ["NAME_CONTRACT_TYPE", "NAME_INCOME_TYPE", "NAME_EDUCATION_TYPE"]

ARMS = {
    "A": ("zero", False),
    "B": ("median", False),
    "C": ("median", True),
    "D": ("native", False),
    "E": ("native", True),
    "F": ("mean_mode", False),
    "G": ("sentinel", False),
    "H": ("group_median", False),
}

PAIRS = (
    "EA", "EB", "EC", "ED", "EF", "EG", "EH",
    "DA", "DB", "CB", "GF", "HF", "GH",
)


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def verified_inputs():
    fit = PRIVATE / "fit"
    wide = PRIVATE / "wide.tsv"
    run = read_json(fit / "validation.json")
    final = run["models"]["history"]
    if (run["selected_history"] != "history_xgb_cv5" or run["winner"] != "history"
            or run["training_mode"] != "full" or run["seed"] != SEED
            or len(final["members"]) != N_FOLDS or final["features"] != 450):
        raise ValueError("Requires the full published five-fold Top-450 XGBoost run")
    params = final["parameters"]
    if params != dict(XGB_CV, device=params["device"], cv_folds=N_FOLDS):
        raise ValueError("The training configuration differs from the saved model")
    required = ["encoding.json", "group_stats.json", "target_encoding.json",
                "validation_scores.csv", "training_keys.csv", *final["members"]]
    checks = {fit / k: run["artifacts"][k] for k in required}
    checks.update({wide: run["wide_sha256"], fit / "split.csv": run["split_sha256"],
                   history_path(wide): run["model_history"]["sha256"],
                   ROOT / "modeling/features.py": run["feature_logic_sha256"]})
    for path, digest in checks.items():
        if sha256(path) != digest:
            raise ValueError(f"Training artifact mismatch: {path.name}")

    data = read_wide(wide)
    split = pd.read_csv(fit / "split.csv")
    if not split.equals(split_applications(data)):
        raise ValueError("Split mismatch")
    train = data.loc[split.split == "train"].copy()
    valid = data.loc[split.split == "validation"].copy()
    if not pd.read_csv(fit / "training_keys.csv").SK_ID_CURR.equals(train.SK_ID_CURR.reset_index(drop=True)):
        raise ValueError("Training population or row order mismatch")
    return run, train, valid


def inputs(data, te, run):
    """Use saved training-only mappings and materialize only selected columns in blocks."""
    fit = PRIVATE / "fit"
    spec = read_json(fit / "encoding.json")
    groups = read_json(fit / "group_stats.json")
    keep = run["models"]["history"]["selected_columns"]
    parts = []
    for i in range(0, len(data), 32000):
        block = data.iloc[i:i+32000]
        extras = engineering(block, supplement(PRIVATE / "history-v2.parquet", block),
                             group_stats=groups, target_encoding=te.loc[block.index])
        if list(extras) != run["v2_columns"]:
            raise ValueError("Feature order mismatch")
        frame = encode(block, spec, "history", native=True, extra=extras)
        parts.append(frame.loc[:, keep].copy())
        del frame, extras
    return pd.concat(parts, ignore_index=True)


def compute_fold_stats(fit: pd.DataFrame, g_fit: pd.Series, missing: list[str],
                       cat_missing: list[str], flag: str):
    num_cols = [k for k in missing if k != flag]
    medians = {k: np.float32(fit[k].median()) for k in num_cols}
    if not np.isfinite(list(medians.values())).all():
        raise ValueError("Undefined training-fold median")

    means = {k: np.float32(fit[k].mean()) for k in num_cols}
    if not np.isfinite(list(means.values())).all():
        raise ValueError("Undefined training-fold mean")

    modes = {}
    for k in cat_missing:
        m = fit[k].mode(dropna=True)
        if m.empty:
            raise ValueError(f"Undefined training-fold mode for {k}")
        modes[k] = m.iloc[0]

    sentinels = {}
    for k in num_cols:
        cmin = float(fit[k].min())
        cmax = float(fit[k].max())
        span = max(cmax - cmin, abs(cmin) * 0.05, 1.0)
        val = np.float32(cmin - span)
        if not np.isfinite(val) or not (val < np.float32(cmin)):
            raise ValueError(f"Sentinel collision for {k}: sentinel={val}, min={cmin}")
        sentinels[k] = val

    grp_medians = fit[num_cols].groupby(g_fit, observed=True).median()
    return {
        "medians": medians,
        "means": means,
        "modes": modes,
        "sentinels": sentinels,
        "grp_medians": grp_medians,
    }


def change(frame: pd.DataFrame, groups: pd.Series, method: str, stats: dict,
           flag: str, keep_flag: bool) -> pd.DataFrame:
    # Holding column positions fixed keeps input alignment identical to the published model.
    out = frame.copy(deep=False)
    if not keep_flag:
        out[flag] = np.float32(0)

    if method == "zero":
        for name in stats["medians"]:
            if frame[name].hasnans:
                out[name] = frame[name].fillna(np.float32(0))
    elif method == "median":
        for name, val in stats["medians"].items():
            if frame[name].hasnans:
                out[name] = frame[name].fillna(val)
    elif method == "mean_mode":
        for name, val in stats["means"].items():
            if frame[name].hasnans:
                out[name] = frame[name].fillna(val)
        for name, val in stats["modes"].items():
            if frame[name].hasnans:
                out[name] = frame[name].fillna(val)
    elif method == "sentinel":
        for name, val in stats["sentinels"].items():
            if frame[name].hasnans:
                out[name] = frame[name].fillna(val)
    elif method == "group_median":
        grp_med = stats["grp_medians"]
        g_vals = groups.to_numpy()
        for name, g_fallback in stats["medians"].items():
            if not frame[name].hasnans:
                continue
            arr = frame[name].to_numpy(copy=True)
            na_mask = np.isnan(arr)
            col_map = grp_med[name]
            mapped = pd.Series(g_vals[na_mask]).map(col_map).to_numpy(dtype=np.float32)
            mapped = np.where(np.isnan(mapped), g_fallback, mapped)
            arr[na_mask] = mapped
            out[name] = pd.Series(arr, index=frame.index, dtype=frame[name].dtype)
    elif method != "native":
        raise ValueError(f"Unknown method: {method}")

    return out


def replay_final(valid, xv, model):
    fit = PRIVATE / "fit"
    saved = pd.read_csv(fit / "validation_scores.csv", float_precision="round_trip")
    if not saved[["SK_ID_CURR", "TARGET"]].equals(valid[["SK_ID_CURR", "TARGET"]].reset_index(drop=True)):
        raise ValueError("Validation population or row order mismatch")
    preds = [score_member(fit / name, xv) for name in model["members"]]
    scores = np.mean(preds, axis=0)
    np.testing.assert_allclose(scores, saved.history.to_numpy(), rtol=0, atol=1e-12)
    if metrics(valid.TARGET.to_numpy(), scores) != model["validation"]:
        raise ValueError("Replayed validation metrics differ from publication")
    print("E verified against published predictions:", model["validation"], flush=True)
    return preds


def paired_intervals(y, scores, draws=1000):
    """Paired, stratified validation bootstrap, conditional on the published ensemble."""
    pos, neg = np.flatnonzero(y), np.flatnonzero(1 - y)
    rng = np.random.default_rng(SEED)
    ranks = {k: np.unique(p, return_inverse=True)[1] for k, p in scores.items()}
    samples = {k: np.empty((draws, 2)) for k in scores}
    for i in range(draws):
        a, b = rng.choice(pos, len(pos)), rng.choice(neg, len(neg))
        for k, r in ranks.items():
            n = int(r.max()) + 1
            p = np.bincount(r[a], minlength=n) / len(a)
            q = np.bincount(r[b], minlength=n) / len(b)
            cq = q.cumsum()
            samples[k][i] = (np.sum(p * (cq - 0.5 * q)), np.max(cq - p.cumsum()))
    return {
        f"{left}-{right}": np.percentile(samples[left] - samples[right], [2.5, 97.5], axis=0).T.tolist()
        for left, right in PAIRS
    }


def experiment(output: Path):
    started = time.perf_counter()
    run, train, valid = verified_inputs()
    model = run["models"]["history"]
    spec = read_json(PRIVATE / "fit/encoding.json")
    names = [item["source"] for item in spec] + list(FIELDS) + run["v2_columns"]
    markers = {"ext_missing", "employment_missing", "application_missing", "building_missing_cnt"}
    flags = {c: names[int(c[1:])] for c in model["selected_columns"] if names[int(c[1:])] in markers}
    if list(flags.values()) != ["application_missing"]:
        raise ValueError(f"Expected exactly application_missing among the selected markers: {flags}")
    flag = next(iter(flags))

    group_train = train[GROUP_COLS].astype(str).agg("|".join, axis=1).reset_index(drop=True)
    group_valid = valid[GROUP_COLS].astype(str).agg("|".join, axis=1).reset_index(drop=True)

    y, yv = train.TARGET.to_numpy(), valid.TARGET.to_numpy()
    folds = list(StratifiedKFold(N_FOLDS, shuffle=True, random_state=SEED).split(train, y))
    xv = inputs(valid, apply_target_encoding(valid, read_json(PRIVATE / "fit/target_encoding.json")), run)
    published = replay_final(valid, xv, model)
    del valid
    xt = inputs(train, oof_target_encoding(train, y, folds), run)
    del train
    gc.collect()

    numeric = list(xt.select_dtypes(include="number").columns)
    categorical = [c for c in xt.columns if c not in numeric]
    missing = [k for k in numeric if xt[k].hasnans or xv[k].hasnans]
    cat_missing = [k for k in categorical if xt[k].hasnans or xv[k].hasnans]
    print(f"{len(numeric)} numeric ({len(missing)} with null), "
          f"{len(categorical)} categorical ({len(cat_missing)} with null: {cat_missing}), "
          f"marker: {flag}", flush=True)

    predictions = {key: [] for key in ARMS}
    predictions["E"] = published
    records = {key: [] for key in ARMS}

    for fold, (ti, _) in enumerate(folds):
        fit = xt.iloc[ti]
        g_fit = group_train.iloc[ti]
        stats = compute_fold_stats(fit, g_fit, missing, cat_missing, flag)
        for key, (method, keep_flag) in ARMS.items():
            if key == "E":
                records[key].append(metrics(yv, published[fold]))
                continue
            # Prediction-only test: perturb only the validation input to each published model.
            view = change(xv, group_valid, method, stats, flag, keep_flag)
            pred = score_member(PRIVATE / "fit" / model["members"][fold], view)
            row = metrics(yv, pred)
            del view
            predictions[key].append(pred)
            records[key].append(row)
            print(f"{time.perf_counter()-started:.1f}s fold={fold+1} {key}", row, flush=True)
            gc.collect()
        del fit, stats

    scores = {key: np.mean(values, axis=0) for key, values in predictions.items()}
    results = {}
    for key, (method, keep) in ARMS.items():
        results[key] = {
            "imputation": method,
            "keep_marker": keep,
            "folds": records[key],
            "validation": metrics(yv, scores[key]),
        }
        print(key, results[key]["validation"], flush=True)

    save_json(output, {
        "mode": "prediction_only",
        "source_run_sha256": sha256(PRIVATE / "fit/validation.json"),
        "wide_sha256": run["wide_sha256"],
        "split_sha256": run["split_sha256"],
        "history_sha256": run["model_history"]["sha256"],
        "seed": SEED,
        "train_n": len(y),
        "validation_n": len(yv),
        "validation_bad": int(yv.sum()),
        "selected_columns": len(xt.columns),
        "numeric": len(numeric),
        "numeric_with_null": len(missing),
        "categorical": len(categorical),
        "categorical_with_null": cat_missing,
        "group_columns": GROUP_COLS,
        "markers": flags,
        "parameters": model["parameters"],
        "E_replay_verified": True,
        "versions": {
            "xgboost": xgb.__version__,
            "numpy": np.__version__,
            "pandas": pd.__version__,
            "sklearn": sklearn.__version__,
        },
        "arms": results,
        "paired_bootstrap_1000_ci95_auc_then_ks": paired_intervals(yv, scores),
    })
    print(f"Saved {output.name} in {time.perf_counter()-started:.1f}s", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    experiment(args.output or Path(__file__).with_name("missing_replay_results.json"))
