"""Write the release reports, aggregate evidence, and private offline page."""
import os
import time
from pathlib import Path

from analysis.groups import population_report, profile
from common import PRIVATE, ROOT, save_json, sha256
from dashboard.export import build_payload, render
from delivery.reports import model_comparison, policy_report, report, validation_chart
from modeling.data import read_wide
from strategy.replay import replay


def write(path: Path, text: str) -> None:
    pending = path.with_suffix(path.suffix + ".new")
    pending.write_text(text, encoding="utf-8", newline="\n")
    os.replace(pending, path)


def publish(wide: Path, fit: Path, runtime: dict) -> None:
    started = time.perf_counter()
    out = PRIVATE / "replay"
    release, holdout = replay(wide, fit, out)
    runtime["timings_seconds"]["strategy_holdout"] = time.perf_counter() - started
    started = time.perf_counter()
    data = read_wide(wide)
    population, final = profile(data), profile(holdout)
    release_id = release["release"]
    save_json(ROOT / "analysis/groups.json", {"release": release_id, "population_n": len(data), "holdout_n": len(holdout),
                                            "population": population, "holdout": final})
    write(ROOT / "analysis/population.md", population_report(population, len(data), release_id))
    write(ROOT / "modeling/comparison.md", model_comparison(release))
    write(ROOT / "strategy/decision.md", policy_report(release))
    write(ROOT / "strategy/validation-curve.svg", validation_chart(release, out))
    render(build_payload(release, holdout), PRIVATE / "dashboard.html")
    runtime["timings_seconds"]["profile_and_dashboard"] = time.perf_counter() - started
    receipt = {**release, "runtime": runtime,
               "candidate_file_sha256": {key: sha256(out / f"{key}_candidates.csv") for key in release["models"]}}
    save_json(ROOT / "delivery/results.json", receipt)
    write(ROOT / "delivery/report.md", report(receipt))
    print(f"Published local A2-re release {release_id} ({len(holdout):,} holdout applications)", flush=True)
