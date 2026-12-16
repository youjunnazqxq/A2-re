"""Shared segmentation definitions for the full population and final holdout."""
from math import sqrt

import numpy as np
import pandas as pd

DIMENSIONS = {
    "income": ("收入", "申请主表 AMT_INCOME_TOTAL，原表金额单位；≤10 万、(10 万, 20 万]、(20 万, 30 万]、>30 万；缺失归未知。"),
    "job": ("职业", "申请主表 OCCUPATION_TYPE 原类别；空值归未知。"),
    "external": ("外部评分", "申请主表 EXT_SOURCE_2；≤0.25、(0.25, 0.50]、(0.50, 0.75]、>0.75；缺失归未知。"),
    "bureau": ("历史征信账户", "申请前可见征信账户数为 0 归无可见征信账户；有可见记录的归另一组。"),
}


def dimensions(df: pd.DataFrame) -> pd.DataFrame:
    income = pd.cut(df.AMT_INCOME_TOTAL, [-np.inf, 100000, 200000, 300000, np.inf],
                    labels=["≤10万", "10万–20万", "20万–30万", ">30万"])
    ext = pd.cut(df.EXT_SOURCE_2, [-np.inf, .25, .5, .75, np.inf],
                 labels=["≤0.25", "0.25–0.50", "0.50–0.75", ">0.75"])
    return pd.DataFrame({
        "income": pd.Series(income, index=df.index, dtype="string").fillna("未知"),
        "job": df.OCCUPATION_TYPE.astype("string").fillna("未知"),
        "external": pd.Series(ext, index=df.index, dtype="string").fillna("未知"),
        "bureau": np.where(df.has_bureau == 1, "有可见征信账户", "无可见征信账户"),
    }, index=df.index)


def wilson(bad: int, n: int) -> tuple[float, float]:
    p, z = bad / n, 1.96
    scale = 1 + z * z / n
    center = (p + z * z / (2 * n)) / scale
    half = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / scale
    return max(0, center - half), min(1, center + half)


def summarize(grouped: pd.DataFrame, column: str) -> list[dict]:
    rows = []
    for name, group in grouped.groupby(column, sort=True):
        bad, n = int(group.TARGET.sum()), len(group)
        lo, hi = wilson(bad, n)
        rows.append(dict(group=str(name), n=n, bad=bad, rate=bad / n, lo=lo, hi=hi))
    if sum(r["n"] for r in rows) != len(grouped):
        raise ValueError(f"Incomplete segmentation: {column}")
    return rows


def profile(data: pd.DataFrame) -> dict[str, list[dict]]:
    grouped = dimensions(data).assign(TARGET=data.TARGET)
    return {key: summarize(grouped, key) for key in DIMENSIONS}


def population_report(groups: dict[str, list[dict]], n: int, release: str) -> str:
    out = [
        "# 全量申请分层画像",
        "",
        f"数据版本：契约 v1；发布批次：`{release}`。范围：主表全部 **{n:,}** 笔带标签申请，包含三组。",
        "各表每行以本组申请数为分母，分子为标签 1 笔数。各维度独立分组，不能跨维度累加。",
        "区间为 Wilson 95% 二项比例区间（z=1.96，代入各组标签 1 笔数和总数），"
        "用来表示组内比例的估计不确定性；小组区间通常更宽。不进行多重比较，也不据此作因果推断。",
        "这些是全量描述，独立留出成绩见[设计报告](../delivery/report.md)。",
    ]
    comparisons = {
        "income": ("≤10万", ">30万"),
        "job": ("Laborers", "Managers"),
        "external": ("≤0.25", ">0.75"),
        "bureau": ("无可见征信账户", "有可见征信账户"),
    }
    for key, (title, rule) in DIMENSIONS.items():
        rows = groups[key]
        out.extend(["", f"## {title}", "", rule, "",
                    "| 组别 | 申请数 | 标签 1 笔数 | 还款困难率 | Wilson 95% 区间 |",
                    "| --- | ---: | ---: | ---: | ---: |"])
        for row in rows:
            out.append(f"| {row['group']} | {row['n']:,} | {row['bad']:,} | {row['rate']:.2%} | "
                       f"{row['lo']:.2%}–{row['hi']:.2%} |")
        out.extend(["", f"分组笔数合计 {sum(row['n'] for row in rows):,}，全集 {n:,}。"])
        by_name = {r["group"]: r for r in rows}
        a, b = (by_name[name] for name in comparisons[key])
        gap = (a["rate"] - b["rate"]) * 100
        out.append(f"{a['group']}（{a['n']:,} 笔）为 {a['rate']:.2%}，"
                   f"{b['group']}（{b['n']:,} 笔）为 {b['rate']:.2%}；"
                   f"前者较后者{'高' if gap >= 0 else '低'} {abs(gap):.2f} 个百分点。")
    return "\n".join(out) + "\n"
