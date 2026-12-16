"""Applicant-level model transformations; the SQL contract v1 stays unchanged."""
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from database.fields import FIELDS
from modeling.data import OMIT
from modeling.history import TABLES

GROUP_SPECS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("ORGANIZATION_TYPE", ("EXT_SOURCE_2", "EXT_SOURCE_3", "AMT_INCOME_TOTAL", "_credit_annuity", "_annuity_income")),
    ("OCCUPATION_TYPE", ("EXT_SOURCE_2", "EXT_SOURCE_3", "AMT_INCOME_TOTAL", "_credit_annuity")),
    ("NAME_EDUCATION_TYPE", ("EXT_SOURCE_2", "AMT_INCOME_TOTAL", "AMT_CREDIT")),
    ("NAME_INCOME_TYPE", ("EXT_SOURCE_2", "AMT_INCOME_TOTAL", "_annuity_income")),
    ("REGION_RATING_CLIENT_W_CITY", ("EXT_SOURCE_2", "AMT_INCOME_TOTAL", "AMT_CREDIT")),
)

TE_SPECS: tuple[str | tuple[str, str], ...] = (
    "ORGANIZATION_TYPE",
    "OCCUPATION_TYPE",
    "NAME_EDUCATION_TYPE",
    "NAME_INCOME_TYPE",
    "NAME_FAMILY_STATUS",
    "NAME_HOUSING_TYPE",
    ("NAME_EDUCATION_TYPE", "OCCUPATION_TYPE"),
    ("NAME_INCOME_TYPE", "ORGANIZATION_TYPE"),
    ("NAME_CONTRACT_TYPE", "NAME_EDUCATION_TYPE"),
)


def _te_name(spec: str | tuple[str, str]) -> str:
    return f"te_{spec.lower()}" if isinstance(spec, str) else f"te_{spec[0].lower()}_{spec[1].lower()}"


def _te_keys(data: pd.DataFrame, spec: str | tuple[str, str]) -> pd.Series:
    if isinstance(spec, str):
        col = pd.Series(data[spec])
        return col.astype("object").where(col.notna(), "__MISSING__").astype(str)
    left, right = spec
    a_col = pd.Series(data[left])
    b_col = pd.Series(data[right])
    a = a_col.astype("object").where(a_col.notna(), "__MISSING__").astype(str)
    b = b_col.astype("object").where(b_col.notna(), "__MISSING__").astype(str)
    return pd.Series(a + "|" + b, index=data.index)


def learn_target_encoding(train: pd.DataFrame, labels: np.ndarray, smoothing: float = 30.0) -> dict[str, object]:
    """Fit smoothed target encoding maps strictly on labeled training rows."""
    prior = float(np.mean(labels))
    maps: dict[str, dict[str, float]] = {}
    for spec in TE_SPECS:
        keys = _te_keys(train, spec).to_numpy()
        frame = pd.DataFrame({"k": keys, "y": labels})
        agg = frame.groupby("k")["y"].agg(["count", "sum"])
        encoded = pd.Series((agg["sum"] + smoothing * prior) / (agg["count"] + smoothing))
        maps[_te_name(spec)] = {str(k): float(v) for k, v in encoded.items()}
    return {"prior": prior, "smoothing": float(smoothing), "maps": maps}


def apply_target_encoding(data: pd.DataFrame, te: dict[str, object]) -> pd.DataFrame:
    prior = float(te["prior"])  # type: ignore[arg-type]
    maps: dict[str, dict[str, float]] = te["maps"]  # type: ignore[assignment]
    out: dict[str, np.ndarray] = {}
    for spec in TE_SPECS:
        name = _te_name(spec)
        mapping = maps.get(name, {})
        out[name] = _te_keys(data, spec).map(mapping).fillna(prior).to_numpy(dtype=np.float32)
    return pd.DataFrame(out, index=data.index)


def oof_target_encoding(train: pd.DataFrame, labels: np.ndarray,
                        folds: list[tuple[np.ndarray, np.ndarray]], smoothing: float = 30.0) -> pd.DataFrame:
    """Compute strictly out-of-fold smoothed target encoding for training rows."""
    prior = float(np.mean(labels))
    out: dict[str, np.ndarray] = {}
    for spec in TE_SPECS:
        name = _te_name(spec)
        keys = _te_keys(train, spec).reset_index(drop=True)
        values = np.full(len(train), prior, dtype=np.float32)
        for train_idx, valid_idx in folds:
            fold_prior = float(np.mean(labels[train_idx]))
            frame = pd.DataFrame({"k": keys.iloc[train_idx].to_numpy(), "y": labels[train_idx]})
            agg = frame.groupby("k")["y"].agg(["count", "sum"])
            encoded = (agg["sum"] + smoothing * fold_prior) / (agg["count"] + smoothing)
            values[valid_idx] = keys.iloc[valid_idx].map(encoded).fillna(fold_prior).to_numpy(dtype=np.float32)
        out[name] = values
    return pd.DataFrame(out, index=train.index)


