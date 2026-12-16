"""一键训练、发布报告和离线看板，并核对浏览器结果。"""
import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from common import PRIVATE, ROOT
from modeling.names import EXPERIMENT_NAMES

DASHBOARD = PRIVATE / "dashboard.html"
APP = ROOT / "dashboard/app"


def resolve_python() -> Path:
    launcher = "Scripts/python.exe" if os.name == "nt" else "bin/python"
    candidates = (ROOT / ".venv" / launcher, PRIVATE / "check-env" / launcher, Path(sys.executable))
    probe = ("import sys\nif sys.version_info < (3, 11): sys.exit(1)\n"
             "import lightgbm, xgboost, catboost, duckdb, pandas, sklearn, scipy")
    for exe in dict.fromkeys(candidates):
        if not exe.is_file():
            continue
        try:
            result = subprocess.run([exe, "-c", probe], cwd=ROOT, capture_output=True)
        except OSError:
            continue
        if result.returncode == 0:
            return exe
    raise RuntimeError(f'未找到可用的 Python 3.11+ 环境，请先安装依赖：python -m pip install -r "{ROOT / "requirements.txt"}"')


def npm(directory: Path, script: str) -> None:
    command = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not command:
        raise RuntimeError("请安装 Node.js 20+ 和 npm。已有看板模板时可用 --skip-browser-test 跳过浏览器核对。")
    if not (directory / "node_modules").is_dir() and not (directory == ROOT and os.getenv("A2_NODE_MODULES")):
        subprocess.run([command, "ci", "--no-audit", "--no-fund"], cwd=directory, check=True)
    subprocess.run([command, "run", script], cwd=directory, check=True)


def open_dashboard() -> None:
    if not DASHBOARD.is_file():
        raise RuntimeError("尚未生成离线看板，请先运行 python run.py。")
    print(f"正在打开离线看板：{DASHBOARD}", flush=True)
    if os.name == "nt":
        # Hand the original Unicode path to Windows, just like double-clicking the HTML.
        try:
            os.startfile(str(DASHBOARD))
            return
        except OSError as exc:
            print(f"系统打开文件失败，改用浏览器打开：{exc}", file=sys.stderr)
    if not webbrowser.open_new_tab(DASHBOARD.as_uri()):
        raise RuntimeError(f"无法启动浏览器，请手动打开 {DASHBOARD}")


def summary(elapsed: float, browser_checked: bool) -> None:
    result = json.loads((ROOT / "delivery/results.json").read_text(encoding="utf-8"))
    winner = result["winner"]
    base = result["models"]["baseline"]
    model = result["models"][winner]
    policy = model["holdout_policy"]
    print(f"\n发布批次：{result['release']}（{result['training_mode']}，训练 {result['training_n']:,} 笔）")
    chosen = result.get("selected_history", winner) if winner == "history" else winner
    candidates = result.get("candidates", {})
    if candidates:
        files = {path for candidate in candidates.values() for path in candidate["members"]}
        print(f"该批次比较 {len(candidates)} 个方案，拟合 {len(files)} 个模型实例（融合复用成员预测）：")
        for key, candidate in candidates.items():
            label = EXPERIMENT_NAMES.get(key, key)
            print(f"  验证 AUC {candidate['validation']['auc']:.6f} | {label}")
    print(f"基线留出：AUC {base['holdout']['auc']:.6f} | KS {base['holdout']['ks']:.6f} | 成本 {base['holdout_policy']['cost']:,}")
    print(f"推荐模型：{EXPERIMENT_NAMES.get(chosen, chosen)} | 留出 AUC {model['holdout']['auc']:.6f} | "
          f"KS {model['holdout']['ks']:.6f} | 阈值 {model['threshold']:.6f}")
    print(f"审批结果：通过 {policy['passed']:,} 笔（{policy['rate']:.2%}），困难 {policy['pass_bad']:,} 笔，"
          f"坏账率 {policy['bad_rate']:.2%}，成本 {policy['cost']:,}")
    times = result["runtime"]["timings_seconds"]
    publish_seconds = times["strategy_holdout"] + times["profile_and_dashboard"]
    print(f"模型训练记录：{result['training_wall_seconds']:.2f} 秒 | 本次发布：{publish_seconds:.2f} 秒 | 本次总耗时：{elapsed:.2f} 秒")
    outputs = ["private/dashboard.html", "delivery/report.md", "delivery/results.json", "modeling/comparison.md",
               "strategy/decision.md", "strategy/validation-curve.svg", "analysis/population.md", "private/fit", "private/replay"]
    if browser_checked:
        outputs.append("private/browser-audit.json")
    for path in outputs:
        print(ROOT / path)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--sample", "-Sample", action="store_true", help="固定分层抽样 10 万笔训练")
    mode.add_argument("--skip-train", "-SkipTrain", action="store_true", help="使用已有模型刷新报告和看板")
    mode.add_argument("--open-only", action="store_true", help="只打开已有离线看板")
    parser.add_argument("--rebuild-db", action="store_true", help="从七张原始表重建 MySQL 宽表后训练")
    parser.add_argument("--extended", action="store_true", help="增加剪枝 LightGBM、ExtraTrees、CatBoost 和五模型融合")
    parser.add_argument("--rebuild-ui", "-RebuildUi", action="store_true", help="强制重建 Vue 模板")
    parser.add_argument("--skip-browser-test", "-SkipBrowserTest", action="store_true", help="跳过断网浏览器验收")
    parser.add_argument("--no-open", "-NoOpen", action="store_true", help="完成后不打开浏览器")
    args = parser.parse_args(argv)
    if args.extended and (args.open_only or args.skip_train):
        parser.error("--extended 需要训练，不能与 --open-only 或 --skip-train 同用")
    if args.open_only:
        if args.rebuild_db or args.rebuild_ui or args.no_open:
            parser.error("--open-only 不能与重建或 --no-open 同用")
        open_dashboard()
        return
    if args.skip_train and args.rebuild_db:
        parser.error("--rebuild-db 需要重新训练，不能与 --skip-train 同用")

    started = time.perf_counter()
    local = (PRIVATE / "wide.tsv").is_file() and (PRIVATE / "preparation.json").is_file()
    options = []
    if args.skip_train:
        if not local or not (PRIVATE / "fit/validation.json").is_file():
            raise RuntimeError("缺少宽表、准备记录或已训练模型，请先运行 python run.py。")
        options.append("--refresh")
    elif local and not args.rebuild_db:
        options.append("--reuse-local")
    if args.sample:
        options.append("--sample")
    if args.extended:
        options.append("--extended")

    python = resolve_python()
    print(f"使用 Python：{python}", flush=True)
    if args.rebuild_ui or not (ROOT / "dashboard/dist/index.html").is_file():
        print("构建离线看板模板…", flush=True)
        npm(APP, "build")
    if not args.skip_train:
        print("复用本地宽表" if "--reuse-local" in options else "从原始数据重建数据库和宽表", flush=True)
    subprocess.run([python, "-u", "-m", "reproduce", *options], cwd=ROOT, check=True)
    if not args.skip_browser_test:
        print("执行断网浏览器一致性核对…", flush=True)
        npm(ROOT, "test:browser")
    summary(time.perf_counter() - started, not args.skip_browser_test)
    if not args.no_open:
        open_dashboard()
    else:
        print("已指定 --no-open，跳过打开离线看板。")


if __name__ == "__main__":
    if os.name == "nt":
        for stream in (sys.stdout, sys.stderr):
            if isinstance(stream, io.TextIOWrapper):
                stream.reconfigure(encoding="utf-8")
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(f"运行失败：{exc}")
