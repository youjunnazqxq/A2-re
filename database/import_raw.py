"""Import seven CSVs using bounded INSERT batches; no global server changes."""
import csv
import hashlib
import json
import subprocess
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from db import CLIENT, DATA, EVIDENCE, ident, query

SOURCES = ["application_train", "bureau", "bureau_balance", "previous_application",
           "POS_CASH_balance", "credit_card_balance", "installments_payments"]
TEXT = set("""CODE_GENDER FLAG_OWN_CAR FLAG_OWN_REALTY OCCUPATION_TYPE ORGANIZATION_TYPE
WEEKDAY_APPR_PROCESS_START FONDKAPREMONT_MODE HOUSETYPE_MODE WALLSMATERIAL_MODE
EMERGENCYSTATE_MODE CREDIT_ACTIVE CREDIT_CURRENCY CREDIT_TYPE STATUS FLAG_LAST_APPL_PER_CONTRACT
CODE_REJECT_REASON CHANNEL_TYPE PRODUCT_COMBINATION""".split())
INDEX = {"application_train": "PRIMARY KEY (SK_ID_CURR)",
         "bureau": "PRIMARY KEY (SK_ID_BUREAU), KEY (SK_ID_CURR)",
         "bureau_balance": "KEY (SK_ID_BUREAU)",
         "previous_application": "PRIMARY KEY (SK_ID_PREV), KEY (SK_ID_CURR)"}


def field_type(c):
    if c in TEXT or c.startswith("NAME_"):
        return "VARCHAR(128)"
    if c.startswith(("SK_ID_", "MONTHS_", "DAYS_", "SK_DPD", "NUM_INSTALMENT_", "FLAG_")) or c == "TARGET":
        return "INT"
    if c.startswith("AMT_"):
        return "DECIMAL(40,18)"
    return "DOUBLE"


def literal(v):
    return "'" + v.replace("'", "''") + "'" if v else "NULL"


def load(source):
    path = DATA / (source + ".csv")
    with path.open("rb") as f:
        sha = hashlib.file_digest(f, "sha256").hexdigest()
    raw = "de1_raw_" + source.lower()
    cached = query(f"SELECT row_count FROM de1_import_log WHERE source='{source}' AND sha='{sha}'")
    if cached and query(f"SHOW TABLES LIKE '{raw}'") and query(f"SELECT COUNT(*) FROM {raw}") == cached:
        return source, dict(rows=int(cached), sha256=sha)
    stage = "de1_loading_" + source.lower()
    start = time.monotonic()
    with path.open(encoding="utf-8-sig", newline="") as f:
        reader = csv.reader(f, strict=True)
        cols = next(reader)
        ddl = ", ".join(f"{ident(c)} {field_type(c)}" for c in cols)
        # Raw tables are fully rebuildable and read-only once published.
        query(f"DROP TABLE IF EXISTS {stage}; CREATE TABLE {stage} ({ddl}) ENGINE=MyISAM")
        count = 0
        with tempfile.TemporaryFile() as errors:
            proc = subprocess.Popen(CLIENT, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=errors)
            try:
                proc.stdin.write(b"SET SESSION sql_mode='STRICT_ALL_TABLES,NO_BACKSLASH_ESCAPES';\n")
                while batch := list(islice(reader, 2000)):
                    if any(len(r) != len(cols) for r in batch):
                        raise ValueError(f"{source}: malformed row near {count}")
                    values = ",".join("(" + ",".join(map(literal, row)) + ")" for row in batch)
                    proc.stdin.write(f"INSERT INTO {stage} VALUES {values};\n".encode())
                    count += len(batch)
                proc.stdin.close()
                if proc.wait():
                    raise RuntimeError("mysql import failed")
            except BaseException as exc:
                proc.kill()
                proc.wait()
                errors.seek(0)
                raise RuntimeError(f"{source}, near row {count}: " + errors.read(350).decode(errors="replace")) from exc
        if int(query(f"SELECT COUNT(*) FROM {stage}")) != count:
            raise ValueError(f"{source}: row count mismatch")
        keys = INDEX.get(source, "KEY (SK_ID_CURR)")
        query(f"ALTER TABLE {stage} ADD " + keys.replace(", KEY", ", ADD KEY"))
        exists = query(f"SHOW TABLES LIKE '{raw}'")
        if exists:
            query(f"RENAME TABLE {raw} TO {raw}_old, {stage} TO {raw}; DROP TABLE {raw}_old;")
        else:
            query(f"RENAME TABLE {stage} TO {raw}")
        query(f"REPLACE INTO de1_import_log VALUES ('{source}', '{sha}', {count})")
        print(f"{source}: {count:,} rows ({time.monotonic()-start:.1f}s)", flush=True)
        return source, dict(rows=count, sha256=sha)


if __name__ == "__main__":
    query("CREATE TABLE IF NOT EXISTS de1_import_log (source VARCHAR(64) PRIMARY KEY, sha CHAR(64) NOT NULL, row_count BIGINT NOT NULL)")
    with ThreadPoolExecutor(max_workers=3) as pool:
        result = dict(pool.map(load, SOURCES))
    EVIDENCE.mkdir(exist_ok=True)
    (EVIDENCE / "imports.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
