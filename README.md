# A2-re｜消费信贷违约预测与模拟审批

用同一批最终留出申请比较报告推荐与现场试算，解释收紧审批会少通过多少笔申请，其中有多少笔后来出现还款困难。

- [设计报告与正式成绩](delivery/report.md)，[六岗交付索引](delivery/README.md)，[最终交付包（`output/`）](output/)，[实测一致性核对](dashboard/reconciliation.md)
- [全量申请画像](analysis/population.md)，[验证组模型对照](modeling/comparison.md)，[阈值推导](strategy/decision.md)
- [数据工程契约与验收](database/README.md)，[课程资料与数据使用边界](governance/README.md)

## 一键运行

在 VS Code 打开 [A2-re/run.py](run.py) 点击运行，或在 `A2-re` 目录执行 `python run.py`。[database/run.py](database/run.py) 仅负责数据库阶段。

默认复用 `private/wide.tsv` 和 `private/preparation.json`；缺少其中任一文件时先从七表重建。随后全量训练、回放策略、更新报告和离线看板、执行断网浏览器验收，成功后打开看板。全量训练超过 20 分钟时自动切换到 10 万笔分层抽样。再次训练会更新本机模型和报告。

| 命令 | 用途 |
| --- | --- |
| `python run.py` | 默认训练：主表基线、全特征 LightGBM、剪枝 XGBoost、两模型加权融合 |
| `python run.py --extended` | 扩展训练：另加剪枝 LightGBM、LightGBM ExtraTrees、CatBoost 和五模型等权、加权融合 |
| `python run.py --extended --sample` | 用固定的 10 万笔训练样本比较全部 9 个方案 |
| `python run.py --rebuild-db` | 从原始 CSV 和 MySQL 重建并运行全部步骤 |
| `python run.py --sample` | 直接使用 10 万笔训练样本，适合快速演练 |
| `python run.py --skip-train` | 复用已有模型，刷新报告和看板并验收 |
| `python run.py --skip-train --rebuild-ui` | 前端修改后重新编译并刷新 |
| `python run.py --open-only` | 只打开已有看板，不需要训练依赖或数据库 |

终端和[验证对照](modeling/comparison.md)列出各方案的验证 AUC。扩展训练耗时更长，仍使用 20 分钟超时降载规则。两种模式共用模型与报告目录；`--skip-train` 复用上次训练，不能与 `--extended` 同用。

可加 `--no-open` 禁止最后自动打开浏览器，或加 `--skip-browser-test` 跳过浏览器核对。入口依次检查 `.venv`、`private/check-env` 和当前 Python。构建 Vue 模板和执行浏览器核对需要 Node.js 20+ 和 npm；相应目录缺少 `node_modules` 时会运行 `npm ci`。只查看已有结果也可直接双击 `private/dashboard.html`，不需要 Python 或网络。该文件按 L3 管理，不进 Git。

## 从七表重建并复现

在 Windows、Python 3.11 和 MySQL Server 8.0 环境运行。让 `mysql.exe` 可从 PATH 找到，并在 [data/](data/) 准备七张原始表和赛题列说明。首次运行会按[数据库说明](database/README.md)自动配置本机课程库；已有配置则复用。CSV 按[导入记录](database/evidence/imports.json)核对 SHA‑256；原始表没有变动时，导入步骤复用已经核验的副本，历史聚合、宽表和验收仍会重跑。

```powershell
cd A2-re
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
python run.py --rebuild-db
```

完整复现依次重建并验收宽表、导出、生成[建模补充表](modeling/history-contract.md)、固定拆分、拟合基线和工程候选、按验证结果锁定、评分留出，再发布面板及报告。补充表由 DuckDB 读取本项目固定的原始文件，匹配来源及构建哈希时复用缓存。Windows 入口把生成物目录限于当前操作者和本机管理账号。不要并发启动两个复现任务。已有验收宽表可用 `python -m reproduce --reuse-wide` 跳过数据库重建；`--fit-only` 在验证完成时停下；`python -m reproduce --refresh` 从保存的宽表、补充表、固定拆分、模型与验证评分生成阈值回放、面板和报告，无需连数据库或重新拟合。依赖版本、数据版本、拆分哈希和阶段耗时见[发布回执](delivery/results.json)。

业务与复现检查，从 A2-re 目录运行：

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pyright --pythonpath .\.venv\Scripts\python.exe
npm ci
npm run test:browser
```

浏览器验收需要 Node.js 20+ 和当前发布的私有面板。Windows 默认用本机 Edge；非 Windows 先运行 `npx playwright install chromium`。已有 Playwright 安装可以把 `A2_NODE_MODULES` 指向其 `node_modules`，再直接运行 `node --test tests/browser.test.cjs`。浏览器在离线模式运行，核对结果写到私有目录，不包含原始申请键。
