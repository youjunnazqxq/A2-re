"""运行正式五折 XGBoost 模型的 A–H 八组缺失值直接预测对照实验。"""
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
    "B": "折内中位数填充",
    "C": "折内中位数填充 + 缺失总数",
    "D": "XGBoost 原生处理",
    "E": "原生处理 + 缺失总数（正式方案）",
    "F": "折内均值 + 类别众数填充",
    "G": "列内越界特殊值填充",
    "H": "客群分组条件中位数填充",
}


def write_summary(output: Path, data: dict) -> Path:
    rows = [
        "# 缺失值八组对照实验｜直接预测",
        "",
        "保持五个正式模型不变，只改变验证输入中对缺失值的处理方式。",
        f"在同一批 {data['validation_n']:,} 笔验证申请上，先按申请平均五折预测，再计算 AUC 和 KS。",
        "",
        "| 组别 | 处理方式 | AUC | KS |",
        "|---|---|---:|---:|",
    ]
    for key, label in LABELS.items():
        scores = data["arms"][key]["validation"]
        rows.append(f"| {key} | {label} | {scores['auc']:.6f} | {scores['ks']:.6f} |")
    rows.extend([
        "",
        f"训练记录指纹：`{data['source_run_sha256'][:12]}`。"
        f"[本次结果]({output.name}) · [实验说明与结果分析](../缺失值五组对照实验报告.md)",
    ])
    path = output.with_suffix(".md")
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return path


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="另存汇总 JSON，默认保存到 database/output/")
    args = parser.parse_args()

    output = args.output.resolve() if args.output else ROOT / "database/output/missing_replay_results.json"
    python = resolve_python()
    command = [python, "-u", "-m", "modeling.missing_final", "--output", output]
    print("实验模式：直接使用五个正式模型预测（A–H 八组）", flush=True)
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
