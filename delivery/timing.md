# 训练耗时核对｜批次 e84c16518f39c308

设计报告和岗位任务包沿用归档运行的实测值。本机复跑是另一次执行，计时不能作为模型是否相同的判据。

- 归档：项目根目录的 A2-re-不含数据.zip 内 A2-re/delivery/results.json。
- 复跑：[本机回执](results.json)。表中列出本次核对时的读数，后续运行会刷新本机文件。

| 计时对象 | 归档（秒） | 本机复跑（秒） |
| --- | ---: | ---: |
| A 主表 LightGBM | 4.16 | 3.45 |
| B 工程 LightGBM | 139.70 | 129.58 |
| C 工程 XGBoost | 117.66 | 114.20 |
| D 双模型融合 | 257.36 | 243.77 |
| 全量训练子进程 | 284.07 | 269.32 |

前四行取 candidates 下各方案的 fit_seconds；末行单独读取 training_wall_seconds。融合方案复用基模型，不能将四行相加作为总时长。两次均低于课程要求的 1,200 秒。

两份回执的 release、split_sha256、decision_sha256、holdout_sha256、lock 和 candidate_file_sha256 一致。四个 candidates 对象除 fit_seconds 外逐项相同。核验模型结果时应比较这些字段，整份回执会因计时不同而具有不同的文件指纹。
