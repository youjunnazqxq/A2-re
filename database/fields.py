"""v1 history dictionary: join alias, calculation/source, unit and missing rule."""
# A count describes observed events, never an unobserved borrower's actual history.
FIELDS = {
    "bureau_account_n": ("b", "bureau：DAYS_CREDIT<0 的不同征信账户数（原表账户键唯一）", "个", "0"),
    "has_bureau": ("b", "bureau_account_n>0 则为 1，否则为 0", "标记", "0"),
    "bureau_latest_days": ("b", "bureau：最近一笔可见授信距申请的天数，MIN(-DAYS_CREDIT)", "天", "NULL"),
    "bureau_month_account_n": ("m", "bureau_balance 经账户映射：至少有一个申请月之前的月记录的历史账户数", "个", "0"),
    "bureau_known_account_n": ("m", "上述账户中至少一次状态在 0–5 或 C 的账户数；X 和缺失不是已知正常", "个", "0"),
    "bureau_bad_account_n": ("m", "上述账户中至少一次状态为 1–5 的不同账户数；只计观测到的不良，不能反推其余都正常", "个", "0"),
    "prev_application_n": ("p", "previous_application：DAYS_DECISION<0 的历史申请数（历史申请键唯一）", "笔", "0"),
    "prev_refused_n": ("p", "上述申请中状态为 Refused 的笔数", "笔", "0"),
    "prev_decided_n": ("p", "上述申请中 Approved 或 Refused 的笔数；取消、未使用等不计入", "笔", "0"),
    "prev_refused_share": ("p", "prev_refused_n / prev_decided_n，按十进制保留 10 位小数", "比例", "NULL"),
    "pos_loan_n": ("s", "POS_CASH_balance：MONTHS_BALANCE<0 的不同 SK_ID_PREV 数", "笔", "0"),
    "pos_max_dpd": ("s", "上述 POS 记录中最大的已知 SK_DPD；0 表示实际观测到的最大值为零", "天", "NULL"),
    "card_account_n": ("c", "credit_card_balance：MONTHS_BALANCE<0 的不同 SK_ID_PREV 数", "个", "0"),
    "card_latest_utilization": ("c", "信用卡：每笔本次申请最近可见月，在余额已知且额度>0的账户中，余额合计/额度合计；不跨月回填、不截断", "比例", "NULL"),
    "inst_due_n": ("i", "installments_payments：申请日前到期且贷款、计划版本、期次键齐全的不同应还期次数；仅限记录中可识别的应还计划", "期", "0"),
    "inst_evaluable_n": ("i", "上述期次中应还日一致、应还金额一致且为正且无缺失、付款日期可判断且申请前付款金额已知的期数", "期", "0"),
    "inst_paid_full_n": ("i", "上述可判断期次中，申请日前实付合计达到本期应还额的期数；应还额只取一次", "期", "0"),
}


def expression(name, field):
    alias, _, _, missing = field
    if name == "has_bureau":
        return "IF(b.bureau_account_n IS NULL,0,1)"
    if name == "prev_refused_share":
        return "CAST(CAST(p.prev_refused_n AS DECIMAL(24,12)) / NULLIF(p.prev_decided_n,0) AS DECIMAL(18,10))"
    val = f"{alias}.{name}"
    return f"COALESCE({val},0)" if missing == "0" else val
