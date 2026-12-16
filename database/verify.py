"""Fail closed on reconciliation/feature mismatches; retain only aggregate evidence."""
import csv
import json
from datetime import datetime, timezone
from db import DATA, EVIDENCE, ROOT, ident, query
from fields import FIELDS, expression


def fixture():
    from build import stages
    sql = """
CREATE TEMPORARY TABLE f_bureau(SK_ID_CURR INT,SK_ID_BUREAU INT,DAYS_CREDIT INT);
CREATE TEMPORARY TABLE f_bureau_balance(SK_ID_BUREAU INT,MONTHS_BALANCE INT,STATUS CHAR(1));
CREATE TEMPORARY TABLE f_installments_payments(SK_ID_CURR INT,SK_ID_PREV INT,NUM_INSTALMENT_VERSION INT,
NUM_INSTALMENT_NUMBER INT,DAYS_INSTALMENT INT,AMT_INSTALMENT DECIMAL(40,18),DAYS_ENTRY_PAYMENT INT,AMT_PAYMENT DECIMAL(40,18));
INSERT INTO f_bureau (SK_ID_CURR, SK_ID_BUREAU, DAYS_CREDIT) VALUES (1,11,-500),(1,12,-499);
INSERT INTO f_bureau_balance (SK_ID_BUREAU,MONTHS_BALANCE,STATUS)
WITH RECURSIVE months(n) AS (SELECT 1 UNION ALL SELECT n+1 FROM months WHERE n<12)
SELECT SK_ID_BUREAU,-n,IF(SK_ID_BUREAU=11,'2','X') FROM f_bureau CROSS JOIN months;
INSERT INTO f_installments_payments
(SK_ID_CURR, SK_ID_PREV,NUM_INSTALMENT_VERSION,NUM_INSTALMENT_NUMBER,DAYS_INSTALMENT,AMT_INSTALMENT,DAYS_ENTRY_PAYMENT,AMT_PAYMENT)
VALUES (1,10,1,1,-5,100,-1,40),(1,10,1,1,-5,100,2,60),(1,10,1,2,0,30,0,30);
"""
    for name, _, select in stages():
        if name in ("bureau","bureau_month","periods","installments"):
            select = select.replace("de1_raw_", "f_").replace("de1_w_", "fx_")
            sql += f"CREATE TEMPORARY TABLE fx_{name} AS {select};\n"
    cnt = expression("bureau_account_n", FIELDS["bureau_account_n"])
    sql += f"""
SELECT {cnt},b.bureau_latest_days FROM (SELECT 2 SK_ID_CURR) a LEFT JOIN fx_bureau b USING(SK_ID_CURR);
SELECT b.bureau_account_n,m.bureau_month_account_n,m.bureau_known_account_n,m.bureau_bad_account_n
FROM fx_bureau b JOIN fx_bureau_month m USING(SK_ID_CURR);
SELECT i.inst_due_n,CAST(p.observed_paid AS SIGNED),i.inst_paid_full_n
FROM fx_installments i JOIN fx_periods p USING(SK_ID_CURR);
"""
    return query(sql).splitlines()


