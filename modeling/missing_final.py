"""Compare numeric imputation on the frozen, published Top-450 XGBoost input."""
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
from modeling.missing_ablation import ARMS, paired_intervals
from modeling.train import N_FOLDS, N_JOBS, PRED_THREADS, XGB_CV, metrics, score_member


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


def change(frame, method, medians, flag, keep_flag):
    # Holding column positions fixed also keeps random column sampling comparable.
    out = frame.copy(deep=False)
    if not keep_flag:
        out[flag] = np.float32(0)
    if method != "native":
        for name, median in medians.items():
            if name != flag and frame[name].hasnans:
                out[name] = frame[name].fillna(0 if method == "zero" else median)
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


def fit_score(train, stop, valid, y_train, y_stop, seed, device):
    clf = xgb.XGBClassifier(**XGB_CV, device=device, random_state=seed, n_jobs=N_JOBS)
    clf.fit(train, y_train, eval_set=[(stop, y_stop)], verbose=False)
    # Match train.score_member: Booster.predict uses the whole serialized booster.
    bst = clf.get_booster()
    bst.set_param({"device": "cpu", "nthread": PRED_THREADS})
    pred = bst.predict(xgb.DMatrix(valid, enable_categorical=True)).astype(np.float64)
    return pred, int(clf.best_iteration + 1), bst.num_boosted_rounds()


def experiment(output: Path, replay_only: bool):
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
    y, yv = train.TARGET.to_numpy(), valid.TARGET.to_numpy()
    folds = list(StratifiedKFold(N_FOLDS, shuffle=True, random_state=SEED).split(train, y))
    xv = inputs(valid, apply_target_encoding(valid, read_json(PRIVATE / "fit/target_encoding.json")), run)
    published = replay_final(valid, xv, model)
    del valid
    xt = inputs(train, oof_target_encoding(train, y, folds), run)
    del train
    gc.collect()
    numeric = xt.select_dtypes(include="number").columns
    missing = [k for k in numeric if xt[k].hasnans or xv[k].hasnans]
    print(f"{len(numeric)} numeric, {len(missing)} with missing values, marker: {flag}", flush=True)
    predictions = {key: [] for key in ARMS}
    predictions["E"] = published
    records = {key: [] for key in ARMS}
    for fold, (ti, vi) in enumerate(folds):
        fit = xt.iloc[ti]
        stop = None if replay_only else xt.iloc[vi]
        medians = {k: fit[k].median() for k in missing}
        if not np.isfinite(list(medians.values())).all():
            raise ValueError("Undefined training-fold median")
        for key, (method, keep_flag) in ARMS.items():
            if key == "E":
                records[key].append(metrics(yv, published[fold]))
                continue
            if replay_only:
                # Sensitivity test: perturb only the input to each published model.
                view = change(xv, method, medians, flag, keep_flag)
                pred = score_member(PRIVATE / "fit" / model["members"][fold], view)
                row = metrics(yv, pred)
                del view
            else:
                views = [change(f, method, medians, flag, keep_flag) for f in (fit, stop, xv)]
                pred, best, total = fit_score(*views, y[ti], y[vi], SEED + 200 + fold,
                                              model["parameters"]["device"])
                row = {"best_trees": best, "scored_trees": total, **metrics(yv, pred)}
                del views
            predictions[key].append(pred)
            records[key].append(row)
            print(f"{time.perf_counter()-started:.1f}s fold={fold+1} {key}", row, flush=True)
            gc.collect()
        del fit, stop
    scores = {key: np.mean(values, axis=0) for key, values in predictions.items()}
    results = {}
    for key, (method, keep) in ARMS.items():
        results[key] = {"imputation": method, "keep_marker": keep, "folds": records[key],
                        "validation": metrics(yv, scores[key])}
        print(key, results[key]["validation"], flush=True)
    save_json(output, {
        "mode": "prediction_only" if replay_only else "retrain_A_to_D",
        "source_run_sha256": sha256(PRIVATE / "fit/validation.json"),
        "wide_sha256": run["wide_sha256"], "split_sha256": run["split_sha256"],
        "history_sha256": run["model_history"]["sha256"],
        "seed": SEED, "train_n": len(y), "validation_n": len(yv), "validation_bad": int(yv.sum()),
        "selected_columns": len(xt.columns), "numeric": len(numeric), "numeric_with_null": len(missing),
        "markers": flags, "parameters": model["parameters"], "E_replay_verified": True,
        "versions": {"xgboost": xgb.__version__, "numpy": np.__version__,
                     "pandas": pd.__version__, "sklearn": sklearn.__version__},
        "arms": results, "paired_bootstrap_1000_ci95_auc_then_ks": paired_intervals(yv, scores),
    })
    print(f"Saved {output.name} in {time.perf_counter()-started:.1f}s", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay-only", action="store_true",
                        help="Apply A-D only at prediction; do not retrain. E is always the saved model.")
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    filename = "missing_replay_results.json" if args.replay_only else "missing_final_results.json"
    experiment(args.output or Path(__file__).with_name(filename), args.replay_only)
