"""Build a versioned modeling supplement from the six A2-re history files."""
import argparse
import json
import os
import time
from pathlib import Path

import duckdb

from common import PRIVATE, ROOT, save_json, sha256

SOURCES = ("application_train", "bureau", "bureau_balance", "previous_application",
           "POS_CASH_balance", "credit_card_balance", "installments_payments")
TABLES = ("credit", "bureau_months", "previous", "pos", "card", "installments")


def stats(columns: str, functions: str = "min max avg", where: str = "", prefix: str = "") -> str:
    scope = f" FILTER (WHERE {where})" if where else ""
    return "".join(f", {fn}({col}){scope} AS {prefix}{col}_{fn}"
                   for col in columns.split() for fn in functions.split())


def summarize(db: duckdb.DuckDBPyConnection, table: str, source: str, fields: str) -> None:
    db.execute(f"""CREATE TEMP TABLE {table} AS
        SELECT SK_ID_CURR, count(*) AS records {fields}
        FROM ({source}) eligible GROUP BY SK_ID_CURR""")


def credit_history(db: duckdb.DuckDBPyConnection) -> None:
    cols = {row[0] for row in db.execute("DESCRIBE bureau").fetchall()}
    day = "DAYS_CREDIT >= -365"
    has_ext = {"DAYS_CREDIT_ENDDATE", "DAYS_ENDDATE_FACT", "AMT_CREDIT_MAX_OVERDUE"} <= cols
    ext_sql = ""
    if has_ext:
        ext_sql = """
            , max(AMT_CREDIT_MAX_OVERDUE) FILTER (WHERE dated) AS snapshot_max_overdue_max
            , avg(AMT_CREDIT_MAX_OVERDUE) FILTER (WHERE dated) AS snapshot_max_overdue_avg
            , sum(AMT_CREDIT_MAX_OVERDUE) FILTER (WHERE dated) AS snapshot_max_overdue_sum
            , count(*) FILTER (WHERE dated AND AMT_CREDIT_MAX_OVERDUE > 0) AS snapshot_max_overdue_cnt
            , min(DAYS_CREDIT_ENDDATE) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active_enddate_min
            , max(DAYS_CREDIT_ENDDATE) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active_enddate_max
            , avg(DAYS_CREDIT_ENDDATE) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active_enddate_avg
            , count(*) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active' AND DAYS_CREDIT_ENDDATE < 0) AS active_past_enddate
            , avg(DAYS_CREDIT_ENDDATE - DAYS_CREDIT) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active_duration_avg
            , max(DAYS_CREDIT_ENDDATE - DAYS_CREDIT) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active_duration_max
            , avg(DAYS_CREDIT_ENDDATE - DAYS_CREDIT) FILTER (WHERE dated) AS duration_avg
            , avg(DAYS_ENDDATE_FACT - DAYS_CREDIT) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Closed' AND DAYS_ENDDATE_FACT < 0) AS closed_actual_duration_avg
            , avg(DAYS_CREDIT_ENDDATE - DAYS_ENDDATE_FACT) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Closed' AND DAYS_ENDDATE_FACT < 0) AS closed_early_diff_avg
            , min(DAYS_CREDIT_ENDDATE - DAYS_ENDDATE_FACT) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Closed' AND DAYS_ENDDATE_FACT < 0) AS closed_early_diff_min
            , max(DAYS_ENDDATE_FACT) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Closed' AND DAYS_ENDDATE_FACT < 0) AS closed_last_enddate_fact
        """
    summarize(db, "credit", """WITH base AS (
              SELECT *,
                DAYS_CREDIT_UPDATE >= DAYS_CREDIT AND DAYS_CREDIT_UPDATE < 0 AS dated,
                DAYS_CREDIT - lag(DAYS_CREDIT) OVER (PARTITION BY SK_ID_CURR ORDER BY DAYS_CREDIT) AS days_gap,
                AMT_CREDIT_SUM - coalesce(AMT_CREDIT_SUM_DEBT, 0) AS credit_remaining
              FROM bureau WHERE DAYS_CREDIT < 0
              ) SELECT * FROM base""",
              stats("DAYS_CREDIT", "min max avg stddev_samp") +
              stats("days_gap", "min max avg") +
              """ , count(*) FILTER (WHERE CREDIT_TYPE = 'Credit card') AS cards
                  , count(*) FILTER (WHERE CREDIT_TYPE = 'Consumer credit') AS consumer
                  , count(*) FILTER (WHERE CREDIT_TYPE = 'Microloan') AS microloan
                  , count(*) FILTER (WHERE CREDIT_TYPE = 'Mortgage') AS mortgage
                  , count(*) FILTER (WHERE CREDIT_TYPE = 'Car loan') AS car_loan
                  , count(DISTINCT CREDIT_TYPE) AS types
                  , count(DISTINCT CREDIT_CURRENCY) AS currencies
                  , count(*) FILTER (WHERE DAYS_CREDIT >= -90) AS opened_90d
                  , count(*) FILTER (WHERE DAYS_CREDIT >= -180) AS opened_180d
                  , count(*) FILTER (WHERE DAYS_CREDIT >= -365) AS opened_365d
                  , count(*) FILTER (WHERE DAYS_CREDIT >= -730) AS opened_730d
                  , max(DAYS_CREDIT) FILTER (WHERE CREDIT_TYPE = 'Credit card') AS last_card
                  , max(DAYS_CREDIT) FILTER (WHERE CREDIT_TYPE = 'Consumer credit') AS last_consumer
                  , max(DAYS_CREDIT) FILTER (WHERE CREDIT_TYPE = 'Microloan') AS last_microloan
                  , arg_max((CREDIT_TYPE = 'Microloan')::INT, DAYS_CREDIT) AS latest_is_microloan
                  , arg_max((CREDIT_TYPE = 'Credit card')::INT, DAYS_CREDIT) AS latest_is_card
                  , count(*) FILTER (WHERE dated) AS dated_snapshots
                  , sum(AMT_CREDIT_SUM) FILTER (WHERE dated AND AMT_CREDIT_SUM > 0
                                               AND AMT_CREDIT_SUM_DEBT IS NOT NULL) AS credit_total
                  , sum(AMT_CREDIT_SUM_DEBT) FILTER (WHERE dated AND AMT_CREDIT_SUM > 0) AS debt_total
                  , max(AMT_CREDIT_SUM_DEBT / nullif(AMT_CREDIT_SUM,0))
                        FILTER (WHERE dated AND AMT_CREDIT_SUM > 0) AS debt_share_max
                  , avg(AMT_CREDIT_SUM_DEBT / nullif(AMT_CREDIT_SUM,0))
                        FILTER (WHERE dated AND AMT_CREDIT_SUM > 0) AS debt_share_avg
                  , count(*) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active
                  , count(*) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Closed') AS closed
                  , count(*) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Bad debt') AS bad_debt
                  , count(*) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Sold') AS sold
                  , sum(AMT_CREDIT_SUM_DEBT)
                        FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active_debt
                  , sum(AMT_CREDIT_SUM)
                        FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active_credit_sum
                  , sum(AMT_CREDIT_SUM_LIMIT)
                        FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active_limit_sum
                  , sum(AMT_CREDIT_SUM_OVERDUE)
                        FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active_overdue_sum
                  , sum(AMT_ANNUITY)
                        FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active_annuity_sum
                  , sum(credit_remaining)
                        FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active' AND AMT_CREDIT_SUM IS NOT NULL) AS active_remaining_sum
                  , avg(AMT_CREDIT_SUM_DEBT / nullif(AMT_CREDIT_SUM, 0))
                        FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active' AND AMT_CREDIT_SUM > 0) AS active_debt_share_avg
                  , max(AMT_CREDIT_SUM_DEBT / nullif(AMT_CREDIT_SUM, 0))
                        FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active' AND AMT_CREDIT_SUM > 0) AS active_debt_share_max
                  , avg(AMT_CREDIT_SUM) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active_credit_avg
                  , max(AMT_CREDIT_SUM) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active_credit_max
                  , avg(AMT_CREDIT_SUM_DEBT) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active_debt_avg
                  , max(AMT_CREDIT_SUM_DEBT) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS active_debt_max
                  , min(DAYS_CREDIT) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS first_active
                  , avg(DAYS_CREDIT) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS avg_active_days
                  , max(DAYS_CREDIT) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active') AS last_active
                  , count(*) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Active' AND DAYS_CREDIT >= -365) AS active_opened_365d
                  , max(DAYS_CREDIT) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Closed') AS last_closed
                  , avg(AMT_CREDIT_SUM) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Closed') AS closed_credit_avg
                  , max(AMT_CREDIT_SUM) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Closed') AS closed_credit_max
                  , sum(AMT_CREDIT_SUM) FILTER (WHERE dated AND CREDIT_ACTIVE = 'Closed') AS closed_credit_sum
                  , count(*) FILTER (WHERE dated AND CREDIT_DAY_OVERDUE > 0) AS overdue
                  , count(*) FILTER (WHERE dated AND AMT_CREDIT_SUM_OVERDUE > 0) AS amt_overdue_cnt
                  , sum(AMT_CREDIT_SUM) FILTER (WHERE dated) AS snapshot_credit_sum_total
                  , sum(AMT_CREDIT_SUM_LIMIT) FILTER (WHERE dated) AS snapshot_limit_total
                  , sum(AMT_CREDIT_SUM_OVERDUE) FILTER (WHERE dated) AS snapshot_overdue_total
                  , sum(AMT_ANNUITY) FILTER (WHERE dated) AS snapshot_annuity_total
                  , sum(CNT_CREDIT_PROLONG) FILTER (WHERE dated) AS snapshot_prolong_total
                  , arg_max(AMT_CREDIT_SUM, DAYS_CREDIT) FILTER (WHERE dated) AS latest_snapshot_credit
                  , arg_max(AMT_CREDIT_SUM_DEBT / nullif(AMT_CREDIT_SUM, 0), DAYS_CREDIT) FILTER (WHERE dated AND AMT_CREDIT_SUM > 0) AS latest_snapshot_debt_share
                  , arg_max((CREDIT_ACTIVE = 'Active')::INT, DAYS_CREDIT) FILTER (WHERE dated) AS latest_snapshot_is_active
              """ + ext_sql +
              stats("DAYS_CREDIT_UPDATE CREDIT_DAY_OVERDUE CNT_CREDIT_PROLONG AMT_CREDIT_SUM AMT_CREDIT_SUM_DEBT "
                    "AMT_CREDIT_SUM_LIMIT AMT_CREDIT_SUM_OVERDUE AMT_ANNUITY",
                    where="dated", prefix="snapshot_") +
              stats("AMT_CREDIT_SUM AMT_CREDIT_SUM_DEBT", "stddev_samp", where="dated", prefix="snapshot_") +
              stats("AMT_CREDIT_SUM AMT_CREDIT_SUM_DEBT CREDIT_DAY_OVERDUE", "max avg",
                    day + " AND dated", "snapshot_recent_"))


