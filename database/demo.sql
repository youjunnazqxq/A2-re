-- Run after publishing. Aggregate outputs only; no application-level identifiers.
SELECT COUNT(*) AS applications, COUNT(DISTINCT SK_ID_CURR) AS unique_applications,
       SUM(has_bureau=0) AS no_visible_bureau,
       SUM(has_bureau=0 AND bureau_latest_days IS NOT NULL) AS contradictory_rows
FROM de1_application_v1;

-- Count distinct accounts and monthly records for the same group of applications.
WITH demo AS (
  SELECT SK_ID_CURR FROM de1_application_v1
  WHERE bureau_month_account_n>=2 ORDER BY SK_ID_CURR LIMIT 5
)
SELECT (SELECT COUNT(*) FROM demo) AS applications,
       COUNT(*) AS observed_account_month_rows,
       COUNT(DISTINCT b.SK_ID_BUREAU) AS accounts_with_month_records,
       (SELECT SUM(w.bureau_month_account_n) FROM demo JOIN de1_application_v1 w USING(SK_ID_CURR)) AS wide_account_total
FROM demo JOIN de1_raw_bureau b USING(SK_ID_CURR)
JOIN de1_raw_bureau_balance m USING(SK_ID_BUREAU)
WHERE b.DAYS_CREDIT<0 AND m.MONTHS_BALANCE<0;
