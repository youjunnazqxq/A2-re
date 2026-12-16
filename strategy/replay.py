"""Lock both validation thresholds before examining any holdout predictions."""
import hashlib
import json
from dataclasses import asdict
from pathlib import Path

import numpy as np
import pandas as pd

from common import ROOT, save_json, sha256
from modeling.data import MODELS, encode, read_wide, split_applications
from modeling.features import (
    apply_target_encoding,
    engineering,
    history_path,
    supplement,
    without_credit_snapshots,
)
from modeling.train import combine_predictions, metrics, prefer_model, score_member
from strategy.policy import Classroom, candidates, evaluate


def _score_model(model: dict, inputs: pd.DataFrame, fit: Path) -> np.ndarray:
    components = model.get("components")
    if components:
        comp_preds: list[np.ndarray] = []
        weights: list[float] = []
        for comp in components:
            cols = comp.get("selected_columns")
            sub = inputs.loc[:, cols] if cols else inputs
            member_preds = [score_member(fit / path, sub) for path in comp["members"]]
            comp_preds.append(member_preds[0] if len(member_preds) == 1 else np.mean(member_preds, axis=0))
            weights.append(float(comp["weight"]))
        matrix = np.column_stack(comp_preds)
        aggregation = model.get("parameters", {}).get("aggregation", "mean")
        return combine_predictions(matrix, aggregation, weights)
    cols = model.get("selected_columns")
    sub = inputs.loc[:, cols] if cols else inputs
    if sub.shape[1] != model["features"]:
        raise ValueError("Input feature count does not match the saved model")
    members = model.get("members", [])
    predictions = [score_member(fit / path, sub) for path in members]
    return predictions[0] if len(predictions) == 1 else np.mean(predictions, axis=0)


def replay(wide: Path, fit: Path, out: Path) -> tuple[dict, pd.DataFrame]:
    out.mkdir(parents=True, exist_ok=True)
    validation = json.loads((fit / "validation.json").read_text(encoding="utf-8"))
    expected = {"split.csv": validation["split_sha256"], **validation["artifacts"]}
    if sha256(wide) != validation["wide_sha256"] or any(sha256(fit / n) != h for n, h in expected.items()):
        raise ValueError("Wide table or training artifacts differ from the validated run; rerun training")
    history_file = history_path(wide)
    history_manifest = validation.get("model_history")
    if history_manifest and sha256(history_file) != history_manifest["sha256"]:
        raise ValueError("Model history supplement differs from the validated run; rerun training")
    if "feature_logic_sha256" in validation and sha256(ROOT / "modeling/features.py") != validation["feature_logic_sha256"]:
        raise ValueError("Model feature transformations differ from training; rerun training")
    data = read_wide(wide)
    assignment = pd.read_csv(fit / "split.csv")
    if not assignment.equals(split_applications(data)):
        raise ValueError("Saved split is not the fixed partition of this population")
    terms = Classroom()
    pool = validation.get("candidates", {})
    score_columns = set(MODELS) | pool.keys()
    verification = pd.read_csv(fit / "validation_scores.csv", dtype={key: str for key in score_columns})
    for key in score_columns:
        verification[key] = verification[key].map(float)
    validation_keys = assignment.loc[assignment.split == "validation", ["SK_ID_CURR", "TARGET"]].reset_index(drop=True)
    if not verification[["SK_ID_CURR", "TARGET"]].equals(validation_keys):
        raise ValueError("Validation scores must match the fixed validation keys and labels")
    compared = validation["models"]
    if pool:
        for key, model in pool.items():
            if metrics(verification.TARGET.to_numpy(), verification[key].to_numpy()) != model["validation"]:
                raise ValueError(f"Validation score file does not reproduce {key} metrics")
        selected = max((name for name in pool if name != "baseline"),
                       key=lambda name: pool[name]["validation"]["auc"])
        if (selected != validation["selected_history"] or compared["history"] != pool[selected]
                or not verification["history"].equals(verification[selected])):
            raise ValueError("Saved engineering model disagrees with candidate validation AUC")
    locked = {}
    for key in MODELS:
        sweep = candidates(verification[key], verification.TARGET, terms)
        scored = metrics(verification.TARGET.to_numpy(), verification[key].to_numpy())
        if scored != compared[key]["validation"]:
            raise ValueError(f"Validation score file does not reproduce {key} metrics")
        table = pd.DataFrame([row.record() for row in sweep.rows])
        table.to_csv(out / f"{key}_candidates.csv", index=False, lineterminator="\n")
        compared[key].update(threshold=sweep.recommended.threshold, validation_policy=sweep.recommended.record(),
                             all_pass_validation=sweep.rows[-1].record(), candidate_n=len(sweep.rows))
        locked[key] = sweep.recommended.threshold
    winner = prefer_model({key: item["validation"]["auc"] for key, item in compared.items()})
    if validation["winner"] != winner:
        raise ValueError("Saved model selection disagrees with validation AUC")
    decision = {"model": winner, "thresholds": locked, "classroom": asdict(terms), "chosen_on": "validation",
                "wide_sha256": validation["wide_sha256"], "fit_artifacts": expected}
    if history_manifest:
        decision.update(history_sha256=history_manifest["sha256"], selected_history=validation["selected_history"])
    save_json(out / "locked.json", decision)
    decision_hash = sha256(out / "locked.json")

    # Read and score holdout features only after the validation decision is written.
    holdout = data.loc[assignment.split == "holdout"].copy()
    features = json.loads((fit / "encoding.json").read_text(encoding="utf-8"))
    group_stats_path = fit / "group_stats.json"
    group_stats = json.loads(group_stats_path.read_text(encoding="utf-8")) if group_stats_path.is_file() else None
    te_path = fit / "target_encoding.json"
    te_holdout = (apply_target_encoding(holdout, json.loads(te_path.read_text(encoding="utf-8")))
                  if te_path.is_file() else None)
    scores = holdout[["SK_ID_CURR", "TARGET"]].copy()
    for key in MODELS:
        model = compared[key]
        extra = None
        if model.get("fields", "").startswith("v2"):
            extra = engineering(holdout, supplement(history_file, holdout),
                                group_stats=group_stats, target_encoding=te_holdout)
            if list(extra.columns) != validation["v2_columns"]:
                raise ValueError("Model history columns differ from training")
            if model["fields"] == "v2_without_snapshots":
                extra = without_credit_snapshots(extra)
        inputs = encode(holdout, features, key, native=model.get("native", False), extra=extra)
        if not model.get("selected_columns") and inputs.shape[1] != model["features"]:
            raise ValueError(f"Input feature count does not match the saved {key} model")
        scores[key] = _score_model(model, inputs, fit)
        compared[key].update(holdout=metrics(scores.TARGET.to_numpy(), scores[key].to_numpy()),
                             holdout_policy=evaluate(scores[key], scores.TARGET, locked[key], terms).record())
    scores.to_csv(out / "holdout_scores.csv", index=False, lineterminator="\n")
    scores_hash = sha256(out / "holdout_scores.csv")
    release_id = hashlib.sha256(f"{decision_hash}:{scores_hash}".encode()).hexdigest()[:16]
    release = {**validation, "release": release_id, "lock": asdict(terms), "models": compared,
               "decision_sha256": decision_hash, "holdout_sha256": scores_hash}
    for key in MODELS:
        holdout[key] = scores[key]
    save_json(out / "results.json", release)
    return release, holdout
