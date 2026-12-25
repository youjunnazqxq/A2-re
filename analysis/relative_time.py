"""Supplementary POS experiments. Run from A2-re with python analysis/relative_time.py."""
from pathlib import Path
import json

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, roc_curve
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


ROOT = Path(__file__).resolve().parents[1]
ID = "SK_ID_CURR"
MONTH = "MONTHS_BALANCE"
REPS = 1000
SEED = 2026


def monthly():
    split = pd.read_csv(ROOT / "private/fit/split.csv", index_col=ID).sort_index()
    assert split.index.is_unique and split.split.value_counts().to_dict() == {
        "train": 215257, "validation": 46127, "holdout": 46127}
    pos = pd.read_csv(ROOT / "data/POS_CASH_balance.csv",
                      usecols=[ID, MONTH, "SK_DPD"], dtype={ID: "int32", MONTH: "int16", "SK_DPD": "int32"})
    pos = pos[pos[MONTH].between(-27, -1) & pos[ID].isin(split.index)]
    assert (pos.SK_DPD >= 0).all()
    panel = pos.groupby([ID, MONTH]).SK_DPD.max().unstack().reindex(
        index=split.index, columns=range(-27, 0))
    return split, panel


def features(panel, end):
    hist = panel.loc[:, end-5:end]
    assert hist.shape[1] == 6
    return pd.DataFrame({
        "observed": hist.count(axis=1),
        "late": (hist > 0).sum(axis=1),
        "max_log": np.log1p(hist.max(axis=1).fillna(0)),
        "latest_log": np.log1p(hist[end].fillna(0)),
        "latest_visible": hist[end].notna().astype(int),
        "recent_late": (hist.iloc[:, -3:] > 0).sum(axis=1)
    })


def model():
    return make_pipeline(StandardScaler(), LogisticRegression(C=1.0, max_iter=1000))


def intervals(y, scores):
    # Resample applicants together across predictions. Group ties before counting concordant pairs.
    rng = np.random.default_rng(SEED)
    ranks = [np.unique(s, return_inverse=True)[1] for s in scores]
    def auc(ids, rank):
        p = np.bincount(rank[ids], weights=y[ids], minlength=rank.max()+1)
        n = np.bincount(rank[ids], minlength=len(p)) - p
        return (p * (n.cumsum() - n / 2)).sum() / (p.sum() * n.sum())
    for s, rank in zip(scores, ranks):
        assert np.isclose(auc(np.arange(len(y)), rank), roc_auc_score(y, s))
    vals = []
    while len(vals) < REPS:
        ids = rng.integers(len(y), size=len(y))
        if 0 < y[ids].sum() < len(y):
            vals.append([auc(ids, rank) for rank in ranks])
    return np.array(vals)


def ci(v):
    return np.quantile(v, [.025, .975]).tolist()


def metrics(y, s, draws):
    fpr, tpr, _ = roc_curve(y, s)
    return dict(n=len(y), events=int(y.sum()), auc=float(roc_auc_score(y, s)),
                ks=float(max(tpr-fpr)), ci=ci(draws))


def target_sensitivity(split, panel):
    train, test = split.split.eq("train"), split.split.eq("holdout")
    y = split.loc[test, "TARGET"].to_numpy()
    predictions, counts = [], []
    ends = [-13, -7, -1]
    for end in ends:
        x = features(panel, end)
        fit = model().fit(x[train], split.loc[train, "TARGET"])
        predictions.append(fit.predict_proba(x[test])[:, 1])
        counts.append(int((x.loc[test, "observed"] > 0).sum()))
    samples = intervals(y, predictions)
    rows = [dict(end=end, covered=counts[i], **metrics(y, predictions[i], samples[:, i]))
            for i, end in enumerate(ends)]
    return dict(rows=rows, delta=rows[-1]["auc"]-rows[0]["auc"], ci=ci(samples[:, -1]-samples[:, 0]))


def forward(split, panel):
    # Early training, intermediate monitoring, late assessment. Each applicant is eligible once.
    rows = []
    fit = model()
    for end, group in [(-22, "train"), (-13, "validation"), (-4, "holdout")]:
        future = panel.loc[:, end+1:end+3]
        eligible = split.split.eq(group) & panel[end].eq(0) & future.notna().all(axis=1)
        x = features(panel.loc[eligible], end)
        y = (future.loc[eligible].max(axis=1) > 0).astype(int).to_numpy()
        if group == "train":
            fit.fit(x, y)
            rows.append(dict(end=end, n=len(y), events=int(y.sum())))
        else:
            score = fit.predict_proba(x)[:, 1]
            rows.append(dict(end=end, **metrics(y, score, intervals(y, [score])[:, 0])))
    return rows


if __name__ == "__main__":
    split, panel = monthly()
    out = dict(seed=SEED, replicates=REPS, forward=forward(split, panel),
               target=target_sensitivity(split, panel))
    result = json.dumps(out, indent=2, allow_nan=False)
    Path(__file__).with_suffix(".json").write_text(result + "\n", encoding="utf-8")
    print(result)
