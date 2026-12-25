# 数据使用登记与分级

| 登记项 | 依据与状态 |
| --- | --- |
| 来源 | [Kaggle：Home Credit Default Risk](https://www.kaggle.com/competitions/home-credit-default-risk/data)。A‑2 选题卡指定此来源、带标签主表和六张历史表。课程快照逐表行数和 SHA‑256 见 [导入记录](../database/evidence/imports.json)。无标签测试集和提交模板不参与本版。 |
| 课程依据 | 《商业数据分析项目实践-学生选题卡》A‑2、《大纲附录》B.1／B.3。支持教学任务与授权登记要求。 |
| 竞赛规则接受凭证（已归档） | 2026-12-19 已核验[竞赛规则](https://www.kaggle.com/competitions/home-credit-default-risk/rules)页显示 `You have accepted the rules for this competition. Good luck!`（赛题 `Home Credit Default Risk`）。正式归档单见 `A2-re/private/governance/数据来源授权登记与凭证归档单-小组3.pdf`，原始截图为同目录 `kaggle-rules-accepted-2026-12-19.jpg`（SHA-256 前 16 位：`b2789697b1c9b494`），不随代码发布。本项目仅保留 Kaggle 竞赛规则接受凭证作为数据授权依据。 |
| 使用范围 | 仅在本机做课程分析、复现及教学展示；不作为实际授信，不将明细交给第三方或发布到网站。公开版本只展示允许披露的汇总。 |
| 分级与留存 | 七表、宽表、拆分键、逐笔评分与标签、模型和含明细的 HTML 至少按 L3 管理；外部信用评分原值按 L4 管理，混合资产从高。项目结束后 30 日内清除全部本地副本。报告与核对结果只列汇总。 |

组内演示由操作者在有权限的机器上打开 `private/dashboard.html`。Windows 复现入口限制发布目录访问权限，默认只允许复现操作者、SYSTEM 和本机管理员，申请明细文件继承该规则。检查命令为 `Get-Acl -LiteralPath .\private\dashboard.html`。使用受控的本地数据目录和仅本机监听的课程数据库；站点没有账号系统，不能用隐藏链接代替访问控制。组内投屏无需复制文件；复制或截图视为再分发。

最少展示字段：发布内流水号（页面不含原始申请键）、分层类别、风险分数、当前阈值、审批结果，详情最多列可见征信账户数、有效决定中的历史拒绝占比、可识别的已到期期数，标签置于“事后回看”（矩阵的标签分类用于对账）。不展示性别、年龄、收入金额或付款明细。数据文件含两版评分和实际标签，操作者自管文件访问。未建公开站点。

## 实际修正

申请主表 `DAYS_EMPLOYED=365243` 是源表保留的特殊值，不能当作就业天数。宽表将该值置 `NULL`，原 CSV 和数据库原始层不变；[验收记录](../database/evidence/validation.json)核对 **55,374** 笔置空、其余主表行无契约外变动、无增删申请。模型原样使用未知，不将它解释为零天。另一条修正见[拒绝占比精度记录](../database/evidence/corrections.md)。
