"""Rebuild, fit, lock, replay and publish the local A2-re course release."""
import argparse
import importlib.metadata
import json
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from common import PRIVATE, ROOT, save_json
from database.permissions import restrict_directory_acl
from modeling.data import export_wide

LIMIT_SECONDS = 20 * 60


def fit_models(wide: Path, fit: Path, sample: bool = False, extended: bool = False) -> list[dict]:
    command = [sys.executable, "-u", "-m", "modeling.train", "--wide", str(wide), "--destination", str(fit)]
    if extended:
        command.append("--extended")
    attempts = []
    for sampled in ([True] if sample else [False, True]):
        mode = "sample-100000" if sampled else "full"
        print(f"Training: {mode}", flush=True)
        started = time.perf_counter()
        try:
            subprocess.run(command + (["--sample"] if sampled else []), cwd=ROOT, timeout=LIMIT_SECONDS, check=True)
        except subprocess.TimeoutExpired:
            if sampled:
                raise
            attempts.append({"mode": mode, "status": "timed_out", "wall_seconds": time.perf_counter() - started})
            print("20-minute limit reached; retrying on 100,000 training applications.", flush=True)
        else:
            attempts.append({"mode": mode, "status": "completed", "wall_seconds": time.perf_counter() - started})
            break
    return attempts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--reuse-wide", action="store_true", help="reuse the already accepted SQL table")
    modes.add_argument("--reuse-local", action="store_true", help="train using the existing private/wide.tsv")
    modes.add_argument("--refresh", action="store_true", help="reuse saved wide table and models; no SQL or fitting")
    parser.add_argument("--sample", action="store_true", help="train on a fixed stratified sample of 100,000")
    parser.add_argument("--extended", action="store_true", help="include pruned LightGBM, ExtraTrees, CatBoost and five-model blends")
    parser.add_argument("--fit-only", action="store_true", help="stop after validation, without scoring holdout")
    args = parser.parse_args()
    if args.refresh and (args.fit_only or args.sample or args.extended):
        parser.error("--fit-only, --sample and --extended cannot be combined with --refresh")
    restrict_directory_acl(PRIVATE)
    wide, fit = PRIVATE / "wide.tsv", PRIVATE / "fit"
    preparation = PRIVATE / "preparation.json"
    if args.refresh or args.reuse_local:
        runtime = json.loads(preparation.read_text(encoding="utf-8"))
    else:
        from database.db import query

        timings: dict[str, float] = {}
        if not args.reuse_wide:
            started = time.perf_counter()
            subprocess.run([sys.executable, "-u", str(ROOT / "database/run.py")], check=True)
            timings["database"] = time.perf_counter() - started
        started = time.perf_counter()
        export_wide(wide)
        timings["export"] = time.perf_counter() - started
        runtime = {
            "prepared_utc": datetime.now(timezone.utc).isoformat(),
            "mysql": query("SELECT VERSION()"),
            "database_mode": "reuse-accepted" if args.reuse_wide else "rebuild",
            "timings_seconds": timings,
            "raw_imports": json.loads((ROOT / "database/evidence/imports.json").read_text(encoding="utf-8")),
            "database_acceptance": json.loads((ROOT / "database/evidence/validation.json").read_text(encoding="utf-8")),
        }
    if not args.refresh:
        runtime.update({
            "python": platform.python_version(), "os": platform.platform(),
            "dependencies": {p: importlib.metadata.version(p) for p in
                             ("lightgbm", "xgboost", "catboost", "duckdb", "numpy", "pandas", "scikit-learn",
                              "scipy", "joblib", "threadpoolctl", "cloudpickle", "python-dateutil", "pytz", "tzdata")},
            "training_attempts": fit_models(wide, fit, args.sample, args.extended),
            "full_limit_seconds": LIMIT_SECONDS,
        })
        save_json(preparation, runtime)
    if not args.fit_only:
        from delivery.publish import publish

        print("Publishing reports and dashboard...", flush=True)
        publish(wide, fit, runtime)


if __name__ == "__main__":
    main()
