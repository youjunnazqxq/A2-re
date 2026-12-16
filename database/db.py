"""MySQL 8.0 CLI access for the local course database (Python stdlib only)."""
import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent
DATA = ROOT.parent / "data"
EVIDENCE = ROOT / "evidence"
CONFIG = Path(os.environ["LOCALAPPDATA"]) / "A2-MySQL" / "client.cnf"
CLIENT = ["mysql", f"--defaults-file={CONFIG}", "--database=a2_re",
          "--batch", "--skip-column-names", "--raw", "--default-character-set=utf8mb4"]


def query(sql):
    result = subprocess.run(CLIENT, input=sql.encode(), capture_output=True)
    if result.returncode:
        raise RuntimeError(result.stderr.decode(errors="replace")[:1500])
    return result.stdout.decode("utf-8").strip()


def ident(col):
    import re
    if not re.fullmatch(r"[A-Za-z0-9_]+", col):
        raise ValueError("Unexpected identifier")
    return "`" + col + "`"
