"""Train the baseline and five-fold engineering candidates on the fixed split."""
import argparse
import os
import time
from pathlib import Path
from typing import Any

import lightgbm as lgb
import numpy as np
import pandas as pd
import xgboost as xgb
from scipy.optimize import minimize
from scipy.special import expit, logit
from sklearn.metrics import roc_auc_score, roc_curve
from sklearn.model_selection import StratifiedKFold, train_test_split

from common import PRIVATE, ROOT, save_json, sha256
from modeling.data import MODELS, SEED, encode, learn_encoding, read_wide, split_applications
from modeling.features import (
    apply_target_encoding,
    engineering,
    history_path,
    learn_group_stats,
    learn_target_encoding,
    oof_target_encoding,
    supplement,
)
from modeling.history import build

N_FOLDS = 5
PRUNE_TOP_K = 450
N_JOBS = min(24, os.cpu_count() or 4)
PRED_THREADS = min(16, os.cpu_count() or 4)

BASE: dict[str, Any] = dict(
    n_estimators=1000, learning_rate=.035, num_leaves=31, min_child_samples=70,
    colsample_bytree=.82, reg_lambda=2, random_state=SEED,
)
LGB_FULL_CV: dict[str, Any] = dict(
    n_estimators=1600, learning_rate=.045, num_leaves=35, min_child_samples=100,
    subsample=.85, subsample_freq=1, colsample_bytree=.45, reg_alpha=2.5, reg_lambda=12.0,
    max_bin=255,
)
LGB_PRUNED_CV = dict(LGB_FULL_CV, n_estimators=3000, learning_rate=.02, num_leaves=31,
                     min_child_samples=90, reg_alpha=3.0)
LGB_EXTRA_CV = dict(LGB_FULL_CV, n_estimators=1800, num_leaves=63, min_child_samples=120,
                    reg_alpha=3.0, reg_lambda=15.0, extra_trees=True)
CAT_CV: dict[str, Any] = dict(
    iterations=1400, depth=6, learning_rate=.07, l2_leaf_reg=15, random_strength=1.5,
    border_count=128, subsample=.82, rsm=.35, max_ctr_complexity=1, one_hot_max_size=12,
    loss_function="Logloss", eval_metric="AUC", od_wait=65, use_best_model=True,
    thread_count=N_JOBS, verbose=False, allow_writing_files=False,
)
XGB_CV: dict[str, Any] = dict(
    n_estimators=1600, learning_rate=.04, max_depth=5, min_child_weight=80,
    subsample=.82, colsample_bytree=.45, colsample_bylevel=.75,
    reg_alpha=3.0, reg_lambda=15.0, max_bin=256, tree_method="hist",
    enable_categorical=True, max_cat_to_onehot=4, eval_metric="auc",
    early_stopping_rounds=65,
)


def metrics(labels: np.ndarray, scores: np.ndarray) -> dict[str, float]:
    fpr, tpr, _ = roc_curve(labels, scores)
    return {"auc": float(roc_auc_score(labels, scores)), "ks": float(max(tpr - fpr))}


def prefer_model(validation_auc: dict[str, float]) -> str:
    return max(MODELS, key=validation_auc.__getitem__)


def _xgb_device() -> str:
    try:
        probe_x = np.zeros((8, 2), dtype=np.float32)
        probe_y = np.array([0, 1] * 4, dtype=np.int32)
        xgb.XGBClassifier(n_estimators=1, max_depth=1, tree_method="hist", device="cuda").fit(probe_x, probe_y)
        return "cuda"
    except Exception:
        return "cpu"


