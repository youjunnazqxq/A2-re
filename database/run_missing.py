"""运行最终 XGBoost 模型的 A–E 五组缺失值对照实验。"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

# Prefer the project launcher over database/run.py, even when run from VS Code.
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from run import resolve_python

LABELS = {
    "A": "数值缺失填 0",
    "B": "中位数填充",
    "C": "中位数填充 + 缺失总数",
    "D": "XGBoost 原生处理",
    "E": "原生处理 + 缺失总数（正式方案）",
}


def write_summary(output: Path, data: dict) -> Path:
    replay = data["mode"] == "prediction_only"
    title = "直接预测" if replay else "重新训练"
    rows = [
        f"# 缺失值五组实验｜{title}",
        "",
        ("保持五个正式模型不变，只改变验证时的输入。" if replay
         else "A–D 各按本组规则训练五折，E 复用五个正式模型。"),
        f"在同一批 {data['validation_n']:,} 笔验证申请上，先按申请平均五折预测，再计算 AUC 和 KS。",
        "",
        "| 组别 | 处理方式 | AUC | KS |",
        "|---|---|---:|---:|",
    ]
    for key, label in LABELS.items():
        scores = data["arms"][key]["validation"]
        rows.append(f"| {key} | {label} | {scores['auc']:.6f} | {scores['ks']:.6f} |")
    rows.extend(["", f"训练记录指纹：`{data['source_run_sha256'][:12]}`。"
                 f"[本次结果]({output.name}) · [分组说明与两轮实验分析](../缺失值五组对照实验报告.md)"])
    path = output.with_suffix(".md")
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--replay-only", action="store_true", help="直接使用已训练的五折模型（默认）")
    mode.add_argument("--retrain", action="store_true", help="重训 A–D 组，E 组复用正式模型")
    parser.add_argument("--output", type=Path, help="另存汇总 JSON，默认保存到 database/output/")
    args = parser.parse_args()

    filename = "missing_final_results.json" if args.retrain else "missing_replay_results.json"
    output = args.output.resolve() if args.output else ROOT / "database/output" / filename
    python = resolve_python()
    command = [python, "-u", "-m", "modeling.missing_final", "--output", output]
    if not args.retrain:
        command.append("--replay-only")
    print("实验模式：", "重新训练 A–D 组" if args.retrain else "直接使用正式模型预测", flush=True)
    print(f"使用 Python：{python}", flush=True)
    result = subprocess.run(command, cwd=ROOT)
    if result.returncode:
        return result.returncode

    data = json.loads(output.read_text(encoding="utf-8"))
    print("\n组别    验证 AUC    验证 KS    缺失处理")
    for key, label in LABELS.items():
        scores = data["arms"][key]["validation"]
        print(f" {key}      {scores['auc']:.6f}    {scores['ks']:.6f}   {label}")
    print(f"结果文件：{output}")
    if args.output is None:
        print(f"本次报告：{write_summary(output, data)}")
    return 0


if __name__ == "__main__":
    if sys.platform == "win32":
        for stream in (sys.stdout, sys.stderr):
            stream.reconfigure(encoding="utf-8")
    try:
        sys.exit(main())
    except (OSError, RuntimeError) as exc:
        sys.exit(f"启动实验失败：{exc}")
