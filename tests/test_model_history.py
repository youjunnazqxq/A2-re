import unittest

import duckdb

from modeling.history import credit_history, installment_history


class ModelHistoryTest(unittest.TestCase):
    def test_bureau_amounts_only_use_strictly_pre_application_snapshots(self):
        with duckdb.connect() as db:
            db.execute("""CREATE TABLE bureau AS SELECT *,
                0 AS CREDIT_DAY_OVERDUE, 0 AS CNT_CREDIT_PROLONG, 0 AS AMT_CREDIT_SUM_LIMIT,
                0 AS AMT_CREDIT_SUM_OVERDUE, 0 AS AMT_ANNUITY
                FROM (VALUES
                  (101, -40, -1, 100, 50, 'Credit card', 'Active', 'currency 1'),
                  (101, -50,  0, 100, 90, 'Credit card', 'Active', 'currency 1'),
                  (101, -60,  1, 100, 99, 'Consumer credit', 'Active', 'currency 1'),
                  (101, -15,-16, 100, 97, 'Consumer credit', 'Active', 'currency 1'),
                  (101,   0, -1, 100, 98, 'Consumer credit', 'Active', 'currency 1'),
                  (102, -50,  0, 100, 90, 'Credit card', 'Active', 'currency 1')
                ) t(SK_ID_CURR,DAYS_CREDIT,DAYS_CREDIT_UPDATE,AMT_CREDIT_SUM,AMT_CREDIT_SUM_DEBT,
                    CREDIT_TYPE,CREDIT_ACTIVE,CREDIT_CURRENCY)""")
            credit_history(db)
            result = db.execute("""SELECT SK_ID_CURR, records, dated_snapshots, debt_total,
                                   debt_share_max, active FROM credit ORDER BY SK_ID_CURR""").fetchall()
        self.assertEqual(result, [(101, 4, 1, 50, .5, 1), (102, 1, 0, None, None, 0)])

    def test_installments_preserve_periods_and_only_credit_observable_payment(self):
        with duckdb.connect() as db:
            db.execute("""CREATE TABLE installments_payments AS SELECT * FROM (VALUES
                (101, 1, 1, 1, -3,   -4, 100,  40),
                (101, 1, 1, 1, -3,    1, 100,  60),
                (102, 2, 1, 1, -3,   -4, 100,  40),
                (102, 2, 1, 1, -3,   -1, 100,  60),
                (103, 3, 1, 1, -3, NULL, 100, 100),
                (104, 4, 1, 1, -5,   -4, 100,  40),
                (104, 4, 1, 1, -4,   -4, 100,  60),
                (105, 5, 1, 1,  0,   -1, 100, 100),
                (106, 6, 1, 1, -3,   -4, 100, 100),
                (106, 6, 2, 1, -2,   -2,  50,  50)
                ) t(SK_ID_CURR,SK_ID_PREV,NUM_INSTALMENT_VERSION,NUM_INSTALMENT_NUMBER,
                    DAYS_INSTALMENT,DAYS_ENTRY_PAYMENT,AMT_INSTALMENT,AMT_PAYMENT)""")
            installment_history(db)
            result = db.execute("""SELECT SK_ID_CURR, records, evaluable, late_share, unpaid_share, pay_share_avg
                                   FROM installments ORDER BY SK_ID_CURR""").fetchall()
        self.assertEqual(result, [(101, 1, 1, 1., 1., .4), (102, 1, 1, 1., 0., 1.),
                                  (103, 1, 0, None, None, None), (104, 1, 0, None, None, None),
                                  (106, 2, 2, 0., 0., 1.)])