def history_path(wide: Path) -> Path:
    return wide.with_name("history-v2.parquet")


def supplement(path: Path, data: pd.DataFrame) -> pd.DataFrame:
    """Select by key and enforce exact application identity and ordering."""
    keys = data[["SK_ID_CURR"]]
    with duckdb.connect(config={"threads": 4}) as db:
        db.register("wanted", keys)
        result = db.execute("SELECT h.* FROM read_parquet(?) h JOIN wanted USING (SK_ID_CURR) ORDER BY SK_ID_CURR",
                            [str(path)]).df()
    if not np.array_equal(result.SK_ID_CURR.to_numpy(), keys.SK_ID_CURR.to_numpy()):
        raise ValueError("Model supplement keys must exactly match the requested applications")
    result.index = data.index
    return result.drop(columns=["SK_ID_CURR"])


def ratio(num: pd.Series | pd.DataFrame, denom: pd.Series | pd.DataFrame) -> pd.Series:
    if not isinstance(num, pd.Series) or not isinstance(denom, pd.Series):
        raise ValueError("Model ratios require uniquely named input columns")
    return num / denom.where(denom.gt(0))


def _group_base(data: pd.DataFrame) -> pd.DataFrame:
    base = pd.DataFrame(index=data.index)
    for col in ("EXT_SOURCE_2", "EXT_SOURCE_3", "AMT_INCOME_TOTAL", "AMT_CREDIT"):
        base[col] = data[col].astype(np.float64)
    base["_credit_annuity"] = ratio(data["AMT_CREDIT"], data["AMT_ANNUITY"]).astype(np.float64)
    base["_annuity_income"] = ratio(data["AMT_ANNUITY"], data["AMT_INCOME_TOTAL"]).astype(np.float64)
    return base


def learn_group_stats(train: pd.DataFrame) -> dict[str, dict[str, dict[str, float]]]:
    """Fit unsupervised group means strictly on the training split (zero target usage)."""
    base = _group_base(train)
    stats: dict[str, dict[str, dict[str, float]]] = {}
    for group_col, targets in GROUP_SPECS:
        keys = train[group_col].astype("object").where(train[group_col].notna(), "__MISSING__").astype(str)
        group_map: dict[str, dict[str, float]] = {}
        for target in targets:
            means = base[target].groupby(keys).mean().dropna()
            group_map[target] = {str(k): float(v) for k, v in means.items()}
        stats[group_col] = group_map
    return stats


def apply_group_stats(data: pd.DataFrame, stats: dict[str, dict[str, dict[str, float]]]) -> dict[str, pd.Series]:
    base = _group_base(data)
    out: dict[str, pd.Series] = {}
    for group_col, targets in GROUP_SPECS:
        group_map = stats.get(group_col, {})
        keys = data[group_col].astype("object").where(data[group_col].notna(), "__MISSING__").astype(str)
        g_short = group_col.lower()
        for target in targets:
            mapping = group_map.get(target, {})
            mean_vals = pd.Series(keys.map(lambda v: mapping.get(v, np.nan)), index=data.index, dtype=np.float32)
            t_short = target.lstrip("_").lower()
            out[f"grp_{g_short}_{t_short}_mean"] = mean_vals
            out[f"grp_{g_short}_{t_short}_diff"] = pd.Series(base[target].astype(np.float32) - mean_vals, index=data.index)
    return out


