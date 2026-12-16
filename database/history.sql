-- Each numbered stage is a rebuildable table. The runner adds the declared key.
-- @stage bureau SK_ID_CURR
SELECT SK_ID_CURR, COUNT(*) AS bureau_account_n, MIN(-DAYS_CREDIT) AS bureau_latest_days
FROM de1_raw_bureau WHERE DAYS_CREDIT < 0 GROUP BY SK_ID_CURR

-- @stage bureau_month SK_ID_CURR
SELECT b.SK_ID_CURR, COUNT(*) AS bureau_month_account_n,
       SUM(m.bad_seen) AS bureau_bad_account_n, SUM(m.known_seen) AS bureau_known_account_n
FROM de1_raw_bureau b JOIN (
  SELECT SK_ID_BUREAU, MAX(CASE WHEN STATUS IN ('1','2','3','4','5') THEN 1 ELSE 0 END) bad_seen,
         MAX(CASE WHEN STATUS IN ('0','1','2','3','4','5','C') THEN 1 ELSE 0 END) known_seen
  FROM de1_raw_bureau_balance WHERE MONTHS_BALANCE < 0 GROUP BY SK_ID_BUREAU
) m USING (SK_ID_BUREAU)
WHERE b.DAYS_CREDIT < 0 GROUP BY b.SK_ID_CURR

-- @stage prev SK_ID_CURR
SELECT SK_ID_CURR, COUNT(*) AS prev_application_n,
       COUNT(CASE WHEN NAME_CONTRACT_STATUS='Refused' THEN 1 END) AS prev_refused_n,
       COUNT(CASE WHEN NAME_CONTRACT_STATUS IN ('Approved','Refused') THEN 1 END) AS prev_decided_n
FROM de1_raw_previous_application WHERE DAYS_DECISION < 0 GROUP BY SK_ID_CURR

-- @stage pos SK_ID_CURR
SELECT SK_ID_CURR, COUNT(DISTINCT SK_ID_PREV) AS pos_loan_n, MAX(SK_DPD) AS pos_max_dpd
FROM de1_raw_pos_cash_balance WHERE MONTHS_BALANCE < 0 GROUP BY SK_ID_CURR

-- @stage card SK_ID_CURR
WITH eligible AS (
  SELECT SK_ID_CURR, COUNT(DISTINCT SK_ID_PREV) card_account_n, MAX(MONTHS_BALANCE) latest_month
  FROM de1_raw_credit_card_balance WHERE MONTHS_BALANCE < 0 GROUP BY SK_ID_CURR
)
SELECT e.SK_ID_CURR, e.card_account_n,
       SUM(CASE WHEN c.AMT_CREDIT_LIMIT_ACTUAL>0 THEN c.AMT_BALANCE END) /
       NULLIF(SUM(CASE WHEN c.AMT_BALANCE IS NOT NULL AND c.AMT_CREDIT_LIMIT_ACTUAL>0
                       THEN c.AMT_CREDIT_LIMIT_ACTUAL END),0) AS card_latest_utilization
FROM eligible e JOIN de1_raw_credit_card_balance c ON e.SK_ID_CURR=c.SK_ID_CURR AND e.latest_month=c.MONTHS_BALANCE
GROUP BY e.SK_ID_CURR,e.card_account_n

-- @stage periods SK_ID_CURR,SK_ID_PREV,NUM_INSTALMENT_VERSION,NUM_INSTALMENT_NUMBER
SELECT SQL_BIG_RESULT SK_ID_CURR,SK_ID_PREV,NUM_INSTALMENT_VERSION,NUM_INSTALMENT_NUMBER,
       COUNT(*) AS payment_rows,
       CASE WHEN MIN(DAYS_INSTALMENT)=MAX(DAYS_INSTALMENT)
                 AND COUNT(AMT_INSTALMENT)=COUNT(*) AND MIN(AMT_INSTALMENT)=MAX(AMT_INSTALMENT)
                 AND MIN(AMT_INSTALMENT)>0 THEN MIN(AMT_INSTALMENT) END AS due_amount,
       SUM(CASE WHEN DAYS_ENTRY_PAYMENT<0 THEN COALESCE(AMT_PAYMENT,0) ELSE 0 END) AS observed_paid,
       MAX(CASE WHEN DAYS_ENTRY_PAYMENT IS NULL OR
                (DAYS_ENTRY_PAYMENT<0 AND AMT_PAYMENT IS NULL) THEN 1 ELSE 0 END) AS unknown_payment
FROM de1_raw_installments_payments
WHERE /* application range */ DAYS_INSTALMENT<0 AND SK_ID_CURR IS NOT NULL AND SK_ID_PREV IS NOT NULL
  AND NUM_INSTALMENT_VERSION IS NOT NULL AND NUM_INSTALMENT_NUMBER IS NOT NULL
GROUP BY SK_ID_CURR,SK_ID_PREV,NUM_INSTALMENT_VERSION,NUM_INSTALMENT_NUMBER

-- @stage installments SK_ID_CURR
SELECT SK_ID_CURR, COUNT(*) AS inst_due_n,
       COUNT(CASE WHEN due_amount IS NOT NULL AND unknown_payment=0 THEN 1 END) AS inst_evaluable_n,
       COUNT(CASE WHEN due_amount IS NOT NULL AND unknown_payment=0 AND observed_paid>=due_amount THEN 1 END) AS inst_paid_full_n
FROM de1_w_periods GROUP BY SK_ID_CURR
