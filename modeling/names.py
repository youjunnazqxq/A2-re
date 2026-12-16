"""Shared experiment labels for reports and the dependency-free launcher."""

EXPERIMENT_NAMES = {
    "baseline": "申请主表基线（LightGBM）",
    "history_v1": "A2-re v1 历史特征对照",
    "history_without_snapshots": "v3：不用征信金额及状态快照（LightGBM 对照）",
    "history_native": "v2：35 叶，原生类别",
    "history_wide": "v2：54 叶，原生类别",
    "history_one_hot": "v2：31 叶，one-hot，抽样 80%",
    "history_blend": "v2：35 叶与 54 叶等权平均",
    "history_lgb_full_cv5": "v3：5-Fold LightGBM GBDT（全量特征）",
    "history_lgb_pruned_cv5": "v3：5-Fold LightGBM GBDT（Top 450 剪枝）",
    "history_lgb_extratrees_cv5": "v3：5-Fold LightGBM ExtraTrees（Top 450 剪枝）",
    "history_xgb_cv5": "v3：5-Fold XGBoost Hist（Top 450 剪枝）",
    "history_catboost_cv5": "v3：5-Fold CatBoost（Top 450 剪枝）",
    "history_blend_mean": "v3：五模型等权平均融合",
    "history_blend_logit": "v3：LightGBM + XGBoost OOF Log-Odds 加权融合",
    "history_blend_logit_5": "v3：五模型 OOF Log-Odds 加权融合",
}