def history_tables(db: duckdb.DuckDBPyConnection) -> None:
    credit_history(db)
    db.execute("""CREATE TEMP TABLE bureau_months_raw AS
        SELECT b.SK_ID_CURR, bm.SK_ID_BUREAU, MONTHS_BALANCE, STATUS,
               try_cast(STATUS AS INTEGER) AS arrears
        FROM bureau_balance bm
        JOIN bureau b USING (SK_ID_BUREAU)
        WHERE b.DAYS_CREDIT < 0 AND MONTHS_BALANCE < 0""")
    db.execute("""CREATE TEMP TABLE bureau_acct_agg AS
        SELECT SK_ID_CURR, SK_ID_BUREAU,
               count(*) AS acct_months,
               min(MONTHS_BALANCE) AS acct_first_m,
               max(MONTHS_BALANCE) AS acct_last_m,
               avg((arrears > 0)::INT) AS acct_overdue_share,
               max(arrears) AS acct_max_arrears,
               arg_max(arrears, MONTHS_BALANCE) AS acct_latest_arrears,
               arg_max((STATUS = 'C')::INT, MONTHS_BALANCE) AS acct_latest_closed
        FROM bureau_months_raw
        GROUP BY SK_ID_CURR, SK_ID_BUREAU""")
    db.execute("""CREATE TEMP TABLE bureau_months AS
        SELECT m.*,
               a.acct_months_avg, a.acct_months_max, a.acct_months_min,
               a.acct_ever_overdue_share, a.acct_latest_overdue_share,
               a.acct_overdue_share_avg, a.acct_overdue_share_max,
               a.acct_latest_closed_share, a.acct_closed_recent_12m
        FROM (
          SELECT SK_ID_CURR, count(*) AS records
          """ + stats("MONTHS_BALANCE arrears") + """
            , count(DISTINCT SK_ID_BUREAU) AS accounts
            , count(arrears) AS observed
            , count(*) FILTER (WHERE STATUS = 'X') AS unknown
            , count(*) FILTER (WHERE STATUS = 'C') AS closed
            , count(*) FILTER (WHERE arrears > 0) AS overdue
            , count(*) FILTER (WHERE arrears >= 2) AS severe
            , max(MONTHS_BALANCE) FILTER (WHERE arrears > 0) AS last_overdue
            , max(MONTHS_BALANCE) FILTER (WHERE arrears >= 2) AS last_severe
            , sum((arrears > 0)::INT / (1.0 - MONTHS_BALANCE / 12.0)) AS decayed_overdue_score
            , sum(coalesce(arrears, 0) / (1.0 - MONTHS_BALANCE / 12.0)) AS decayed_arrears_score
          """ + "".join(f""", count(*) FILTER (WHERE MONTHS_BALANCE >= -{months}) AS rows_{months}m
                    , avg((arrears > 0)::INT)
                           FILTER (WHERE MONTHS_BALANCE >= -{months}) AS overdue_share_{months}m
                    , avg((arrears >= 2)::INT)
                           FILTER (WHERE MONTHS_BALANCE >= -{months}) AS severe_share_{months}m
                    , max(arrears) FILTER (WHERE MONTHS_BALANCE >= -{months}) AS max_arrears_{months}m
                    """ for months in (3, 6, 12)) + """
          FROM bureau_months_raw GROUP BY SK_ID_CURR
        ) m
        LEFT JOIN (
          SELECT SK_ID_CURR,
                 avg(acct_months) AS acct_months_avg,
                 max(acct_months) AS acct_months_max,
                 min(acct_months) AS acct_months_min,
                 avg((acct_max_arrears > 0)::INT) AS acct_ever_overdue_share,
                 avg((acct_latest_arrears > 0)::INT) AS acct_latest_overdue_share,
                 avg(acct_overdue_share) AS acct_overdue_share_avg,
                 max(acct_overdue_share) AS acct_overdue_share_max,
                 avg(acct_latest_closed) AS acct_latest_closed_share,
                 count(*) FILTER (WHERE acct_latest_closed = 1 AND acct_last_m >= -12) AS acct_closed_recent_12m
          FROM bureau_acct_agg GROUP BY SK_ID_CURR
        ) a USING (SK_ID_CURR)""")

    summarize(db, "previous", """SELECT *,
            AMT_APPLICATION / nullif(AMT_CREDIT,0) AS requested_credit,
            AMT_APPLICATION - AMT_CREDIT AS app_credit_diff,
            AMT_DOWN_PAYMENT / nullif(AMT_GOODS_PRICE,0) AS down_share,
            (AMT_ANNUITY * CNT_PAYMENT) / nullif(AMT_CREDIT,0) AS payable_share,
            CASE WHEN AMT_CREDIT > 0 AND CNT_PAYMENT > 0
                 THEN ((AMT_ANNUITY * CNT_PAYMENT) / AMT_CREDIT - 1.0) / CNT_PAYMENT END AS implied_rate,
            AMT_CREDIT / nullif(AMT_ANNUITY, 0) AS prev_credit_annuity,
            DAYS_DECISION - lag(DAYS_DECISION) OVER (PARTITION BY SK_ID_CURR ORDER BY DAYS_DECISION) AS decision_gap,
            row_number() OVER (PARTITION BY SK_ID_CURR ORDER BY DAYS_DECISION DESC, SK_ID_PREV DESC) AS rn_desc
        FROM previous_application WHERE DAYS_DECISION < 0""",
        stats("DAYS_DECISION AMT_CREDIT AMT_APPLICATION AMT_ANNUITY AMT_DOWN_PAYMENT AMT_GOODS_PRICE "
              "CNT_PAYMENT RATE_DOWN_PAYMENT requested_credit app_credit_diff down_share payable_share "
              "implied_rate prev_credit_annuity") +
        stats("AMT_CREDIT AMT_ANNUITY CNT_PAYMENT requested_credit payable_share implied_rate", "stddev_samp") +
        stats("decision_gap", "min max avg") +
        stats("AMT_CREDIT AMT_ANNUITY requested_credit payable_share implied_rate", "max avg", "DAYS_DECISION >= -365", "recent_") +
        """ , count(*) FILTER (WHERE DAYS_DECISION >= -90) AS decisions_90d
            , count(*) FILTER (WHERE DAYS_DECISION >= -180) AS decisions_180d
            , count(*) FILTER (WHERE DAYS_DECISION >= -365) AS decisions_365d
            , count(*) FILTER (WHERE DAYS_DECISION >= -730) AS decisions_730d
            , count(*) FILTER (WHERE NAME_CONTRACT_STATUS = 'Approved') AS approved
            , count(*) FILTER (WHERE NAME_CONTRACT_STATUS = 'Refused') AS refused
            , count(*) FILTER (WHERE NAME_CONTRACT_STATUS = 'Canceled') AS canceled
            , count(*) FILTER (WHERE NAME_CONTRACT_STATUS = 'Unused offer') AS unused_offer
            , count(*) FILTER (WHERE NAME_CONTRACT_TYPE = 'Consumer loans') AS consumer
            , count(*) FILTER (WHERE NAME_CONTRACT_TYPE = 'Cash loans') AS cash
            , count(*) FILTER (WHERE NAME_CONTRACT_TYPE = 'Revolving loans') AS revolving
            , count(DISTINCT NAME_CONTRACT_TYPE) AS types
            , count(*) FILTER (WHERE NAME_YIELD_GROUP = 'high') AS yield_high
            , count(*) FILTER (WHERE NAME_YIELD_GROUP = 'middle') AS yield_middle
            , count(*) FILTER (WHERE NAME_YIELD_GROUP IN ('low_normal', 'low_action')) AS yield_low
            , avg((NAME_YIELD_GROUP = 'high')::INT) FILTER (WHERE NAME_YIELD_GROUP != 'XNA') AS yield_high_share
            , avg((NAME_YIELD_GROUP IN ('low_normal', 'low_action'))::INT) FILTER (WHERE NAME_YIELD_GROUP != 'XNA') AS yield_low_share
            , avg((NAME_YIELD_GROUP = 'high')::INT) FILTER (WHERE DAYS_DECISION >= -365 AND NAME_YIELD_GROUP != 'XNA') AS recent_yield_high_share
            , count(*) FILTER (WHERE CODE_REJECT_REASON = 'HC') AS reject_hc
            , count(*) FILTER (WHERE CODE_REJECT_REASON = 'LIMIT') AS reject_limit
            , count(*) FILTER (WHERE CODE_REJECT_REASON IN ('SCO', 'SCOFR')) AS reject_sco
            , count(*) FILTER (WHERE CODE_REJECT_REASON = 'VERIF') AS reject_verif
            , avg((NAME_PRODUCT_TYPE = 'walk-in')::INT) FILTER (WHERE NAME_PRODUCT_TYPE != 'XNA') AS walkin_share
            , count(*) FILTER (WHERE NAME_PRODUCT_TYPE = 'walk-in') AS walkin_cnt
            , count(*) FILTER (WHERE NAME_PRODUCT_TYPE = 'x-sell') AS xsell_cnt
            , avg(NFLAG_INSURED_ON_APPROVAL) AS insured_share
            , avg(HOUR_APPR_PROCESS_START) AS hour_avg
            , avg(SELLERPLACE_AREA) FILTER (WHERE SELLERPLACE_AREA >= 0) AS seller_area_avg
            , max(DAYS_DECISION) FILTER (WHERE NAME_CONTRACT_STATUS = 'Refused') AS last_refusal
            , max(DAYS_DECISION) FILTER (WHERE NAME_CONTRACT_STATUS = 'Approved') AS last_approved
            , count(*) FILTER (WHERE NAME_CONTRACT_STATUS = 'Refused' AND DAYS_DECISION >= -90) AS refused_90d
            , count(*) FILTER (WHERE NAME_CONTRACT_STATUS = 'Refused' AND DAYS_DECISION >= -365) AS refused_365d
            , count(*) FILTER (WHERE NAME_CONTRACT_STATUS = 'Approved' AND DAYS_DECISION >= -365) AS approved_365d
            , avg(AMT_CREDIT) FILTER (WHERE NAME_CONTRACT_STATUS = 'Approved') AS approved_credit
            , max(AMT_CREDIT) FILTER (WHERE NAME_CONTRACT_STATUS = 'Approved') AS approved_credit_max
            , sum(AMT_CREDIT) FILTER (WHERE NAME_CONTRACT_STATUS = 'Approved') AS approved_credit_sum
            , avg(AMT_CREDIT) FILTER (WHERE NAME_CONTRACT_STATUS = 'Refused') AS refused_credit
            , avg(AMT_APPLICATION) FILTER (WHERE NAME_CONTRACT_STATUS = 'Refused') AS refused_application_avg
            , avg(requested_credit) FILTER (WHERE NAME_CONTRACT_STATUS = 'Refused') AS refused_requested_ratio
            , avg(AMT_ANNUITY) FILTER (WHERE NAME_CONTRACT_STATUS = 'Approved') AS approved_annuity
            , max(AMT_ANNUITY) FILTER (WHERE NAME_CONTRACT_STATUS = 'Approved') AS approved_annuity_max
            , avg(CNT_PAYMENT) FILTER (WHERE NAME_CONTRACT_STATUS = 'Approved') AS approved_cnt_payment_avg
            , avg(CNT_PAYMENT) FILTER (WHERE NAME_CONTRACT_STATUS = 'Refused') AS refused_cnt_payment_avg
            , avg(down_share) FILTER (WHERE NAME_CONTRACT_STATUS = 'Approved') AS approved_down_share
            , avg(payable_share) FILTER (WHERE NAME_CONTRACT_STATUS = 'Approved') AS approved_payable_share
            , avg(implied_rate) FILTER (WHERE NAME_CONTRACT_STATUS = 'Approved') AS approved_implied_rate
            , avg((NAME_CONTRACT_STATUS = 'Refused')::INT) FILTER (
                WHERE DAYS_DECISION >= -365 AND NAME_CONTRACT_STATUS IN ('Approved','Refused')) AS recent_refused_share
            , avg((NAME_CONTRACT_STATUS = 'Refused')::INT) FILTER (WHERE rn_desc <= 3) AS last3_refused_share
            , avg((NAME_CONTRACT_STATUS = 'Refused')::INT) FILTER (WHERE rn_desc <= 5) AS last5_refused_share
            , avg((NAME_CONTRACT_STATUS = 'Approved')::INT) FILTER (WHERE rn_desc <= 3) AS last3_approved_share
            , avg((NAME_CONTRACT_STATUS = 'Canceled')::INT) FILTER (WHERE rn_desc <= 3) AS last3_canceled_share
            , avg(AMT_CREDIT) FILTER (WHERE rn_desc <= 3) AS last3_credit_avg
            , avg(implied_rate) FILTER (WHERE rn_desc <= 3) AS last3_implied_rate_avg
            , max((NAME_CONTRACT_STATUS = 'Refused')::INT) FILTER (WHERE rn_desc = 1) AS latest_is_refused
            , max((NAME_CONTRACT_STATUS = 'Approved')::INT) FILTER (WHERE rn_desc = 1) AS latest_is_approved
            , max((NAME_YIELD_GROUP = 'high')::INT) FILTER (WHERE rn_desc = 1) AS latest_is_yield_high
            , max(AMT_CREDIT) FILTER (WHERE rn_desc = 1) AS latest_credit
            , max(AMT_ANNUITY) FILTER (WHERE rn_desc = 1) AS latest_annuity
            , max(CNT_PAYMENT) FILTER (WHERE rn_desc = 1) AS latest_cnt_payment
            , max(requested_credit) FILTER (WHERE rn_desc = 1) AS latest_requested_credit
            , max(implied_rate) FILTER (WHERE rn_desc = 1) AS latest_implied_rate
            , sum((NAME_CONTRACT_STATUS = 'Refused')::INT * exp(DAYS_DECISION / 365.0)) /
                nullif(sum((NAME_CONTRACT_STATUS IN ('Approved','Refused'))::INT * exp(DAYS_DECISION / 365.0)), 0) AS decayed_refused_share
        """)

    db.execute("""CREATE TEMP TABLE pos_raw AS
        SELECT *,
               CASE WHEN CNT_INSTALMENT > 0 THEN CNT_INSTALMENT_FUTURE / CNT_INSTALMENT END AS future_ratio
        FROM POS_CASH_balance WHERE MONTHS_BALANCE < 0""")
    db.execute("""CREATE TEMP TABLE pos_loan_agg AS
        SELECT SK_ID_CURR, SK_ID_PREV,
               count(*) AS loan_months,
               max(MONTHS_BALANCE) AS loan_last_m,
               arg_max(NAME_CONTRACT_STATUS, MONTHS_BALANCE) AS loan_last_status,
               arg_max(CNT_INSTALMENT_FUTURE, MONTHS_BALANCE) AS loan_last_future,
               arg_max(CNT_INSTALMENT, MONTHS_BALANCE) AS loan_last_total,
               arg_max(future_ratio, MONTHS_BALANCE) AS loan_last_future_ratio,
               max(SK_DPD) AS loan_max_dpd,
               max(SK_DPD_DEF) AS loan_max_dpd_def,
               avg((SK_DPD > 0)::INT) AS loan_overdue_share,
               avg((SK_DPD_DEF > 0)::INT) AS loan_overdue_def_share
        FROM pos_raw GROUP BY SK_ID_CURR, SK_ID_PREV""")
    db.execute("""CREATE TEMP TABLE pos AS
        SELECT p.*,
               l.active_loans, l.completed_loans, l.active_future_sum, l.active_future_max,
               l.active_future_ratio_avg, l.loan_overdue_share_max, l.loan_overdue_share_avg,
               l.loan_any_overdue_share, l.loan_any_overdue_def_share,
               l.latest_loan_overdue_share, l.latest_loan_future_ratio, l.latest_loan_is_active
        FROM (
          SELECT SK_ID_CURR, count(*) AS records
          """ + stats("MONTHS_BALANCE SK_DPD SK_DPD_DEF CNT_INSTALMENT CNT_INSTALMENT_FUTURE future_ratio") +
          stats("SK_DPD SK_DPD_DEF", "sum stddev_samp") +
          stats("SK_DPD SK_DPD_DEF CNT_INSTALMENT_FUTURE", "max avg", "MONTHS_BALANCE >= -12", "recent_") +
          stats("SK_DPD SK_DPD_DEF", "max avg", "MONTHS_BALANCE >= -6", "recent_6m_") + """
            , count(DISTINCT SK_ID_PREV) AS loans
            , count(SK_DPD) AS known_dpd
            , count(SK_DPD_DEF) AS known_dpd_def
            , count(*) FILTER (WHERE SK_DPD > 0) AS overdue
            , count(*) FILTER (WHERE SK_DPD_DEF > 0) AS overdue_def
            , count(*) FILTER (WHERE SK_DPD >= 30) AS severe
            , max(MONTHS_BALANCE) FILTER (WHERE SK_DPD > 0) AS last_overdue
            , max(MONTHS_BALANCE) FILTER (WHERE SK_DPD_DEF > 0) AS last_overdue_def
            , count(*) FILTER (WHERE NAME_CONTRACT_STATUS = 'Completed') AS completed
            , sum((SK_DPD > 0)::INT / (1.0 - MONTHS_BALANCE / 12.0)) AS decayed_overdue_score
            , sum((SK_DPD_DEF > 0)::INT / (1.0 - MONTHS_BALANCE / 12.0)) AS decayed_overdue_def_score
          """ + "".join(f""", avg((SK_DPD > 0)::INT) FILTER (WHERE MONTHS_BALANCE >= -{months}) AS overdue_share_{months}m
                           , avg((SK_DPD_DEF > 0)::INT) FILTER (WHERE MONTHS_BALANCE >= -{months}) AS overdue_def_share_{months}m
                        """ for months in (3, 6, 12)) + """
          FROM pos_raw GROUP BY SK_ID_CURR
        ) p
        LEFT JOIN (
          SELECT SK_ID_CURR,
                 count(*) FILTER (WHERE loan_last_status = 'Active') AS active_loans,
                 count(*) FILTER (WHERE loan_last_status = 'Completed') AS completed_loans,
                 sum(loan_last_future) FILTER (WHERE loan_last_status = 'Active') AS active_future_sum,
                 max(loan_last_future) FILTER (WHERE loan_last_status = 'Active') AS active_future_max,
                 avg(loan_last_future_ratio) FILTER (WHERE loan_last_status = 'Active') AS active_future_ratio_avg,
                 max(loan_overdue_share) AS loan_overdue_share_max,
                 avg(loan_overdue_share) AS loan_overdue_share_avg,
                 avg((loan_max_dpd > 0)::INT) AS loan_any_overdue_share,
                 avg((loan_max_dpd_def > 0)::INT) AS loan_any_overdue_def_share,
                 arg_max(loan_overdue_share, loan_last_m) AS latest_loan_overdue_share,
                 arg_max(loan_last_future_ratio, loan_last_m) AS latest_loan_future_ratio,
                 arg_max((loan_last_status = 'Active')::INT, loan_last_m) AS latest_loan_is_active
          FROM pos_loan_agg GROUP BY SK_ID_CURR
        ) l USING (SK_ID_CURR)""")

    summarize(db, "card", """SELECT *,
          CASE WHEN AMT_CREDIT_LIMIT_ACTUAL > 0 THEN AMT_BALANCE / AMT_CREDIT_LIMIT_ACTUAL END AS usage,
          CASE WHEN AMT_INST_MIN_REGULARITY > 0 THEN AMT_PAYMENT_CURRENT / AMT_INST_MIN_REGULARITY END AS paid_min,
          CASE WHEN AMT_DRAWINGS_CURRENT > 0 THEN AMT_DRAWINGS_ATM_CURRENT / AMT_DRAWINGS_CURRENT END AS atm_share,
          CASE WHEN CNT_DRAWINGS_CURRENT > 0 THEN CNT_DRAWINGS_ATM_CURRENT / CNT_DRAWINGS_CURRENT END AS atm_cnt_share,
          CASE WHEN AMT_DRAWINGS_CURRENT > 0 THEN AMT_DRAWINGS_POS_CURRENT / AMT_DRAWINGS_CURRENT END AS pos_draw_share,
          CASE WHEN AMT_TOTAL_RECEIVABLE > 0 THEN AMT_RECEIVABLE_PRINCIPAL / AMT_TOTAL_RECEIVABLE END AS principal_share,
          CASE WHEN AMT_BALANCE > 0 THEN AMT_PAYMENT_TOTAL_CURRENT / AMT_BALANCE END AS pay_to_balance,
          CASE WHEN AMT_CREDIT_LIMIT_ACTUAL > 0 THEN AMT_INST_MIN_REGULARITY / AMT_CREDIT_LIMIT_ACTUAL END AS min_pay_to_limit
        FROM credit_card_balance WHERE MONTHS_BALANCE < 0""",
        stats("MONTHS_BALANCE SK_DPD SK_DPD_DEF AMT_BALANCE AMT_CREDIT_LIMIT_ACTUAL AMT_DRAWINGS_CURRENT "
              "AMT_DRAWINGS_ATM_CURRENT AMT_DRAWINGS_POS_CURRENT AMT_PAYMENT_CURRENT AMT_PAYMENT_TOTAL_CURRENT "
              "AMT_TOTAL_RECEIVABLE AMT_INST_MIN_REGULARITY CNT_DRAWINGS_CURRENT CNT_DRAWINGS_ATM_CURRENT "
              "CNT_DRAWINGS_POS_CURRENT CNT_INSTALMENT_MATURE_CUM "
              "usage paid_min atm_share atm_cnt_share pos_draw_share principal_share pay_to_balance min_pay_to_limit") +
        stats("AMT_BALANCE AMT_DRAWINGS_CURRENT AMT_DRAWINGS_ATM_CURRENT CNT_DRAWINGS_ATM_CURRENT CNT_DRAWINGS_CURRENT",
              "sum") +
        stats("usage AMT_BALANCE AMT_DRAWINGS_ATM_CURRENT CNT_DRAWINGS_ATM_CURRENT", "stddev_samp") +
        stats("SK_DPD SK_DPD_DEF AMT_BALANCE AMT_DRAWINGS_ATM_CURRENT CNT_DRAWINGS_ATM_CURRENT usage paid_min",
              "max avg", "MONTHS_BALANCE >= -12", "recent_") +
        stats("AMT_BALANCE AMT_DRAWINGS_ATM_CURRENT CNT_DRAWINGS_ATM_CURRENT usage paid_min",
              "max avg", "MONTHS_BALANCE >= -6", "recent_6m_") +
        stats("AMT_BALANCE AMT_DRAWINGS_ATM_CURRENT CNT_DRAWINGS_ATM_CURRENT usage paid_min",
              "max avg", "MONTHS_BALANCE >= -3", "recent_3m_") +
        """ , count(DISTINCT SK_ID_PREV) AS accounts
            , count(usage) AS known_usage
            , count(SK_DPD) AS known_dpd
            , count(*) FILTER (WHERE SK_DPD > 0) AS overdue
            , count(*) FILTER (WHERE SK_DPD_DEF > 0) AS overdue_def
            , count(*) FILTER (WHERE usage >= .95) AS high_usage
            , count(*) FILTER (WHERE AMT_BALANCE <= 0) AS zero_balance_cnt
            , avg((AMT_BALANCE <= 0)::INT) AS zero_balance_share
            , count(*) FILTER (WHERE MONTHS_BALANCE >= -12) AS rows_12m
            , max(MONTHS_BALANCE) FILTER (WHERE usage >= .95) AS last_high_usage
            , arg_max(AMT_BALANCE, MONTHS_BALANCE) AS latest_balance
            , arg_max(AMT_CREDIT_LIMIT_ACTUAL, MONTHS_BALANCE) AS latest_limit
            , arg_min(AMT_CREDIT_LIMIT_ACTUAL, MONTHS_BALANCE) AS first_limit
            , arg_max(usage, MONTHS_BALANCE) AS latest_usage
            , arg_max(paid_min, MONTHS_BALANCE) AS latest_paid_min
            , arg_max(SK_DPD, MONTHS_BALANCE) AS latest_dpd
            , arg_max(AMT_DRAWINGS_ATM_CURRENT, MONTHS_BALANCE) AS latest_atm_draw
            , arg_max(CNT_DRAWINGS_ATM_CURRENT, MONTHS_BALANCE) AS latest_atm_cnt
            , arg_max(CNT_INSTALMENT_MATURE_CUM, MONTHS_BALANCE) AS latest_mature_cum
        """)
    installment_history(db)


