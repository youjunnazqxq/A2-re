# A2-re｜消费信贷申请数据工程

从七张 Home Credit CSV 在本地 MySQL 生成可复算的申请级宽表。范围仅含带标签的申请；交付到数据工程为止。

**首次读表：** [原始七表与关联键说明](原始七表与关联键说明.md)逐表解释数据内容、关键键和业务粒度；[申请级宽表聚合过程](申请级宽表聚合过程.md)说明各组特征怎样计算并拼接；[申请级宽表缺失值处理](申请级宽表缺失值处理.md)解释 `NULL`、`0` 与特殊值的处理规则，并提供复查 SQL。

**查字段：** [申请级宽表字段字典](申请级宽表字段字典.md)逐列说明 139 个字段的来源、生成方式、缺失与例外；[构建时生成的字典](evidence/dictionary.md)保留赛题原文释义和工程记录。

**审查顺序：** 先看[验收报告](evidence/report.md)和[数据契约](contract-v1.md)，再看[实际表结构](evidence/schema.sql)及[六组汇总 SQL](history.sql)。[清洗和验收记录](evidence/validation.json)与[数据版本及行数](evidence/imports.json)只含汇总信息。

```mermaid
flowchart LR
  A[带标签申请主表] --> W[申请级宽表：每笔申请一行]
  B[征信账户] --> BA[申请的历史账户数与最近授信日]
  BM[征信月记录] --> M[每个账户的月状态]
  B -->|账户键| MB[申请的月状态账户数]
  M -->|账户键| MB
  P[历史申请] --> PS[申请及拒绝次数]
  POS[POS 月度表现] --> OS[贷款数与最大逾期天数]
  C[信用卡月度表现] --> CS[账户数与最近月使用率]
  I[付款明细] --> IP[按贷款、计划版本、期次归并] --> IS[到期与确认足额期数]
  BA & MB & PS & OS & CS & IS -->|按本次申请键左连接| W
```

|查看对象|一行代表什么|连接或用途|
|---|---|---|
|de1_raw_application_train|一笔本次申请|最终左连接的起点|
|de1_raw_bureau / de1_raw_bureau_balance|征信账户 / 账户的月度状态|先经 SK_ID_BUREAU 归到一个账户|
|de1_raw_previous_application|一笔历史申请|只使用申请前的历史决定|
|de1_raw_pos_cash_balance / de1_raw_credit_card_balance|历史贷款或卡账户的月度表现|两表分别计算，不互连明细|
|de1_raw_installments_payments / de1_w_periods|付款明细 / 一个可识别的到期期次|按历史贷款、计划版本、期次归并，再累计申请前付款|
|de1_application_v1|一笔本次申请|原主表字段和六组历史特征；键、标签不入模|

**缺失值五组对照实验**：在 VS Code 打开 [run_missing.py](run_missing.py) 点击运行，或在 `A2-re/database` 目录执行以下命令。需要已有全量五折 XGBoost 模型和配套数据，启动器会自动查找 Python 环境。

```powershell
python run_missing.py             # 默认直接用正式模型预测
python run_missing.py --retrain   # 重训 A–D 组，E 组复用正式模型
```

详见[缺失值五组对照实验报告](缺失值五组对照实验报告.md)，包含 A–E 分组、两轮实验流程、结果分析和答辩示例。两种模式都会打印验证 AUC、KS，默认在 `output/` 下分别生成 `missing_replay_results`（直接预测）和 `missing_final_results`（重训）的 JSON 和 Markdown 摘要。指定 `--output` 时只另存 JSON。

**一条命令从头重建宽表**。在项目根目录的 PowerShell 里运行：

```powershell
.\A2-re\.venv\Scripts\python.exe .\A2-re\database\run.py
```