def verify(w):
    from build import application_cols
    if w not in ("de1_candidate", "de1_application_v1"):
        raise ValueError("Unsupported table")
    raw = "de1_raw_application_train"
    result = {"contract":"v1", "checked_utc":datetime.now(timezone.utc).isoformat()}
    def scalar(sql):
        return int(query(sql))
    base = result["acceptance"] = {}
    # Count predicates the same way as WHERE: neither FALSE nor NULL qualifies.
    wide_checks = (
        "COUNT(*)",
        "COUNT(DISTINCT SK_ID_CURR)",
        "COUNT(CASE WHEN TARGET IS NULL OR TARGET NOT IN (0,1) THEN 1 END)",
        """COUNT(CASE WHEN
            bureau_bad_account_n>bureau_known_account_n OR bureau_known_account_n>bureau_month_account_n
            OR bureau_month_account_n>bureau_account_n OR has_bureau<>(bureau_account_n>0)
            OR prev_refused_n>prev_decided_n OR prev_decided_n>prev_application_n
            OR inst_paid_full_n>inst_evaluable_n OR inst_evaluable_n>inst_due_n THEN 1 END)""",
        "COUNT(CASE WHEN has_bureau=0 THEN 1 END)",
        "COUNT(CASE WHEN prev_refused_share IS NULL THEN 1 END)",
        "COUNT(CASE WHEN card_latest_utilization IS NULL THEN 1 END)",
    )
    wide_rows, unique_keys, bad_labels, inconsistent_counts, no_bureau, no_refusal_rate, no_utilization = map(
        int, query(f"SELECT {', '.join(wide_checks)} FROM {w}").split()
    )
    base.update(wide_rows=wide_rows, unique_keys=unique_keys)
    base["missing_keys"] = scalar(f"SELECT COUNT(*) FROM {raw} r LEFT JOIN {w} w USING(SK_ID_CURR) WHERE w.SK_ID_CURR IS NULL")
    base["extra_keys"] = scalar(f"SELECT COUNT(*) FROM {w} w LEFT JOIN {raw} r USING(SK_ID_CURR) WHERE r.SK_ID_CURR IS NULL")
    cols = application_cols()
    predicates = []
    for c in cols:
        x = "r."+ident(c)
        if c=="DAYS_EMPLOYED":
            x = f"NULLIF({x},365243)"
        predicates.append(f"(w.{ident(c)} <=> {x})")
    base["changed_base_rows_outside_contract"] = scalar(f"SELECT COUNT(*) FROM {w} w JOIN {raw} r USING(SK_ID_CURR) WHERE NOT ("+" AND ".join(predicates)+")")
    base.update(bad_labels=bad_labels, inconsistent_history_counts=inconsistent_counts)
    sql=(ROOT/"recompute.sql").read_text(encoding="utf-8").replace("__WIDE__",w)
    n, mismatch = map(int,query(sql).split())
    base.update(recomputed_applications=n, recompute_mismatches=mismatch)
    expected = dict(wide_rows=307511,unique_keys=307511,missing_keys=0,extra_keys=0,
         changed_base_rows_outside_contract=0,bad_labels=0,inconsistent_history_counts=0,
         recomputed_applications=64,recompute_mismatches=0)
    if base!=expected:
        raise ValueError(f"Acceptance mismatch: {base}")
    cases = fixture()
    if cases!=["0\tNULL","2\t2\t1\t1","1\t40\t0"]:
        raise ValueError(f"Fixture mismatch: {cases}")
    result["synthetic_cases"] = dict(no_history=cases[0].split(), two_accounts=cases[1].split(), split_payment=cases[2].split())
    quality = result["quality_counts"] = {
        "employment_sentinel_to_null": scalar(f"SELECT COUNT(*) FROM {raw} WHERE DAYS_EMPLOYED=365243"),
        "no_visible_bureau": no_bureau,
        "undefined_refusal_rate": no_refusal_rate,
        "undefined_latest_card_utilization": no_utilization,
    }
    checks = {
        "bureau_origin_excluded": ("de1_raw_bureau","DAYS_CREDIT IS NULL OR DAYS_CREDIT>=0"),
        "bureau_month_excluded": ("de1_raw_bureau_balance","MONTHS_BALANCE IS NULL OR MONTHS_BALANCE>=0"),
        "previous_decision_excluded": ("de1_raw_previous_application","DAYS_DECISION IS NULL OR DAYS_DECISION>=0"),
        "pos_month_excluded": ("de1_raw_pos_cash_balance","MONTHS_BALANCE IS NULL OR MONTHS_BALANCE>=0"),
        "card_month_excluded": ("de1_raw_credit_card_balance","MONTHS_BALANCE IS NULL OR MONTHS_BALANCE>=0"),
        "installment_due_rows_excluded": ("de1_raw_installments_payments","DAYS_INSTALMENT IS NULL OR DAYS_INSTALMENT>=0 OR SK_ID_CURR IS NULL OR SK_ID_PREV IS NULL OR NUM_INSTALMENT_VERSION IS NULL OR NUM_INSTALMENT_NUMBER IS NULL"),
        "due_rows_payment_on_or_after_application": ("de1_raw_installments_payments","DAYS_INSTALMENT<0 AND DAYS_ENTRY_PAYMENT>=0"),
        "multirow_due_periods": ("de1_w_periods","payment_rows>1"),
        "unevaluable_due_periods": ("de1_w_periods","due_amount IS NULL OR unknown_payment=1"),
    }
    by_table = {}
    for key, (table, condition) in checks.items():
        by_table.setdefault(table, []).append((key, condition))
    for table, table_checks in by_table.items():
        counts = ", ".join(f"COUNT(CASE WHEN {condition} THEN 1 END)" for _, condition in table_checks)
        values = map(int, query(f"SELECT {counts} FROM {table}").split())
        quality.update((key, value) for (key, _), value in zip(table_checks, values, strict=True))
    # Sorting this large group set avoids maintaining a temporary row per group.
    duplicates = scalar("""SELECT COUNT(*) FROM (SELECT SQL_BIG_RESULT SK_ID_CURR, SK_ID_PREV, MONTHS_BALANCE
FROM de1_raw_credit_card_balance WHERE MONTHS_BALANCE<0 GROUP BY SK_ID_CURR,SK_ID_PREV,MONTHS_BALANCE HAVING COUNT(*)>1) d""")
    if duplicates:
        raise ValueError(f"Duplicate card-month groups: {duplicates}; index/resolve before weighting")
    quality["duplicate_card_month_groups"]=duplicates
    result["field_count"]=len(cols)+len(FIELDS)
    return result