def installment_history(db: duckdb.DuckDBPyConnection) -> None:
    db.execute("""CREATE TEMP TABLE inst_periods AS
        WITH periods AS (
          SELECT SK_ID_CURR, SK_ID_PREV, NUM_INSTALMENT_VERSION AS plan,
                 count(*) AS payment_rows,
                 CASE WHEN min(DAYS_INSTALMENT)=max(DAYS_INSTALMENT) THEN min(DAYS_INSTALMENT) END AS due_day,
                 CASE WHEN count(AMT_INSTALMENT)=count(*) AND min(AMT_INSTALMENT)=max(AMT_INSTALMENT)
                                AND min(AMT_INSTALMENT)>0 THEN min(AMT_INSTALMENT::DECIMAL(24,8)) END AS due,
                 sum(CASE WHEN DAYS_ENTRY_PAYMENT<0 THEN coalesce(AMT_PAYMENT::DECIMAL(24,8),0) ELSE 0 END) AS paid,
                 sum(CASE WHEN DAYS_ENTRY_PAYMENT<0 AND DAYS_ENTRY_PAYMENT<=DAYS_INSTALMENT
                          THEN coalesce(AMT_PAYMENT::DECIMAL(24,8),0) ELSE 0 END) AS paid_on_time,
                 max(DAYS_ENTRY_PAYMENT) FILTER (WHERE DAYS_ENTRY_PAYMENT < 0) AS last_paid,
                 min(DAYS_ENTRY_PAYMENT) FILTER (WHERE DAYS_ENTRY_PAYMENT < 0) AS first_paid,
                 bool_or(DAYS_ENTRY_PAYMENT IS NULL OR (DAYS_ENTRY_PAYMENT<0 AND AMT_PAYMENT IS NULL)) AS unknown
          FROM installments_payments
          WHERE DAYS_INSTALMENT<0 AND SK_ID_CURR IS NOT NULL AND SK_ID_PREV IS NOT NULL
            AND NUM_INSTALMENT_VERSION IS NOT NULL AND NUM_INSTALMENT_NUMBER IS NOT NULL
          GROUP BY SK_ID_CURR, SK_ID_PREV, NUM_INSTALMENT_VERSION, NUM_INSTALMENT_NUMBER
        ),
        cleaned AS (
          SELECT SK_ID_CURR, SK_ID_PREV, plan, payment_rows,
              CASE WHEN due_day IS NOT NULL AND due IS NOT NULL AND NOT unknown THEN due_day END AS due_day,
              CASE WHEN due_day IS NOT NULL AND due IS NOT NULL AND NOT unknown THEN due::DOUBLE END AS due,
              CASE WHEN due_day IS NOT NULL AND due IS NOT NULL AND NOT unknown THEN paid::DOUBLE END AS paid,
              CASE WHEN due_day IS NOT NULL AND due IS NOT NULL AND NOT unknown THEN (paid / due)::DOUBLE END AS pay_share,
              CASE WHEN due_day IS NOT NULL AND due IS NOT NULL AND NOT unknown THEN (paid - due)::DOUBLE END AS pay_diff,
              CASE WHEN due_day IS NOT NULL AND due IS NOT NULL AND NOT unknown THEN (paid < due) END AS unpaid,
              CASE WHEN due_day IS NOT NULL AND due IS NOT NULL AND NOT unknown THEN (paid_on_time < due) END AS late,
              CASE WHEN due_day IS NOT NULL AND due IS NOT NULL AND NOT unknown AND last_paid IS NOT NULL
                   THEN greatest(last_paid - due_day,0)::DOUBLE END AS last_payment_delay,
              CASE WHEN due_day IS NOT NULL AND due IS NOT NULL AND NOT unknown AND last_paid IS NOT NULL
                   THEN greatest(due_day - last_paid,0)::DOUBLE END AS paid_early,
              CASE WHEN due_day IS NOT NULL AND due IS NOT NULL AND NOT unknown AND last_paid IS NOT NULL
                   THEN (last_paid - due_day)::DOUBLE END AS days_diff,
              CASE WHEN due_day IS NOT NULL AND due IS NOT NULL AND NOT unknown AND first_paid IS NOT NULL
                   THEN (last_paid - first_paid)::DOUBLE END AS payment_span
          FROM periods
        )
        SELECT *,
               row_number() OVER (PARTITION BY SK_ID_CURR ORDER BY coalesce(due_day, -1e9) DESC, SK_ID_PREV DESC) AS rn_desc
        FROM cleaned""")
    db.execute("""CREATE TEMP TABLE inst_loan_agg AS
        SELECT SK_ID_CURR, SK_ID_PREV,
               count(due) AS loan_evaluable,
               max(due_day) AS loan_last_due,
               avg(late::INT) AS loan_late_share,
               avg(unpaid::INT) AS loan_unpaid_share,
               max(last_payment_delay) AS loan_max_delay,
               avg(days_diff) AS loan_days_diff_avg,
               sum(pay_diff) AS loan_pay_diff_sum,
               avg(pay_share) AS loan_pay_share_avg
        FROM inst_periods WHERE due IS NOT NULL
        GROUP BY SK_ID_CURR, SK_ID_PREV""")
    db.execute("""CREATE TEMP TABLE installments AS
        SELECT i.*,
               l.loan_late_share_max, l.loan_late_share_avg, l.loan_any_late_share,
               l.loan_unpaid_share_max, l.loan_any_unpaid_share,
               l.loan_pay_diff_min, l.loan_days_diff_max,
               l.latest_loan_late_share, l.latest_loan_unpaid_share,
               l.latest_loan_days_diff_avg, l.latest_loan_max_delay, l.latest_loan_pay_diff_sum
        FROM (
          SELECT SK_ID_CURR, count(*) AS records
          """ + stats("due_day due paid pay_share pay_diff last_payment_delay paid_early days_diff plan") +
          stats("due paid pay_diff last_payment_delay paid_early", "sum") +
          stats("pay_share pay_diff last_payment_delay paid_early days_diff", "stddev_samp") +
          stats("due paid pay_share pay_diff last_payment_delay paid_early days_diff", "max avg",
                "due_day >= -365", "recent_") +
          stats("pay_diff days_diff last_payment_delay", "sum avg max", "due_day >= -180", "recent_180d_") + """
            , count(DISTINCT SK_ID_PREV) AS loans
            , count(due) AS evaluable
            , avg(late::INT) AS late_share
            , avg(unpaid::INT) AS unpaid_share
            , avg((last_payment_delay>0)::INT) AS delay_share
            , avg((last_payment_delay>7)::INT) AS delay_7d_share
            , avg((last_payment_delay>30)::INT) AS delay_30d_share
            , avg((pay_share<.98)::INT) AS partial_share
            , avg((payment_rows > 1)::INT) AS split_payment_share
            , max(payment_rows) AS payment_rows_max
            , avg(payment_span) AS payment_span_avg
            , max(due_day) FILTER (WHERE late) AS last_late_due
            , max(due_day) FILTER (WHERE unpaid) AS last_unpaid_due
            , sum(late::INT * exp(due_day / 365.0)) / nullif(sum((due IS NOT NULL)::INT * exp(due_day / 365.0)), 0) AS decayed_late_share
            , sum(unpaid::INT * exp(due_day / 365.0)) / nullif(sum((due IS NOT NULL)::INT * exp(due_day / 365.0)), 0) AS decayed_unpaid_share
            , sum(days_diff * exp(due_day / 365.0)) / nullif(sum((days_diff IS NOT NULL)::INT * exp(due_day / 365.0)), 0) AS decayed_days_diff_avg
            , sum(last_payment_delay * exp(due_day / 365.0)) / nullif(sum((last_payment_delay IS NOT NULL)::INT * exp(due_day / 365.0)), 0) AS decayed_delay_avg
            , sum(pay_diff * exp(due_day / 365.0)) / nullif(sum((pay_diff IS NOT NULL)::INT * exp(due_day / 365.0)), 0) AS decayed_pay_diff_avg
          """ + "".join(f""", count(due) FILTER (WHERE due_day >= -{days}) AS evaluable_{days}d
                            , avg(late::INT) FILTER (WHERE due_day >= -{days}) AS late_share_{days}d
                            , avg(unpaid::INT) FILTER (WHERE due_day >= -{days}) AS unpaid_share_{days}d
                            , avg(days_diff) FILTER (WHERE due_day >= -{days}) AS days_diff_avg_{days}d
                            , max(last_payment_delay) FILTER (WHERE due_day >= -{days}) AS max_delay_{days}d
                         """ for days in (90, 180, 365)) +
          "".join(f""", avg(late::INT) FILTER (WHERE rn_desc <= {k} AND due IS NOT NULL) AS last{k}_late_share
                      , avg(unpaid::INT) FILTER (WHERE rn_desc <= {k} AND due IS NOT NULL) AS last{k}_unpaid_share
                      , avg(days_diff) FILTER (WHERE rn_desc <= {k} AND due IS NOT NULL) AS last{k}_days_diff_avg
                      , max(last_payment_delay) FILTER (WHERE rn_desc <= {k} AND due IS NOT NULL) AS last{k}_delay_max
                      , sum(pay_diff) FILTER (WHERE rn_desc <= {k} AND due IS NOT NULL) AS last{k}_pay_diff_sum
                      , avg(pay_share) FILTER (WHERE rn_desc <= {k} AND due IS NOT NULL) AS last{k}_pay_share_avg
                   """ for k in (5, 12, 24)) + """
          FROM inst_periods GROUP BY SK_ID_CURR
        ) i
        LEFT JOIN (
          SELECT SK_ID_CURR,
                 max(loan_late_share) AS loan_late_share_max,
                 avg(loan_late_share) AS loan_late_share_avg,
                 avg((loan_late_share > 0)::INT) AS loan_any_late_share,
                 max(loan_unpaid_share) AS loan_unpaid_share_max,
                 avg((loan_unpaid_share > 0)::INT) AS loan_any_unpaid_share,
                 min(loan_pay_diff_sum) AS loan_pay_diff_min,
                 max(loan_days_diff_avg) AS loan_days_diff_max,
                 arg_max(loan_late_share, loan_last_due) AS latest_loan_late_share,
                 arg_max(loan_unpaid_share, loan_last_due) AS latest_loan_unpaid_share,
                 arg_max(loan_days_diff_avg, loan_last_due) AS latest_loan_days_diff_avg,
                 arg_max(loan_max_delay, loan_last_due) AS latest_loan_max_delay,
                 arg_max(loan_pay_diff_sum, loan_last_due) AS latest_loan_pay_diff_sum
          FROM inst_loan_agg GROUP BY SK_ID_CURR
        ) l USING (SK_ID_CURR)""")


