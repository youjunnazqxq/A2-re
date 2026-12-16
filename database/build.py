"""Rebuild history in MySQL; keep previous published result until validation passes."""
import csv
import re
import time
from db import ROOT, DATA, ident, query
from fields import FIELDS, expression


PERIOD_BATCH_SIZE = 1500


def application_cols():
    with (DATA / "application_train.csv").open(encoding="utf-8-sig", newline="") as f:
        return next(csv.reader(f))


def stages():
    blocks = re.split(r"^-- @stage (\w+) ([\w,]+)\r?\n", (ROOT/"history.sql").read_text(encoding="utf-8"), flags=re.M)
    return list(zip(blocks[1::3],blocks[2::3],blocks[3::3]))


def rebuild():
    if int(query("SELECT COUNT(*) FROM de1_import_log")) != 7:
        raise ValueError("Run import_raw.py first")
    for name, key, select in stages():
        start = time.monotonic()
        table = "de1_w_" + name
        if name=="periods":
            # A period never crosses an application. Keep the multi-million-period
            # GROUP BY in bounded key ranges so a local MySQL needs little temp space.
            marker="/* application range */"
            assert select.count(marker)==1
            lo,hi=map(int,query("SELECT MIN(SK_ID_CURR),MAX(SK_ID_CURR) FROM de1_raw_installments_payments").split())
            empty=select.replace(marker,"FALSE AND")
            statements = [
                "SET SESSION tmp_table_size=67108864",
                f"DROP TABLE IF EXISTS {table}",
                f"CREATE TABLE {table} ENGINE=MyISAM AS {empty}",
            ]
            for bound in range(lo, hi + 1, PERIOD_BATCH_SIZE):
                last = bound + PERIOD_BATCH_SIZE - 1
                part = select.replace(marker, f"SK_ID_CURR BETWEEN {bound} AND {last} AND")
                statements.append(f"INSERT INTO {table} {part}")
            # Separate INSERT statements still bound the GROUP BY memory, while
            # a single client avoids reconnecting for each key range.
            query(";\n".join(statements))
            print(f"aggregated {name} ({time.monotonic()-start:.1f}s)",flush=True)
            continue
        # Periods is already grouped by its complete logical key; its only consumer
        # scans it in full. Index the smaller application-level tables for the join.
        query(f"DROP TABLE IF EXISTS {table}; CREATE TABLE {table} ENGINE=MyISAM AS {select}; ALTER TABLE {table} ADD PRIMARY KEY ({key})")
        print(f"aggregated {name} ({time.monotonic()-start:.1f}s)",flush=True)
    assemble_and_publish()


def wide_select():
    columns = []
    for c in application_cols():
        raw = f"a.{ident(c)}"
        val = f"NULLIF({raw},365243)" if c == "DAYS_EMPLOYED" else raw
        columns.append(f"{val} AS {ident(c)}")
    columns += [f"{expression(name,field)} AS {name}" for name,field in FIELDS.items()]
    joins = " ".join(f"LEFT JOIN de1_w_{stage} {alias} USING (SK_ID_CURR)" for stage,alias in
                     [("bureau","b"),("bureau_month","m"),("prev","p"),("pos","s"),("card","c"),("installments","i")])
    return "SELECT\n" + ",\n".join(columns) + "\nFROM de1_raw_application_train a\n" + joins


def assemble_and_publish():
    start = time.monotonic()
    query("DROP TABLE IF EXISTS de1_candidate; "
          "CREATE TABLE de1_candidate (PRIMARY KEY (SK_ID_CURR)) ENGINE=InnoDB AS " + wide_select())
    print(f"assembled candidate ({time.monotonic()-start:.1f}s); verifying...", flush=True)
    from verify import verify, publish_evidence
    start = time.monotonic()
    evidence = verify("de1_candidate")
    print(f"verified candidate ({time.monotonic()-start:.1f}s)", flush=True)
    if query("SHOW TABLES LIKE 'de1_application_v1'"):
        query("RENAME TABLE de1_application_v1 TO de1_previous_wide, de1_candidate TO de1_application_v1; DROP TABLE de1_previous_wide")
    else:
        query("RENAME TABLE de1_candidate TO de1_application_v1")
    publish_evidence(evidence)
    print("Published de1_application_v1", flush=True)


if __name__ == "__main__":
    rebuild()