def publish_evidence(result):
    from build import application_cols
    from import_raw import SOURCES
    EVIDENCE.mkdir(exist_ok=True)
    schema=["-- MySQL 8 | published v1 | structural reference for review"]
    for table in ["de1_raw_"+s.lower() for s in SOURCES]+["de1_application_v1"]:
        schema.append(query(f"SHOW CREATE TABLE {ident(table)}").split("\t",1)[1].replace("\r", "")+";")
    (EVIDENCE/"schema.sql").write_text("\n\n".join(schema)+"\n",encoding="utf-8",newline="\n")
    (EVIDENCE/"validation.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    with (DATA/"HomeCredit_columns_description.csv").open(encoding="cp1252",newline="",errors="replace") as f:
        definitions={r["Row"].strip():r["Description"].strip() for r in csv.DictReader(f) if r["Table"].startswith("application_")}
    def unit(c):
        if c.startswith("DAYS_"): return "相对申请日的天数"
        if c.startswith("AMT_REQ_") or c.startswith("CNT_") or "_CNT_" in c: return "数量"
        if c.startswith("AMT_"): return "原数据金额单位"
        if c.startswith("FLAG_") or c=="TARGET": return "标记"
        if c.startswith("EXT_SOURCE_") or c.endswith(("_AVG","_MEDI","_MODE")) and c not in ("HOUSETYPE_MODE","FONDKAPREMONT_MODE","WALLSMATERIAL_MODE","EMERGENCYSTATE_MODE"): return "原表标准化值"
        return {"OWN_CAR_AGE":"年","HOUR_APPR_PROCESS_START":"小时","REGION_POPULATION_RELATIVE":"原表标准化人口指标"}.get(c,"原表编码或类别")
    lines=["# 申请级宽表 v1｜字段字典","","主表释义据原始列说明；历史字段按本项目 SQL。金额不换汇，原表未指定币种。","",
           "|字段|角色 / 来源|含义与计算|单位|缺失与例外|","|---|---|---|---|---|"]
    for c in application_cols():
        role={"TARGET":"结果标签；不入模","SK_ID_CURR":"关联键；不入模"}.get(c,"申请时主表字段")
        missing={"DAYS_EMPLOYED":"空值或 365243 → NULL","SK_ID_CURR":"必填且唯一","TARGET":"必填，限 0/1"}.get(c,"空字段 → NULL；其余保留原值")
        meaning=definitions[c].replace("|","/").replace("\n"," ")
        building={"APARTMENTS":"公寓","BASEMENTAREA":"地下室面积","YEARS_BEGINEXPLUATATION":"建筑启用年份",
                  "YEARS_BUILD":"建造年份","COMMONAREA":"公共区域面积","ELEVATORS":"电梯",
                  "ENTRANCES":"入口","FLOORSMAX":"最高楼层","FLOORSMIN":"最低楼层",
                  "LANDAREA":"土地面积","LIVINGAPARTMENTS":"居住公寓","LIVINGAREA":"居住面积",
                  "NONLIVINGAPARTMENTS":"非居住单元","NONLIVINGAREA":"非居住面积"}
        stem,_,suffix=c.rpartition("_")
        if stem in building and suffix in ("AVG","MEDI","MODE"):
            stat={"AVG":"均值","MEDI":"中位数","MODE":"众数"}[suffix]
            meaning=f"居住建筑的{building[stem]}指标（{stat}）；使用赛题归一化值，不倒推原始量纲"
        if not meaning: raise ValueError(c)
        lines.append(f"|{c}|application_train：{role}|{meaning}|{unit(c)}|{missing}|")
    for c,(_,rule,u,missing) in FIELDS.items():
        lines.append(f"|{c}|历史汇总|{rule}|{u}|无可用观测：{missing}|")
    (EVIDENCE/"dictionary.md").write_text("\n".join(lines)+"\n",encoding="utf-8")
    a=result["acceptance"]
    q=result["quality_counts"]
    report=f"""# A2-re｜数据工程验收记录

检查时间（UTC）：{result['checked_utc']}。结果表：`de1_application_v1`。

|验收项目|实测|
|---|---:|
|带标签申请行数 / 不同申请键数|{a['wide_rows']:,} / {a['unique_keys']:,}|
|相对申请主表少 / 多的键数|{a['missing_keys']} / {a['extra_keys']}|
|按约定清洗后，主表字段有差异的申请数|{a['changed_base_rows_outside_contract']}|
|全部字段数 / 历史字段数|{result['field_count']} / {len(FIELDS)}|
|关键计数关系不成立的申请数|{a['inconsistent_history_counts']}|
|从原始明细独立复算申请数 / 不一致申请数|{a['recomputed_applications']} / {a['recompute_mismatches']}|

**清洗日志**：主表有 {q['employment_sentinel_to_null']:,} 行的就业日偏移为特殊值 365243，宽表中已转为 NULL，原始表保留。{q['no_visible_bureau']:,} 笔带标签申请没有可见征信账户，仍保留在宽表。信用卡用于特征的账户月重复组为 {q['duplicate_card_month_groups']}。

**时间与缺失检查**：征信、POS、信用卡月表分别排除 {q['bureau_month_excluded']:,}、{q['pos_month_excluded']:,}、{q['card_month_excluded']:,} 行月份不早于申请月或月份未知的记录。全量历史分期中存在 {q['multirow_due_periods']:,} 个多行到期期次；{q['unevaluable_due_periods']:,} 个期次不能可靠判断是否付清，未计入可判断期数。{q['due_rows_payment_on_or_after_application']:,} 条申请前到期的明细，其付款日在申请日或之后；不把这些后来的付款金额计入已付额。

**三个教学案例**（人工构造，运行与正式构建相同的汇总 SQL）：无征信历史 → 账户数 0、最近授信距今天数 NULL；两个账户各 12 条月记录，其中一个多次不良、另一个始终未知 → 月记录覆盖账户数 2、已知状态账户数 1、不良账户数 1；同一期应还 100、申请前付 40、申请后付 60 → 到期 1 期、计入实付 40、确认足额 0 期。

数据快照与每表行数见 [imports.json](imports.json)，完整检查值见 [validation.json](validation.json)。以上是数据工程验收，不包含模型指标。
"""
    (EVIDENCE/"report.md").write_text(report,encoding="utf-8")


if __name__=="__main__":
    publish_evidence(verify("de1_application_v1"))