def build(data_root: Path, destination: Path) -> dict:
    """Build atomically and cache only against the accepted source hashes and feature code."""
    receipt = json.loads((ROOT / "database/evidence/imports.json").read_text(encoding="utf-8"))
    sources = {name: sha256(data_root / f"{name}.csv") for name in SOURCES}
    if any(sources[name] != receipt[name]["sha256"] for name in SOURCES):
        raise ValueError("Model history inputs differ from the accepted raw imports")
    manifest = destination.with_suffix(".json")
    fingerprint = {"sources": sources, "builder_sha256": sha256(Path(__file__)), "duckdb": duckdb.__version__}
    if destination.is_file() and manifest.is_file():
        cached = json.loads(manifest.read_text(encoding="utf-8"))
        if cached["input"] == fingerprint and cached["sha256"] == sha256(destination):
            return cached
    started = time.perf_counter()
    pending = destination.with_suffix(".new")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with duckdb.connect(config={"threads": min(8, os.cpu_count() or 4), "memory_limit": "4GB",
                                "preserve_insertion_order": False,
                                "temp_directory": str(destination.parent / "feature-spill")}) as db:
        for name in SOURCES:
            options = "all_varchar=true" if name == "bureau_balance" else "sample_size=150000"
            path = str(data_root / f"{name}.csv").replace("'", "''")
            if name == "bureau_balance":
                db.execute(f"""CREATE VIEW {name} AS SELECT SK_ID_BUREAU::BIGINT AS SK_ID_BUREAU,
                    MONTHS_BALANCE::INTEGER AS MONTHS_BALANCE, STATUS FROM read_csv('{path}', {options})""")
            else:
                db.execute(f"CREATE VIEW {name} AS SELECT * FROM read_csv('{path}', {options})")
        db.execute("CREATE TEMP TABLE applicants AS SELECT SK_ID_CURR FROM application_train")
        history_tables(db)
        joins = " ".join(f"LEFT JOIN {name} USING (SK_ID_CURR)" for name in TABLES)
        columns = [f"{name}.{column[0]}::FLOAT AS {name}_{column[0].lower()}" for name in TABLES
                   for column in db.execute(f"DESCRIBE {name}").fetchall() if column[0] != "SK_ID_CURR"]
        db.execute(f"COPY (SELECT SK_ID_CURR, {','.join(columns)} FROM applicants {joins} ORDER BY SK_ID_CURR) "
                   "TO ? (FORMAT PARQUET, COMPRESSION ZSTD)", [str(pending)])
        count, unique_count = db.execute("SELECT count(*), count(DISTINCT SK_ID_CURR) FROM read_parquet(?)",
                                         [str(pending)]).fetchone() or (0, 0)
        if count != unique_count or count != receipt["application_train"]["rows"]:
            raise ValueError("Model history must retain one row for each labeled application")
    os.replace(pending, destination)
    result = {"input": fingerprint, "sha256": sha256(destination), "rows": count, "fields": len(columns),
              "build_seconds": time.perf_counter() - started}
    save_json(manifest, result)
    print(f"Model history: {count:,} applications, {len(columns)} fields, {result['build_seconds']:.1f}s", flush=True)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=PRIVATE / "history-v2.parquet")
    args = parser.parse_args()
    build(ROOT / "data", args.out)
