"""Export the published application wide table in the training TSV format."""

import subprocess
import tempfile
import time
from pathlib import Path

TABLE = "de1_application_v1"


def export_tsv(path: Path, client: list[str], expected_rows: int) -> tuple[int, int]:
    if expected_rows <= 0:
        raise ValueError(f"The published table {TABLE} is empty")
    command = [arg for arg in client if arg != "--skip-column-names"]
    sql = f"SELECT * FROM {TABLE} ORDER BY SK_ID_CURR"
    pending = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb", dir=path.parent, prefix=f"{path.stem}-", suffix=".tmp", delete=False,
        ) as dest:
            pending = Path(dest.name)
            subprocess.run([*command, "--quick", "--execute", sql], stdout=dest, check=True)
        # Check that every line fits the plain, unquoted format training reads.
        with pending.open("rb") as stream:
            header = stream.readline().rstrip(b"\r\n").split(b"\t")
            if not {b"SK_ID_CURR", b"TARGET"}.issubset(header):
                raise ValueError("Missing application key or label in TSV header")
            tabs = len(header) - 1
            rows = 0
            for rows, line in enumerate(stream, 1):
                if line.count(b"\t") != tabs or b"\r" in line.rstrip(b"\r\n") or b"\0" in line:
                    raise ValueError(f"Invalid TSV record on line {rows + 1}")
        if rows != expected_rows:
            raise ValueError(f"TSV row count mismatch: expected {expected_rows:,}, got {rows:,}")
        pending.replace(path)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)
    return rows, len(header)


if __name__ == "__main__":
    from db import CLIENT, ROOT, query

    started = time.monotonic()
    output = ROOT / "output" / "wide.tsv"
    rows, columns = export_tsv(output, CLIENT, int(query(f"SELECT COUNT(*) FROM {TABLE}")))
    print(f"Exported {rows:,} rows x {columns} columns ({time.monotonic()-started:.1f}s): {output}", flush=True)
