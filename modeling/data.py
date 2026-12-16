"""The published SQL table, the fixed split, and the recorded feature encoding."""
import csv
from pathlib import Path
from typing import TypedDict

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

from common import ROOT
from database.fields import FIELDS

SEED = 2026
SIZE = 307_511
MODELS = ("baseline", "history")
OMIT = {"SK_ID_CURR", "TARGET", "CODE_GENDER", "DAYS_BIRTH"}


class Feature(TypedDict):
    source: str
    levels: list[str] | None


def export_wide(path: Path) -> None:
    from database.db import CLIENT
    from database.export_wide import export_tsv

    path.parent.mkdir(parents=True, exist_ok=True)
    export_tsv(path, CLIENT, SIZE)


def read_wide(path: Path) -> pd.DataFrame:
    data = pd.read_csv(path, sep="\t", quoting=csv.QUOTE_NONE, keep_default_na=False,
                       na_values=["NULL"], low_memory=False)
    if len(data) != SIZE or data.SK_ID_CURR.isna().any() or not data.SK_ID_CURR.is_unique or set(data.TARGET) != {0, 1}:
        raise ValueError(f"Expected {SIZE:,} unique labeled applications in contract v1")
    return data.sort_values("SK_ID_CURR", ignore_index=True)


def split_applications(data: pd.DataFrame) -> pd.DataFrame:
    """Return a sorted, keyed assignment and classes, independent of import row order."""
    ordered = pd.DataFrame(data, columns=pd.Index(["SK_ID_CURR", "TARGET"])).sort_values(
        "SK_ID_CURR", ignore_index=True)
    keys = np.arange(len(ordered))
    y = ordered.TARGET.to_numpy()
    train, rest = train_test_split(keys, test_size=.30, stratify=y, random_state=SEED)
    validation, holdout = train_test_split(rest, test_size=.5, stratify=y[rest], random_state=SEED)
    ordered["split"] = ""
    for name, positions in (("train", train), ("validation", validation), ("holdout", holdout)):
        ordered.loc[positions, "split"] = name
    return ordered


def learn_encoding(train: pd.DataFrame) -> list[Feature]:
    with (ROOT / "data/application_train.csv").open(encoding="utf-8-sig", newline="") as stream:
        header = next(csv.reader(stream))
    features: list[Feature] = []
    for source in header:
        if source in OMIT:
            continue
        column = train[source]
        levels = None if pd.api.types.is_numeric_dtype(column) else sorted(column.dropna().unique().tolist())
        features.append({"source": source, "levels": levels})
    return features


def encode(data: pd.DataFrame, features: list[Feature], model: str, native: bool = False,
           extra: pd.DataFrame | None = None) -> pd.DataFrame:
    columns: dict[str, np.ndarray | pd.Categorical] = {}

    def append(values: np.ndarray) -> None:
        columns[f"f{len(columns)}"] = values

    for feature in features:
        values = data[feature["source"]]
        levels = feature["levels"]
        if levels is None:
            append(values.to_numpy(dtype=np.float32))
        elif native:
            columns[f"f{len(columns)}"] = pd.Categorical(values, categories=levels)
        else:
            codes = pd.Categorical(values, categories=levels).codes
            for pos in range(len(levels)):
                append((codes == pos).astype(np.float32))
            append((codes == -1).astype(np.float32))
    if model == "history":
        for field in FIELDS:
            append(data[field].to_numpy(dtype=np.float32))
    if extra is not None:
        if not extra.index.equals(data.index):
            raise ValueError("Model supplement is not aligned to the application rows")
        for field in extra.columns:
            append(extra[field].to_numpy(dtype=np.float32))
    return pd.DataFrame(columns, index=data.index)
