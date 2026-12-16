"""Build a self-contained local Vue dashboard with compact columnar holdout data."""
from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd

from analysis.groups import DIMENSIONS, dimensions
from common import ROOT
from modeling.data import MODELS

MODEL_NAMES = {"baseline": "申请主表基线", "history": "工程特征版"}

PREFERRED_ORDER: dict[str, list[str]] = {
    "income": ["≤10万", "10万–20万", "20万–30万", ">30万", "未知"],
    "external": ["≤0.25", "0.25–0.50", "0.50–0.75", ">0.75", "未知"],
    "bureau": ["无可见征信账户", "有可见征信账户"],
}


def _ordered_labels(key: str, values: list[str]) -> list[str]:
    unique = set(values)
    preferred = [label for label in PREFERRED_ORDER.get(key, []) if label in unique]
    remaining = sorted(unique - set(preferred))
    return preferred + remaining


def _clean_number(value: int | float | None) -> int | float | None:
    if value is None or pd.isna(value):
        return None
    return int(value) if isinstance(value, int) else float(value)


def build_payload(release: dict, holdout: pd.DataFrame) -> dict:
    """Serialize release metadata and compact L3-safe columnar holdout data."""
    grouped = dimensions(holdout)
    dim_meta: dict[str, dict] = {}
    group_indices: dict[str, list[int]] = {}
    for key, (title, rule) in DIMENSIONS.items():
        raw_vals = [str(v) for v in grouped[key].tolist()]
        labels = _ordered_labels(key, raw_vals)
        lookup = {label: idx for idx, label in enumerate(labels)}
        dim_meta[key] = {"title": title, "rule": rule, "labels": labels}
        group_indices[key] = [lookup[v] for v in raw_vals]

    actual_bits = "".join("1" if int(v) == 1 else "0" for v in holdout["TARGET"].tolist())

    scores = {
        key: [float(v) for v in holdout[key].tolist()]
        for key in MODELS
    }

    bureau_n = [None if pd.isna(v) else int(v) for v in holdout["bureau_account_n"].tolist()]
    refused = [None if pd.isna(v) else round(float(v), 6) for v in holdout["prev_refused_share"].tolist()]
    inst_n = [None if pd.isna(v) else int(v) for v in holdout["inst_due_n"].tolist()]

    return {
        "release": release["release"],
        "winner": release["winner"],
        "terms": release["lock"],
        "mode": release["training_mode"],
        "split": release["split"],
        "dimensions": dim_meta,
        "models": {
            key: {
                "name": MODEL_NAMES[key],
                "threshold": model["threshold"],
                "fit_seconds": model.get("fit_seconds"),
                "trees": model.get("trees"),
                "features": model.get("features"),
                "validation": model.get("validation"),
                "validation_policy": model.get("validation_policy"),
                "all_pass_validation": model.get("all_pass_validation"),
                **model["holdout"],
                "outcome": model["holdout_policy"],
            }
            for key, model in release["models"].items()
        },
        "columns": {
            "n": len(holdout),
            "actual": actual_bits,
            "groups": group_indices,
            "scores": scores,
            "facts": {
                "bureau_account_n": bureau_n,
                "prev_refused_share": refused,
                "inst_due_n": inst_n,
            },
        },
    }


def render(payload: dict, path: Path) -> None:
    """Inject payload JSON into the built single-file Vue bundle and write atomically."""
    template_path = ROOT / "dashboard" / "dist" / "index.html"
    if not template_path.exists():
        raise FileNotFoundError(
            f"Vue single-file template missing at {template_path}. "
            "Run 'npm run build' in A2-re/dashboard/app first."
        )
    html = template_path.read_text(encoding="utf-8")
    token = "<!-- INLINE_DATA -->"
    if token not in html:
        raise ValueError(f"Template {template_path} does not contain placeholder {token!r}")
    encoded = json.dumps(payload, ensure_ascii=False, separators=(",", ":"), allow_nan=False).replace("<", "\\u003c")
    output = html.replace(token, encoded, 1)
    path.parent.mkdir(parents=True, exist_ok=True)
    pending = path.with_suffix(".new")
    pending.write_text(output, encoding="utf-8")
    os.replace(pending, path)
