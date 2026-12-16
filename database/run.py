"""Run the A2-re database rebuild, verification, and TSV export pipeline (replaces run.ps1)."""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT.parent / "data"
OUTPUT_DIR = ROOT / "output"
REQUIRED_FILES = (
    "application_train.csv",
    "bureau.csv",
    "bureau_balance.csv",
    "previous_application.csv",
    "POS_CASH_balance.csv",
    "credit_card_balance.csv",
    "installments_payments.csv",
    "HomeCredit_columns_description.csv",
)

if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from mysql_ctl import CLIENT_CONFIG, INSTANCE_DIR
from permissions import restrict_directory_acl
from setup_mysql import setup


def _run_step(python_exe: str, script_name: str, failure_message: str) -> None:
    result = subprocess.run([python_exe, "-u", str(ROOT / script_name)], cwd=ROOT)
    if result.returncode != 0:
        raise RuntimeError(failure_message)


def main(argv: list[str] | None = None) -> int:
    if sys.version_info < (3, 11):
        raise SystemExit("A2 wide-table rebuild requires Python 3.11 or later.")

    parser = argparse.ArgumentParser(description="Rebuild, verify, and export the A2-re application wide table.")
    parser.add_argument("--python", default=sys.executable, help="Python 3.11+ executable to run pipeline steps.")
    parser.add_argument("--mysql-bin", default=None, help="Path to MySQL Server 8.0 bin directory.")
    parser.add_argument("--export-only", action="store_true", help="Skip raw import and rebuild; only export wide.tsv.")
    args = parser.parse_args(argv)

    if args.export_only:
        if not CLIENT_CONFIG.is_file():
            raise SystemExit("No A2 MySQL connection is configured. --export-only needs an existing published wide table.")
    else:
        missing = [name for name in REQUIRED_FILES if not (DATA_DIR / name).is_file()]
        if missing:
            raise SystemExit(f"Missing files in A2-re/data: {', '.join(missing)}")

    previous_login_file = os.environ.get("MYSQL_TEST_LOGIN_FILE")
    os.environ["MYSQL_TEST_LOGIN_FILE"] = str(INSTANCE_DIR / f"{uuid.uuid4().hex}.cnf")
    try:
        setup(args.mysql_bin)
        if not args.export_only:
            _run_step(args.python, "import_raw.py", "Raw import failed; wide table not published.")
            _run_step(args.python, "build.py", "Build or validation failed; inspect the diagnostics.")
        restrict_directory_acl(OUTPUT_DIR)
        _run_step(args.python, "export_wide.py", "TSV export failed. Retry with --export-only after resolving the error.")
    finally:
        if previous_login_file is None:
            os.environ.pop("MYSQL_TEST_LOGIN_FILE", None)
        else:
            os.environ["MYSQL_TEST_LOGIN_FILE"] = previous_login_file
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