def prepare_catboost_frame(frame: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    cat_cols = [c for c in frame.columns if isinstance(frame[c].dtype, pd.CategoricalDtype)]
    if not cat_cols:
        return frame, []
    copy = frame.copy()
    for col in cat_cols:
        copy[col] = copy[col].astype("object").where(copy[col].notna(), "__MISSING__").astype(str)
    return copy, cat_cols


def score_member(path: Path, inputs: pd.DataFrame, threads: int = PRED_THREADS) -> np.ndarray:
    suffix = path.suffix.lower()
    if suffix == ".txt":
        booster = lgb.Booster(model_str=path.read_text(encoding="utf-8"))
        return np.asarray(booster.predict(inputs, num_threads=threads), dtype=np.float64)
    if suffix == ".ubj":
        booster = xgb.Booster()
        booster.load_model(bytearray(path.read_bytes()))
        booster.set_param({"nthread": threads, "device": "cpu"})
        return np.asarray(booster.predict(xgb.DMatrix(inputs, enable_categorical=True)), dtype=np.float64)
    if suffix == ".cbm":
        from catboost import CatBoostClassifier, Pool

        model = CatBoostClassifier()
        model.load_model(blob=path.read_bytes())
        cb_frame, cat_cols = prepare_catboost_frame(inputs)
        pool = Pool(cb_frame, cat_features=cat_cols)
        return np.asarray(model.predict_proba(pool), dtype=np.float64)[:, 1]
    raise ValueError(f"Unsupported model artifact format: {path.name}")


def combine_predictions(matrix: np.ndarray, aggregation: str, weights: list[float] | None = None) -> np.ndarray:
    if aggregation == "mean":
        return np.mean(matrix, axis=1)
    if aggregation == "logit_weighted":
        if not weights:
            raise ValueError("logit_weighted aggregation requires explicit component weights")
        w = np.asarray(weights, dtype=np.float64)
        w = w / w.sum()
        clipped = np.clip(matrix, 1e-6, 1.0 - 1e-6)
        return np.asarray(expit(logit(clipped) @ w), dtype=np.float64)
    raise ValueError(f"Unsupported ensemble aggregation: {aggregation}")


def fit_one(name: str, config: dict[str, Any], patience: int, x_train: pd.DataFrame, x_validation: pd.DataFrame,
            train_labels: pd.Series, validation_labels: pd.Series, destination: Path) -> tuple[dict[str, Any], np.ndarray]:
    model = lgb.LGBMClassifier(**config, n_jobs=N_JOBS, deterministic=True,
                               force_col_wise=True, verbosity=-1, metric="auc")
    started = time.perf_counter()
    model.fit(x_train, train_labels, eval_set=[(x_validation, validation_labels)],
              callbacks=[lgb.early_stopping(patience, first_metric_only=True, verbose=False)])
    seconds = time.perf_counter() - started
    # The native LightGBM path API cannot reliably open some Windows paths.
    path = f"{name}.txt"
    (destination / path).write_text(model.booster_.model_to_string(), encoding="utf-8")
    prediction = score_member(destination / path, x_validation)
    result: dict[str, Any] = {
        "validation": metrics(validation_labels.to_numpy(), prediction),
        "fit_seconds": seconds, "trees": int(model.best_iteration_),
        "features": x_train.shape[1], "parameters": model.get_params(), "members": [path],
    }
    print(f"{name}: validation AUC={result['validation']['auc']:.6f}, KS={result['validation']['ks']:.6f}, "
          f"trees={result['trees']}, fit={seconds:.2f}s", flush=True)
    return result, prediction


def fit_lgb_cv(name: str, config: dict[str, Any], patience: int, x_train: pd.DataFrame, x_validation: pd.DataFrame,
               y_train: np.ndarray, y_validation: np.ndarray, folds: list[tuple[np.ndarray, np.ndarray]],
               destination: Path, seed_offset: int, selected_columns: list[str] | None = None
               ) -> tuple[dict[str, Any], np.ndarray, np.ndarray, np.ndarray]:
    started = time.perf_counter()
    oof = np.zeros(len(y_train), dtype=np.float64)
    val_preds: list[np.ndarray] = []
    gains = np.zeros(x_train.shape[1], dtype=np.float64)
    members: list[str] = []
    trees = 0
    params: dict[str, Any] = {}
    for fold, (ti, vi) in enumerate(folds):
        model = lgb.LGBMClassifier(
            **config, random_state=SEED + seed_offset + fold, n_jobs=N_JOBS,
            deterministic=True, force_col_wise=True, verbosity=-1, metric="auc",
        )
        model.fit(x_train.iloc[ti], y_train[ti], eval_set=[(x_train.iloc[vi], y_train[vi])],
                  callbacks=[lgb.early_stopping(patience, first_metric_only=True, verbose=False)])
        path = f"{name}_f{fold}.txt"
        (destination / path).write_text(model.booster_.model_to_string(), encoding="utf-8")
        members.append(path)
        trees += int(model.best_iteration_)
        gains += np.asarray(model.booster_.feature_importance(importance_type="gain"), dtype=np.float64)
        oof[vi] = score_member(destination / path, x_train.iloc[vi])
        val_preds.append(score_member(destination / path, x_validation))
        if not params:
            params = model.get_params()
    seconds = time.perf_counter() - started
    prediction = np.mean(val_preds, axis=0)
    result: dict[str, Any] = {
        "validation": metrics(y_validation, prediction),
        "oof": metrics(y_train, oof),
        "fit_seconds": seconds, "trees": trees, "features": x_train.shape[1],
        "parameters": {**params, "cv_folds": len(folds)}, "members": members,
        "native": True, "fields": "v2",
    }
    if selected_columns is not None:
        result["selected_columns"] = selected_columns
    print(f"{name}: oof AUC={result['oof']['auc']:.6f}, val AUC={result['validation']['auc']:.6f}, "
          f"KS={result['validation']['ks']:.6f}, trees={trees}, fit={seconds:.2f}s", flush=True)
    return result, oof, prediction, gains


def fit_xgb_cv(name: str, config: dict[str, Any], x_train: pd.DataFrame, x_validation: pd.DataFrame,
               y_train: np.ndarray, y_validation: np.ndarray, folds: list[tuple[np.ndarray, np.ndarray]],
               destination: Path, selected_columns: list[str]
               ) -> tuple[dict[str, Any], np.ndarray, np.ndarray]:
    device = _xgb_device()
    started = time.perf_counter()
    oof = np.zeros(len(y_train), dtype=np.float64)
    val_preds: list[np.ndarray] = []
    members: list[str] = []
    trees = 0
    for fold, (ti, vi) in enumerate(folds):
        model = xgb.XGBClassifier(
            **config, device=device, n_jobs=N_JOBS, random_state=SEED + 200 + fold,
        )
        model.fit(x_train.iloc[ti], y_train[ti], eval_set=[(x_train.iloc[vi], y_train[vi])], verbose=False)
        path = f"{name}_f{fold}.ubj"
        raw = bytes(model.get_booster().save_raw(raw_format="ubj"))
        (destination / path).write_bytes(raw)
        members.append(path)
        trees += int(model.best_iteration) + 1
        oof[vi] = score_member(destination / path, x_train.iloc[vi])
        val_preds.append(score_member(destination / path, x_validation))
    seconds = time.perf_counter() - started
    prediction = np.mean(val_preds, axis=0)
    result: dict[str, Any] = {
        "validation": metrics(y_validation, prediction),
        "oof": metrics(y_train, oof),
        "fit_seconds": seconds, "trees": trees, "features": x_train.shape[1],
        "parameters": {**config, "device": device, "cv_folds": len(folds)},
        "members": members, "native": True, "fields": "v2", "selected_columns": selected_columns,
    }
    print(f"{name} ({device}): oof AUC={result['oof']['auc']:.6f}, val AUC={result['validation']['auc']:.6f}, "
          f"KS={result['validation']['ks']:.6f}, trees={trees}, fit={seconds:.2f}s", flush=True)
    return result, oof, prediction


def fit_catboost_cv(x_train: pd.DataFrame, x_validation: pd.DataFrame, y_train: np.ndarray,
                    y_validation: np.ndarray, folds: list[tuple[np.ndarray, np.ndarray]], destination: Path,
                    selected_columns: list[str]) -> tuple[dict[str, Any], np.ndarray, np.ndarray]:
    from catboost import CatBoostClassifier, Pool

    started = time.perf_counter()
    frame, categories = prepare_catboost_frame(x_train)
    validation, _ = prepare_catboost_frame(x_validation)
    validation_pool = Pool(validation, cat_features=categories)
    oof = np.zeros(len(y_train), dtype=np.float64)
    predictions = []
    members = []
    trees = 0
    for fold, (ti, vi) in enumerate(folds):
        model = CatBoostClassifier(**CAT_CV, random_seed=SEED + 300 + fold)
        held_out = Pool(frame.iloc[vi], y_train[vi], cat_features=categories)
        model.fit(Pool(frame.iloc[ti], y_train[ti], cat_features=categories), eval_set=held_out)
        member = f"history_catboost_cv5_f{fold}.cbm"
        model.save_model(str(destination / member))
        members.append(member)
        tree_count = model.tree_count_
        if not tree_count:
            raise RuntimeError(f"CatBoost fold {fold + 1} produced no trees")
        trees += tree_count
        oof[vi] = model.predict_proba(held_out)[:, 1]
        predictions.append(model.predict_proba(validation_pool)[:, 1])
        print(f"CatBoost: fold {fold + 1}/{len(folds)}, trees={tree_count}", flush=True)
    prediction = np.mean(predictions, axis=0)
    result = {
        "validation": metrics(y_validation, prediction), "oof": metrics(y_train, oof),
        "fit_seconds": time.perf_counter() - started, "trees": trees, "features": frame.shape[1],
        "parameters": {**CAT_CV, "cv_folds": len(folds)}, "members": members,
        "native": True, "fields": "v2", "selected_columns": selected_columns,
    }
    print(f"history_catboost_cv5: val AUC={result['validation']['auc']:.6f}, "
          f"fit={result['fit_seconds']:.2f}s", flush=True)
    return result, oof, prediction


def optimize_logit_weights(oofs: np.ndarray, y_train: np.ndarray) -> list[float]:
    """Optimize simplex weights in log-odds space strictly on training OOF predictions."""
    n = oofs.shape[1]
    oof_l = logit(np.clip(oofs, 1e-6, 1.0 - 1e-6))

    def log_loss_obj(w: np.ndarray) -> float:
        w_norm = w / np.sum(w)
        p = np.clip(expit(oof_l @ w_norm), 1e-7, 1.0 - 1e-7)
        return -float(np.mean(y_train * np.log(p) + (1.0 - y_train) * np.log(1.0 - p)))

    res_ll = minimize(
        log_loss_obj, np.ones(n, dtype=np.float64) / n,
        bounds=[(0.0, 1.0)] * n,
        constraints={"type": "eq", "fun": lambda w: float(np.sum(w) - 1.0)},
    )
    w_ll = np.maximum(res_ll.x, 0.0)
    w_ll = w_ll / np.sum(w_ll)

    def neg_auc(w: np.ndarray) -> float:
        w_pos = np.maximum(w, 0.0)
        total = float(np.sum(w_pos))
        if total <= 0.0:
            return 0.0
        return -float(roc_auc_score(y_train, oof_l @ (w_pos / total)))

    res_auc = minimize(neg_auc, w_ll, method="Nelder-Mead", options={"maxiter": 400, "xatol": 1e-4})
    w_auc = np.maximum(res_auc.x, 0.0)
    w_auc = w_auc / np.sum(w_auc)
    chosen = w_auc if roc_auc_score(y_train, oof_l @ w_auc) >= roc_auc_score(y_train, oof_l @ w_ll) else w_ll
    return [round(float(x), 6) for x in chosen]


def train(wide: Path, destination: Path, sample: bool, extended: bool = False) -> None:
    started = time.perf_counter()
    destination.mkdir(parents=True, exist_ok=True)
    history_file = history_path(wide)
    history_manifest = build(ROOT / "data", history_file)
    data = read_wide(wide)
    split = split_applications(data)
    split_path = destination / "split.csv"
    split.to_csv(split_path, index=False, lineterminator="\n")
    split_stats = {
        name: {"n": len(rows), "bad": int(rows.TARGET.sum())}
        for name, rows in split.groupby("split")
    }
    training = data.loc[split.split == "train"].copy()
    validation = data.loc[split.split == "validation"].copy()
    del data
    if sample:
        selected, _ = train_test_split(np.arange(len(training)), train_size=100_000,
                                       random_state=SEED, stratify=training.TARGET)
        training = training.iloc[np.sort(selected)].copy()
    training[["SK_ID_CURR"]].to_csv(destination / "training_keys.csv", index=False, lineterminator="\n")
    encoding = learn_encoding(training)
    save_json(destination / "encoding.json", encoding)

    y_train = training.TARGET.to_numpy()
    y_validation = validation.TARGET.to_numpy()
    skf = StratifiedKFold(n_splits=N_FOLDS, shuffle=True, random_state=SEED)
    folds = list(skf.split(training, y_train))

    group_stats = learn_group_stats(training)
    save_json(destination / "group_stats.json", group_stats)
    te_model = learn_target_encoding(training, y_train)
    save_json(destination / "target_encoding.json", te_model)
    te_train = oof_target_encoding(training, y_train, folds)
    te_validation = apply_target_encoding(validation, te_model)

    scores = validation[["SK_ID_CURR", "TARGET"]].copy()
    candidates: dict[str, dict[str, Any]] = {}
    predictions: dict[str, np.ndarray] = {}

    def fit_single(name: str, config: dict[str, Any], patience: int, xt: pd.DataFrame, xv: pd.DataFrame,
                   native: bool = False, fields: str = "v1") -> None:
        result, prediction = fit_one(name, config, patience, xt, xv, training.TARGET, validation.TARGET, destination)
        candidates[name] = {**result, "native": native, "fields": fields}
        predictions[name] = prediction

    fit_single("baseline", BASE, 55, encode(training, encoding, "baseline"),
               encode(validation, encoding, "baseline"), fields="application")

    extra_train = engineering(training, supplement(history_file, training),
                              group_stats=group_stats, target_encoding=te_train)
    extra_validation = engineering(validation, supplement(history_file, validation),
                                   group_stats=group_stats, target_encoding=te_validation)

    xt_full = encode(training, encoding, "history", native=True, extra=extra_train)
    xv_full = encode(validation, encoding, "history", native=True, extra=extra_validation)

    # 1. 5-Fold LightGBM GBDT on full v3 feature set (also produces strictly train-side gain importances)
    res_lgb_full, oof_lgb_full, pred_lgb_full, gains = fit_lgb_cv(
        "history_lgb_full_cv5", LGB_FULL_CV, 60, xt_full, xv_full, y_train, y_validation, folds, destination, 0
    )
    candidates["history_lgb_full_cv5"] = res_lgb_full
    predictions["history_lgb_full_cv5"] = pred_lgb_full

    # Train-only gain-based feature pruning to Top K
    top_k = min(PRUNE_TOP_K, xt_full.shape[1])
    keep_idx = np.sort(np.argsort(gains)[::-1][:top_k])
    selected_cols = [str(xt_full.columns[i]) for i in keep_idx]
    kept_share = float(gains[keep_idx].sum() / max(float(gains.sum()), 1e-12))
    print(f"Feature pruning: kept {len(selected_cols)} / {xt_full.shape[1]} features "
          f"(gain share={kept_share:.4f})", flush=True)

    xt_pruned = xt_full.loc[:, selected_cols]
    xv_pruned = xv_full.loc[:, selected_cols]
    del xt_full, xv_full

    # 2. 5-Fold XGBoost Hist on pruned features (depth-wise native categorical)
    res_xgb, oof_xgb, pred_xgb = fit_xgb_cv(
        "history_xgb_cv5", XGB_CV, xt_pruned, xv_pruned, y_train, y_validation, folds, destination, selected_cols
    )
    candidates["history_xgb_cv5"] = res_xgb
    predictions["history_xgb_cv5"] = pred_xgb
    oofs = {"history_lgb_full_cv5": oof_lgb_full, "history_xgb_cv5": oof_xgb}
    if extended:
        for name, config, offset in (
            ("history_lgb_pruned_cv5", LGB_PRUNED_CV, 50),
            ("history_lgb_extratrees_cv5", LGB_EXTRA_CV, 100),
        ):
            candidates[name], oofs[name], predictions[name], _ = fit_lgb_cv(
                name, config, 80, xt_pruned, xv_pruned, y_train, y_validation, folds,
                destination, offset, selected_cols,
            )
        name = "history_catboost_cv5"
        candidates[name], oofs[name], predictions[name] = fit_catboost_cv(
            xt_pruned, xv_pruned, y_train, y_validation, folds, destination, selected_cols,
        )
    del xt_pruned, xv_pruned

    def blend(name: str, members: list[str], aggregation: str) -> None:
        # Learn weights only from out-of-fold training scores; keep the same column order for replay.
        oof_matrix = np.column_stack([oofs[k] for k in members])
        val_matrix = np.column_stack([predictions[k] for k in members])
        weights = (optimize_logit_weights(oof_matrix, y_train) if aggregation == "logit_weighted"
                   else [1.0 / len(members)] * len(members))
        predictions[name] = combine_predictions(val_matrix, aggregation, weights)
        oof_blend = combine_predictions(oof_matrix, aggregation, weights)
        components = [
            {"name": key, "weight": weight, "members": candidates[key]["members"],
             "selected_columns": candidates[key].get("selected_columns")}
            for key, weight in zip(members, weights, strict=True)
        ]
        candidates[name] = {
            "validation": metrics(y_validation, predictions[name]), "oof": metrics(y_train, oof_blend),
            "native": True, "fields": "v2",
            "fit_seconds": sum(candidates[k]["fit_seconds"] for k in members),
            "trees": sum(candidates[k]["trees"] for k in members),
            "features": res_lgb_full["features"],
            "members": [model for comp in components for model in comp["members"]],
            "components": components,
            "parameters": {"aggregation": aggregation, "members": members, "weights": weights},
        }
        print(f"{name}: oof AUC={candidates[name]['oof']['auc']:.6f}, "
              f"val AUC={candidates[name]['validation']['auc']:.6f}, weights={weights}", flush=True)

    blend("history_blend_logit", ["history_lgb_full_cv5", "history_xgb_cv5"], "logit_weighted")
    if extended:
        blend("history_blend_mean", list(oofs), "mean")
        blend("history_blend_logit_5", list(oofs), "logit_weighted")

    selected = max((name for name in candidates if name != "baseline"),
                   key=lambda name: candidates[name]["validation"]["auc"])
    models = {"baseline": candidates["baseline"], "history": candidates[selected]}
    scores["baseline"] = predictions["baseline"]
    scores["history"] = predictions[selected]
    for candidate, prediction in predictions.items():
        if candidate not in MODELS:
            scores[candidate] = prediction
    scores.to_csv(destination / "validation_scores.csv", index=False, lineterminator="\n")
    winner = prefer_model({key: item["validation"]["auc"] for key, item in models.items()})
    artifact_names = list(dict.fromkeys([
        "encoding.json", "group_stats.json", "target_encoding.json",
        "validation_scores.csv", "training_keys.csv",
        *(member for candidate in candidates.values() for member in candidate["members"]),
    ]))
    save_json(destination / "validation.json", {
        "wide_sha256": sha256(wide), "split_sha256": sha256(split_path), "seed": SEED,
        "split": split_stats, "winner": winner, "models": models, "candidates": candidates,
        "selected_history": selected, "model_history": history_manifest,
        "v2_columns": list(extra_train.columns),
        "feature_logic_sha256": sha256(Path(__file__).with_name("features.py")),
        "training_n": len(training),
        "candidate_set": "extended" if extended else "fast",
        "training_bad": int(training.TARGET.sum()), "training_mode": "sample-100000" if sample else "full",
        "artifacts": {name: sha256(destination / name) for name in artifact_names},
        "training_wall_seconds": time.perf_counter() - started,
    })


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wide", type=Path, default=PRIVATE / "wide.tsv")
    parser.add_argument("--destination", type=Path, default=PRIVATE / "fit")
    parser.add_argument("--sample", action="store_true")
    parser.add_argument("--extended", action="store_true", help="train all five engineering models and their blends")
    args = parser.parse_args()
    train(args.wide, args.destination, args.sample, args.extended)