如果已经在 `A2-re/database/` 目录，直接运行 `..\.venv\Scripts\python.exe run.py`。先准备 Python 3.11+、[MySQL Server 8.0](https://dev.mysql.com/downloads/mysql/8.0.html)，并将七张原始 CSV 和赛题列说明 `HomeCredit_columns_description.csv` 放进 [data/](../data/)。脚本会先检查输入，不安装软件，也不下载课程数据。若 MySQL 装在非标准位置且没有加到 PATH，可加 `--mysql-bin 'D:\MySQL\bin'`；也可通过 `--python` 指定其他 Python 3.11+ 可执行文件。

首次没有本机配置时，[setup_mysql.py](setup_mysql.py)在当前 Windows 用户的 `%LOCALAPPDATA%\A2-MySQL` 建立独立实例，选择 `3307` 到 `3317` 中可用的端口，只监听 `127.0.0.1`，并自动创建 `a2_re` 和限权账号 `a2_course`。随机密码保存在同目录受限的 `client.cnf` 和 `admin.cnf` 中，不显示在终端。已有 `client.cnf` 时复用其配置。只想配置及启动数据库、暂不构建时，可在 `database` 目录运行 `..\.venv\Scripts\python.exe setup_mysql.py`。在同一终端运行 `..\.venv\Scripts\python.exe mysql_ctl.py status` 可查看连接的库和端口。

导入程序逐批读取 CSV，将空字段转为 SQL `NULL`，并记录文件哈希、核对行数。原始表未变时可以复用，历史聚合和验收仍会重跑。最终命令成功后，在 `a2_re.de1_application_v1` 查看宽表。构建中断后可重跑；同一个库不要同时执行两次构建，也不要手改 `de1_` 系列表。

构建并验收通过后，脚本最后把已发布宽表导出到 `database/output/wide.tsv`。它和训练阶段生成的 `private/wide.tsv` 使用同一种格式：UTF-8 编码，以制表符分列，首行是字段名，按申请键排序，SQL `NULL` 写作 `NULL`。在 Excel 中可使用「数据 → 从文本/CSV」，把分隔符选为制表符；查看文件无需连接数据库。只导出现有宽表时，在项目根目录执行 `.\A2-re\.venv\Scripts\python.exe .\A2-re\database\run.py --export-only`，无需重新聚合。导出校验通过后才会替换旧 TSV。逐笔宽表按[课程数据使用范围](../governance/README.md)管理，输出目录不提交到 Git。

构建会显示各组聚合、候选表组装和验收的耗时。分期按申请键分批排序归并，各批共用一个 MySQL 连接。候选表写入时直接建立主键；验收合并同表的多项计数，信用卡账户月查重按原分组键排序检查。独立复算和发布条件仍按 v1 数据契约执行。

**可选：使用你已配置的 MySQL 实例。** 先由数据库管理员准备 `a2_re`，给课程账号仅授该库的 `SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, DROP, INDEX, CREATE TEMPORARY TABLES` 权限。将实际连接参数写到 `%LOCALAPPDATA%\A2-MySQL\client.cnf`，例如：

```ini
[client]
protocol=TCP
host=127.0.0.1
port=3307
user=COURSE_ACCOUNT
password=LOCAL_COURSE_PASSWORD
```

如果提示配置目录非空但缺少 `client.cnf`，脚本会保留现有文件。先确认这是旧实例还是失败的首次配置：旧实例应恢复它原有的连接参数；确认只是失败的首次配置、里面没有要保留的数据库后，可把该目录改名留作备份，再重跑。MySQL 启动日志也在该目录。

**答辩演示**：先展示验收记录中的宽表总行数、唯一键数和丢失申请数，再运行下面的命令。第二个结果把同一批申请的月记录行数、原始明细独立数出的账户数和宽表账户数放在一起。后两个数应一致。最后用验收记录里的分期案例解释为什么申请后付的 60 不能算进本次特征。

```powershell
Get-Content -Raw -Encoding UTF8 .\demo.sql | mysql "--defaults-file=$env:LOCALAPPDATA\A2-MySQL\client.cnf" --database=a2_re --table
python verify.py
```

全部历史字段的独立复算见 [recompute.sql](recompute.sql)，由验收脚本代入表名。质量日志中 excluded 记录时间或关键字段不满足条件的原始行数；unevaluable 记录不宜判定付清状态的期数，不代表逾期期数。公开演示只使用汇总结果。