def engineering(data: pd.DataFrame, history: pd.DataFrame,
                group_stats: dict[str, dict[str, dict[str, float]]] | None = None,
                target_encoding: pd.DataFrame | None = None) -> pd.DataFrame:
    if not data.index.equals(history.index):
        raise ValueError("History rows cannot be paired with current applications")
    ext = data[["EXT_SOURCE_1", "EXT_SOURCE_2", "EXT_SOURCE_3"]]
    ext_mean = ext.mean(axis=1)
    ext_min = ext.min(axis=1)
    ext_max = ext.max(axis=1)
    ext_w = pd.Series(0.0, index=data.index, dtype=np.float64)
    ext_w_sum = pd.Series(0.0, index=data.index, dtype=np.float64)
    for col, w in (("EXT_SOURCE_1", 2.0), ("EXT_SOURCE_2", 3.0), ("EXT_SOURCE_3", 4.0)):
        series = pd.Series(ext[col], index=data.index)
        valid = series.notna()
        ext_w = ext_w + series.fillna(0.0) * w
        ext_w_sum = ext_w_sum + valid.astype(np.float64) * w
    ext_weighted = ext_w / ext_w_sum.where(ext_w_sum.gt(0))
    ext_geo = np.exp(np.log(ext.clip(lower=1e-6)).mean(axis=1))

    credit, income, annuity, goods = (data[key] for key in
                                     ("AMT_CREDIT", "AMT_INCOME_TOTAL", "AMT_ANNUITY", "AMT_GOODS_PRICE"))
    credit_annuity = ratio(credit, annuity)
    annuity_income = ratio(annuity, income)
    adults = data.CNT_FAM_MEMBERS - data.CNT_CHILDREN
    inquiry_sum = data.filter(regex=r"^AMT_REQ_CREDIT_BUREAU_").sum(axis=1, min_count=1)
    inquiry_recent = data[["AMT_REQ_CREDIT_BUREAU_HOUR", "AMT_REQ_CREDIT_BUREAU_DAY",
                           "AMT_REQ_CREDIT_BUREAU_WEEK", "AMT_REQ_CREDIT_BUREAU_MON"]].sum(axis=1, min_count=1)
    building_avg = data.filter(regex=r"_AVG$")
    prev_decided = history.previous_approved + history.previous_refused
    prev_refused_per_decided = ratio(history.previous_refused, prev_decided)

    derived: dict[str, pd.Series] = {
        # External score features & interactions
        "ext_mean": ext_mean, "ext_min": ext_min, "ext_max": ext_max,
        "ext_spread": ext.std(axis=1), "ext_range": ext_max - ext_min,
        "ext_missing": ext.isna().sum(axis=1), "ext_weighted": ext_weighted, "ext_geo_mean": ext_geo,
        "ext_product": ext.prod(axis=1, min_count=3),
        "ext_12": ext.EXT_SOURCE_1 * ext.EXT_SOURCE_2,
        "ext_13": ext.EXT_SOURCE_1 * ext.EXT_SOURCE_3,
        "ext_23": ext.EXT_SOURCE_2 * ext.EXT_SOURCE_3,
        "ext_1_minus_2": ext.EXT_SOURCE_1 - ext.EXT_SOURCE_2,
        "ext_1_minus_3": ext.EXT_SOURCE_1 - ext.EXT_SOURCE_3,
        "ext_2_minus_3": ext.EXT_SOURCE_2 - ext.EXT_SOURCE_3,
        "ext_1_div_2": ratio(ext.EXT_SOURCE_1, ext.EXT_SOURCE_2),
        "ext_2_div_3": ratio(ext.EXT_SOURCE_2, ext.EXT_SOURCE_3),
        "ext_1_div_3": ratio(ext.EXT_SOURCE_1, ext.EXT_SOURCE_3),
        "ext_mean_x_term": ext_mean * credit_annuity,
        "ext_mean_div_annuity_inc": ratio(pd.Series(ext_mean, index=data.index), annuity_income + 0.01),
        "ext_2_x_employed": ext.EXT_SOURCE_2 * (-data.DAYS_EMPLOYED),
        "ext_3_x_employed": ext.EXT_SOURCE_3 * (-data.DAYS_EMPLOYED),
        "ext_mean_x_id_pub": ext_mean * (-data.DAYS_ID_PUBLISH),
        # Applicant loan economics & ratios (strictly no CODE_GENDER / DAYS_BIRTH)
        "credit_income": ratio(credit, income), "annuity_income": annuity_income,
        "credit_annuity": credit_annuity, "goods_credit": ratio(goods, credit),
        "annuity_goods": ratio(annuity, goods), "annuity_credit": ratio(annuity, credit),
        "credit_goods_difference": credit - goods,
        "over_credit_ratio": ratio(credit - goods, goods),
        "income_member": ratio(income, data.CNT_FAM_MEMBERS),
        "income_child": ratio(income, data.CNT_CHILDREN + 1),
        "income_adult": ratio(income, adults),
        "credit_member": ratio(credit, data.CNT_FAM_MEMBERS),
        "annuity_member": ratio(annuity, data.CNT_FAM_MEMBERS),
        "children_ratio": ratio(data.CNT_CHILDREN, data.CNT_FAM_MEMBERS),
        "income_minus_12_annuity": income - 12.0 * annuity,
        "employed_phone": ratio(-data.DAYS_EMPLOYED, -data.DAYS_LAST_PHONE_CHANGE),
        "employed_registration": ratio(-data.DAYS_EMPLOYED, -data.DAYS_REGISTRATION),
        "employed_id_publish": ratio(-data.DAYS_EMPLOYED, -data.DAYS_ID_PUBLISH),
        "id_publish_registration": ratio(-data.DAYS_ID_PUBLISH, -data.DAYS_REGISTRATION),
        "phone_id_publish": ratio(-data.DAYS_LAST_PHONE_CHANGE, -data.DAYS_ID_PUBLISH),
        "car_age_employed": ratio(data.OWN_CAR_AGE * 365.0, -data.DAYS_EMPLOYED),
        "employment_missing": data.DAYS_EMPLOYED.isna(),
        "application_missing": data.drop(columns=list(OMIT | FIELDS.keys())).isna().sum(axis=1),
        "doc_sum": data.filter(regex=r"^FLAG_DOCUMENT_").sum(axis=1),
        "contact_sum": data[["FLAG_MOBIL", "FLAG_EMP_PHONE", "FLAG_WORK_PHONE",
                             "FLAG_CONT_MOBILE", "FLAG_PHONE", "FLAG_EMAIL"]].sum(axis=1),
        "region_mismatch_sum": data[["REG_REGION_NOT_LIVE_REGION", "REG_REGION_NOT_WORK_REGION",
                                     "LIVE_REGION_NOT_WORK_REGION", "REG_CITY_NOT_LIVE_CITY",
                                     "REG_CITY_NOT_WORK_CITY", "LIVE_CITY_NOT_WORK_CITY"]].sum(axis=1),
        "building_avg_mean": building_avg.mean(axis=1),
        "building_avg_std": building_avg.std(axis=1),
        "building_missing_cnt": building_avg.isna().sum(axis=1),
        "social_30": ratio(data.DEF_30_CNT_SOCIAL_CIRCLE, data.OBS_30_CNT_SOCIAL_CIRCLE),
        "social_60": ratio(data.DEF_60_CNT_SOCIAL_CIRCLE, data.OBS_60_CNT_SOCIAL_CIRCLE),
        "def_30_minus_60": data.DEF_30_CNT_SOCIAL_CIRCLE - data.DEF_60_CNT_SOCIAL_CIRCLE,
        "inquiry_sum": inquiry_sum,
        "inquiry_recent_share": ratio(inquiry_recent, inquiry_sum),
        # Cross-table & history trend ratios
        "credit_snapshot_total_share": ratio(history.credit_debt_total, history.credit_credit_total),
        "credit_snapshot_active_income": ratio(history.credit_active_debt, income),
        "credit_snapshot_active_debt_share": ratio(history.credit_active_debt, history.credit_active_credit_sum),
        "credit_snapshot_total_debt_plus_current_income": ratio(history.credit_active_debt.fillna(0) + credit, income),
        "credit_snapshot_active_debt_to_current": ratio(history.credit_active_debt, credit),
        "credit_snapshot_total_annuity_income": ratio(history.credit_active_annuity_sum.fillna(0) + annuity, income),
        "credit_snapshot_active_to_closed": ratio(history.credit_active, history.credit_closed + 1),
        "credit_snapshot_recent_debt_trend": (
            history.credit_snapshot_recent_amt_credit_sum_debt_avg - history.credit_snapshot_amt_credit_sum_debt_avg
        ),
        "previous_credit_current": ratio(history.previous_amt_credit_avg, credit),
        "previous_approved_credit_current": ratio(history.previous_approved_credit, credit),
        "previous_refused_credit_current": ratio(history.previous_refused_credit, credit),
        "previous_approved_annuity_current": ratio(history.previous_approved_annuity, annuity),
        "previous_latest_credit_current": ratio(history.previous_latest_credit, credit),
        "previous_term_diff": credit_annuity - history.previous_approved_cnt_payment_avg,
        "previous_refused_per_decided": prev_refused_per_decided,
        "previous_refused_trend_365d": history.previous_recent_refused_share - prev_refused_per_decided,
        "previous_refused_trend_last3": (
            history.previous_last3_refused_share - ratio(history.previous_refused, history.previous_records)
        ),
        "previous_yield_high_trend": history.previous_recent_yield_high_share - history.previous_yield_high_share,
        "installments_due_current": ratio(history.installments_due_avg, annuity),
        "installments_recent_due_current": ratio(history.installments_recent_due_avg, annuity),
        "installments_paid_to_due_total": ratio(history.installments_paid_sum, history.installments_due_sum),
        "installments_late_trend_180d": history.installments_late_share_180d - history.installments_late_share,
        "installments_late_trend_last5": history.installments_last5_late_share - history.installments_late_share,
        "installments_delay_trend_365d": (
            history.installments_recent_last_payment_delay_avg - history.installments_last_payment_delay_avg
        ),
        "installments_days_diff_trend_180d": (
            history.installments_days_diff_avg_180d - history.installments_days_diff_avg
        ),
        "pos_overdue_trend_6m": history.pos_overdue_share_6m - ratio(history.pos_overdue, history.pos_known_dpd),
        "pos_active_per_loans": ratio(history.pos_active_loans, history.pos_loans),
        "pos_completed_per_loans": ratio(history.pos_completed_loans, history.pos_loans),
        "card_balance_income": ratio(history.card_amt_balance_avg, income),
        "card_latest_balance_income": ratio(history.card_latest_balance, income),
        "card_latest_balance_credit": ratio(history.card_latest_balance, credit),
        "card_usage_trend_3m": history.card_recent_3m_usage_avg - history.card_usage_avg,
        "card_usage_trend_6m": history.card_recent_6m_usage_avg - history.card_usage_avg,
        "card_latest_minus_avg_usage": history.card_latest_usage - history.card_usage_avg,
        "card_limit_change": history.card_latest_limit - history.card_first_limit,
        "card_atm_trend_3m": (
            history.card_recent_3m_cnt_drawings_atm_current_avg - history.card_cnt_drawings_atm_current_avg
        ),
        "bureau_months_overdue_trend_6m": (
            history.bureau_months_overdue_share_6m - ratio(history.bureau_months_overdue, history.bureau_months_observed)
        ),
    }
    pairs = {
        "credit": (("cards", "records"), ("consumer", "records"), ("microloan", "records"),
                   ("active", "dated_snapshots"), ("closed", "dated_snapshots"), ("overdue", "dated_snapshots"),
                   ("opened_365d", "records"), ("opened_180d", "records")),
        "bureau_months": (("overdue", "observed"), ("severe", "observed"),
                          ("unknown", "records"), ("closed", "records"), ("rows_12m", "records")),
        "previous": (("refused", "records"), ("approved", "records"), ("canceled", "records"),
                     ("cash", "records"), ("decisions_365d", "records"),
                     ("reject_hc", "records"), ("reject_sco", "records")),
        "pos": (("overdue", "known_dpd"), ("overdue_def", "known_dpd_def"), ("severe", "known_dpd")),
        "card": (("high_usage", "known_usage"), ("overdue", "known_dpd"), ("rows_12m", "records")),
        "installments": (("evaluable", "records"), ("evaluable_365d", "evaluable")),
    }
    for group, fields in pairs.items():
        for numerator, denom in fields:
            derived[f"{group}_{numerator}_per_{denom}"] = ratio(history[f"{group}_{numerator}"],
                                                               history[f"{group}_{denom}"])
    if group_stats is not None:
        derived.update(apply_group_stats(data, group_stats))
    extras = history.copy()
    for group in TABLES:
        column = group + "_records"
        extras[column] = extras[column].fillna(0)
    parts = [extras, pd.DataFrame(derived, index=data.index, dtype=np.float32)]
    if target_encoding is not None:
        if not target_encoding.index.equals(data.index):
            raise ValueError("Target encoding rows cannot be paired with current applications")
        parts.append(target_encoding.astype(np.float32))
    return pd.concat(parts, axis=1).replace([np.inf, -np.inf], np.nan)


def without_credit_snapshots(extras: pd.DataFrame) -> pd.DataFrame:
    """Alternative that never consumes mutable fields from the bureau file."""
    static = {"credit_records", "credit_days_credit_min", "credit_days_credit_max", "credit_days_credit_avg",
              "credit_days_credit_stddev_samp", "credit_days_gap_min", "credit_days_gap_max", "credit_days_gap_avg",
              "credit_cards", "credit_consumer", "credit_microloan", "credit_mortgage", "credit_car_loan",
              "credit_types", "credit_currencies", "credit_opened_90d", "credit_opened_180d",
              "credit_opened_365d", "credit_opened_730d", "credit_last_card", "credit_last_consumer",
              "credit_last_microloan", "credit_latest_is_microloan", "credit_latest_is_card",
              "credit_cards_per_records", "credit_consumer_per_records", "credit_microloan_per_records",
              "credit_opened_365d_per_records", "credit_opened_180d_per_records",
              "credit_income", "credit_annuity", "credit_member", "credit_goods_difference"}
    return extras.loc[:, [k for k in extras.columns if not k.startswith("credit_") or k in static]]
