"""Course reports from the locked aggregate release receipt."""
from html import escape
from pathlib import Path

import pandas as pd

from dashboard.export import MODEL_NAMES
from modeling.names import EXPERIMENT_NAMES


def pct(value: float | None) -> str:
    return "无有效分母" if value is None else f"{value:.2%}"


def cut(value: float) -> str:
    return "−1（全部未通过）" if value < 0 else repr(value)


def boundary(release: dict) -> str:
    mode = ("全量拟合：使用固定训练组全部申请" if release["training_mode"] == "full"
            else "分层抽样：固定训练组内抽样 100,000 笔，两版共用抽样集合")
    return f"发布批次：`{release['release']}`；{mode}（{release['training_n']:,} 笔）。"


def approval_cap(release: dict) -> float:
    terms = release["lock"]
    return terms["cap_numerator"] / terms["cap_denominator"]


def model_comparison(release: dict) -> str:
    lines = [
        "# 第 3 次课｜同一验证组的模型对照", "", boundary(release), "",
        f"整体验证组 **{release['split']['validation']['n']:,}** 笔，使用两版未四舍五入的验证 AUC 择优，完全相同取主表基线。",
        "", "| 模型 | 验证 AUC | 验证 KS | 编码后特征 | 最佳树数 | 拟合耗时（秒） |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for key, model in release["models"].items():
        metrics = model["validation"]
        lines.append(f"| {MODEL_NAMES[key]} | {metrics['auc']:.6f} | {metrics['ks']:.6f} | "
                     f"{model['features']} | {model['trees']} | {model['fit_seconds']:.2f} |")
    models = release["models"]
    delta = models["history"]["validation"]["auc"] - models["baseline"]["validation"]["auc"]
    seconds = models["history"]["fit_seconds"] - models["baseline"]["fit_seconds"]
    lines.extend(["", f"锁定 **{MODEL_NAMES[release['winner']]}**。工程版相对基线的验证 AUC 变化为 "
                       f"{delta:+.6f}，拟合耗时变化为 {seconds:+.2f} 秒；按预先约定的 AUC 规则选择。"
                       "0.75 与 0.78 均为课程参照，不是实测值。最终留出不参与本页评价或选择。",
                  ""])
    if "candidates" in release:
        selected = release["selected_history"]
        lines.extend([
            "工程特征版从以下候选中按验证 AUC 选择；工程候选未逐一查看最终留出。",
            "", "| 工程候选 | 验证 AUC | 验证 KS | 编码后特征 | 最佳树数 |",
            "| --- | ---: | ---: | ---: | ---: |",
        ])
        for key, model in release["candidates"].items():
            if key != "baseline":
                chosen = "（锁定）" if key == selected else ""
                label = EXPERIMENT_NAMES.get(key, key)
                lines.append(f"| {label}{chosen} | {model['validation']['auc']:.6f} | "
                             f"{model['validation']['ks']:.6f} | {model['features']} | {model['trees']} |")
        lines.extend(["", "融合候选复用各 5-Fold 成员模型预测，权重仅在训练集折外预测（OOF）上优化；树数和拟合耗时以成员总计列示。", ""])
    lines.append("输入和复跑见[模型卡](README.md)。")
    return "\n".join(lines) + "\n"


def policy_report(release: dict) -> str:
    terms = release["lock"]
    cap = f"{approval_cap(release):.0%}"
    costly, other = terms["pass_bad_cost"], terms["reject_good_cost"]
    lines = [
        "# 阈值推导与全量通过否决", "", boundary(release), "",
        "标签 1 为还款困难。风险分数 ≤ 阈值即通过。按从小到大的不同分数分块累计，不拆同分；"
        f"另列 −1 表示全拒。每个可达到的名单只需一个代表阈值。用整数计算 {terms['cap_denominator']} × 通过数 "
        f"≤ {terms['cap_numerator']} × 验证组笔数，然后按模拟总成本升序、通过数降序选择。",
        f"成本 = {costly} × 通过的困难申请 + {other} × 未通过的非困难申请。"
        f"{cap} 和 {costly}∶{other} 是项目的课堂假设，只应用于整体验证组选阈值。", "",
        "| 模型 | 阈值方案 | 阈值 | 通过笔数 | 通过率 | 通过的困难笔数 | 通过组坏账率 | 未通过非困难笔数 | 模拟总成本 |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for key, model in release["models"].items():
        accepted, all_pass = model["validation_policy"], model["all_pass_validation"]
        for name, item in (("锁定", accepted), ("全量通过（否决）", all_pass)):
            lines.append(f"| {MODEL_NAMES[key]} | {name} | {cut(item['threshold'])} | {item['passed']:,} | "
                         f"{pct(item['rate'])} | {item['pass_bad']:,} | {pct(item['bad_rate'])} | "
                         f"{item['reject_good']:,} | {item['cost']:,} |")
    lines.append("")
    for key, model in release["models"].items():
        lines.append(f"- {MODEL_NAMES[key]}：共 {model['candidate_n']:,} 个候选（含全拒），完整表 "
                     f"`private/replay/{key}_candidates.csv`。全量通过为 100%，高于 {cap}，即使调高或调低成本权重也不能"
                     "在默认上限内入选。")
    lines.extend(["", "横轴为验证模拟通过率，纵轴为验证通过组坏账率。圆点为各自锁定阈值；全拒没有有效坏账分母，故不画点。",
                  f"竖虚线是验证组 {cap} 约束；最终留出通过率即使越过它也不回调。", "",
                  "![两版验证组通过率与通过组坏账率取舍曲线](validation-curve.svg)"])
    return "\n".join(lines) + "\n"


def validation_chart(release: dict, out: Path) -> str:
    rows = {k: pd.read_csv(out / f"{k}_candidates.csv").dropna(subset=["bad_rate"]) for k in MODEL_NAMES}
    ceiling = max(.10, max(float(frame.bad_rate.max()) for frame in rows.values()))
    def x(rate: float) -> float:
        return 62 + 575 * rate

    def y(rate: float) -> float:
        return 260 - 225 * rate / ceiling

    svg = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 660 315" role="img" '
           'aria-label="验证组两版模型的模拟通过率与通过组坏账率曲线" font-family="Segoe UI, Microsoft YaHei, sans-serif">',
           '<rect width="660" height="315" fill="#fff"/>']
    for div in range(5):
        frac = div / 4
        svg.append(f'<path d="M62 {y(ceiling*frac):.2f}H637" stroke="#dbe3dc"/>'
                   f'<text x="55" y="{y(ceiling*frac)+4:.2f}" text-anchor="end" font-size="12">{ceiling*frac:.1%}</text>'
                   f'<text x="{x(frac):.2f}" y="279" text-anchor="middle" font-size="12">{frac:.0%}</text>')
    svg.append(f'<path d="M{x(approval_cap(release)):.2f} 35V260" stroke="#87552f" stroke-dasharray="5 4"/>')
    for pos, (key, color) in enumerate(zip(MODEL_NAMES, ("#126f55", "#a04c1d"), strict=True)):
        frame = rows[key]
        sampled = frame.iloc[::max(1, len(frame) // 1400)]
        points = list(zip(sampled.rate, sampled.bad_rate, strict=True))
        points.append((float(frame.rate.iloc[-1]), float(frame.bad_rate.iloc[-1])))
        coords = " ".join(f"{x(rate):.2f},{y(bad_rate):.2f}" for rate, bad_rate in points)
        svg.append(f'<polyline points="{coords}" fill="none" stroke="{color}" stroke-width="2"/>')
        target = release["models"][key]["validation_policy"]
        if target["bad_rate"] is not None:
            svg.append(f'<circle cx="{x(target["rate"]):.2f}" cy="{y(target["bad_rate"]):.2f}" r="5" '
                       f'fill="{color}" stroke="white"/>')
        left = 135 + pos * 215
        svg.append(f'<path d="M{left} 301h20" stroke="{color}" stroke-width="3"/>'
                   f'<text x="{left+27}" y="305" font-size="13">{escape(MODEL_NAMES[key])}</text>')
    return "\n".join([*svg, "</svg>"]) + "\n"


def report(receipt: dict) -> str:
    winner = receipt["winner"]
    recommended = receipt["models"][winner]["holdout_policy"]
    n = recommended["n"]
    bad = recommended["pass_bad"] + recommended["reject_bad"]
    all_pass_cost = bad * receipt["lock"]["pass_bad_cost"]
    auc = receipt["models"][winner]["holdout"]["auc"]
    lines = [
        "# A2-re｜消费信贷违约预测与模拟审批设计报告", "",
        boundary(receipt), "",
        f"同一批 **{n:,}** 笔最终留出申请上，报告推荐 **{MODEL_NAMES[winner]}**，"
        f"阈值 **{cut(recommended['threshold'])}**。相比对照情景“留出全量通过”，推荐策略少通过 "
        f"**{n-recommended['passed']:,}** 笔，其中少通过 **{recommended['reject_bad']:,}** 笔还款困难申请，"
        f"同时也少通过 **{recommended['reject_good']:,}** 笔非困难申请。",
        f"按课堂权重，全量通过成本 {all_pass_cost:,} 单位，推荐 {recommended['cost']:,} 单位，"
        f"推荐相对差额 {recommended['cost'] - all_pass_cost:+,} 单位。两种情景成本打平时，"
        + (f"困难申请通过成本约为非困难申请未通过成本的 {recommended['reject_good']/recommended['reject_bad']:.2f} 倍；"
           "高于该比值时，在这批留出样本上收紧更省。" if recommended["reject_bad"] else
           "没有少通过困难申请，两种情景不因提高困难申请通过成本而拉开这一项差距。"),
        "", f"推荐模型最终留出 AUC **{auc:.6f}**，**{'达到' if auc >= .78 else '未达到'}课程基准 0.78**。"
        "0.75 为课程给出的 one-hot 基线参考；本报告所列主表基线来自本次实测。",
        "", "## 数据与拆分", "",
        "使用契约 v1 宽表，主表全保留；不同历史表独立按申请时点聚合，再左连接。"
        "数据工程验收覆盖全量行数和集合、固定 64 笔独立复算、零与未知的边界案例。详见[工程验收](../database/evidence/report.md)。",
        f"固定种子 {receipt['seed']}，按标签分层，训练 70%、验证 15%、最终留出 15%。"
        "先排序申请键再拆分；三组互斥且并集为全部带标签申请。拆分文件 SHA‑256："
        f"`{receipt['split_sha256']}`。",
        "", "| 集合 | 申请数 | 标签 1 笔数 | 用途 |", "| --- | ---: | ---: | --- |",
    ]
    for key, title, role in (("train", "训练", "拟合模型与编码"), ("validation", "验证", "早停、选择模型与阈值"),
                             ("holdout", "最终留出", "独立验收与三页面板")):
        split = receipt["split"][key]
        lines.append(f"| {title} | {split['n']:,} | {split['bad']:,} | {role} |")
    lines.extend(["", "收入、职业、外部评分的[全量分层画像](../analysis/population.md)包括样本量和 Wilson 区间，"
                  "用于描述群体差异。发布回执和面板另列最终留出组，两个口径不能混用。",
                  "", "## 最终留出独立验收", "",
                  "模型按[验证 AUC](../modeling/comparison.md)选定，阈值按[验证成本和上限](../strategy/decision.md)分别锁定后才计算下表。"
                  "两版均按各自固定阈值判定，风险低于或等于阈值才通过。留出的模拟通过率仅用于观察。",
                  "", "| 模型 | AUC | KS | 阈值 | 通过笔数 | 模拟通过率 | 通过的困难笔数 | 通过组坏账率 | 模拟总成本 |",
                  "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |"])
    for key, model in receipt["models"].items():
        stats, item = model["holdout"], model["holdout_policy"]
        lines.append(f"| {MODEL_NAMES[key]} | {stats['auc']:.6f} | {stats['ks']:.6f} | {cut(item['threshold'])} | "
                     f"{item['passed']:,} | {pct(item['rate'])} | {item['pass_bad']:,} | {pct(item['bad_rate'])} | {item['cost']:,} |")
    lines.extend(["", "| 模型 | 通过／标签 0 | 通过／标签 1 | 未通过／标签 0 | 未通过／标签 1 |",
                  "| --- | ---: | ---: | ---: | ---: |"])
    for key, model in receipt["models"].items():
        item = model["holdout_policy"]
        lines.append(f"| {MODEL_NAMES[key]} | " + " | ".join(f"{item[c]:,}" for c in
                     ("pass_good", "pass_bad", "reject_good", "reject_bad")) + " |")
    lines.extend(["", "换算成本时，真实标签只在离线回放使用。模型用于历史赛题样本的排序，随机留出不是跨时间或跨人群验证；"
                  "风险分数未作概率校准，模拟成本不代表真实金额，不能用于授信。"
                  "组间关联、单笔历史事实和模型分数不能证明还款困难的原因。",
                  "", "## 复现与交付", ""])
    runtime = receipt["runtime"]
    if "model_history" in receipt:
        history = receipt["model_history"]
        selected_label = EXPERIMENT_NAMES.get(receipt["selected_history"], receipt["selected_history"])
        lines.append(f"工程候选输入使用原始六张历史表生成的独立建模补充表，含 {history['fields']} 个聚合字段。"
                     f"按验证 AUC 锁定「{selected_label}」。"
                     "口径和对照见[模型卡](../modeling/README.md)和[验证对照](../modeling/comparison.md)。")
    lines.append(f"环境：Python {runtime['python']}、MySQL {runtime['mysql']}、LightGBM "
                 f"{runtime['dependencies']['lightgbm']}。训练子进程实测 {receipt['training_wall_seconds']:.2f} 秒；"
                 "各版拟合耗时见[模型对照](../modeling/comparison.md)。"
                 "数据库、导出、策略回放、面板生成耗时及七表哈希见[机器可读回执](results.json)。")
    lines.append("答辩入口、访问要求、两种复现命令、六岗证据及人工待办见[交付索引](README.md)。"
                 "报告以此发布批次为准；考核须使用同批页面和评分。")
    return "\n".join(lines) + "\n"
