# B1对B2的独立复核表

待真实复核人填写。此表由B2准备证据导航，未填写的项目不代表复核通过，不代签其他成员。

复核人/学号：待填写；复核时间（带时区）：待填写；结论：待填写；B2提交/PR：待实际发布。

已取得的自动证据：`evidence/microservices/B2-241880543/ssh-live-20261201T085721999559Z/`，独立文件复核`cloud-review-20261201-01/review.json`。成功job为`job-b3caf2fc2bba444e8430b12400114f90`，trace为`trace-b8470e90ea8f4ba4994d5372fa2d455a`；target为`1b1b0c4712e67e38c703ef6e310776e0c4ce4cb9`。

| 人工复核项目 | 应核对原件 | 复核结果/问题 |
| --- | --- | --- |
| 四服务真实指标与实际Targets | metrics-*.raw、prometheus-targets.raw、实际页面截图；job为e14-* | 待填写 |
| 三类Grafana查询/数据源 | grafana-dashboard-0.raw、grafana-datasources.raw；专属UID b16-b2-241880543 | 待填写 |
| 任务与同一窗口日志 | job-trace.log 12条、summary.metric_window、四份range-*.raw；job/trace完整一致 | 待填写 |
| MDFixer输入、补丁和复验 | project/incremental/incremental-check.json、repair.json、candidate.patch及final-full/findings.json；eta_cli.o新增defaults.h，最终MISSING=0 | 待填写 |
| 失败观测 | deployment/deployment.json中的negative_probe，422/REPORT_IDENTITY_MISMATCH、Makefile不变、失败计数1 | 待填写 |
| 输入和原服务保留 | source-input-preservation.json、container_switch、原文件哈希与镜像SHA | 待填写 |
| E12与E14入口边界 | 当前E14不单独证明原生E12的DRAFT镜像交接；历史真实E12另有21条执行记录 | 待填写 |
| B1/B3共同义务 | 确认现有集成和故障恢复原件可用；缺当前监控窗口时由B3安排补采；身份拒绝不替代服务中断实验 | 待填写 |
| 代码PR与CI | 发布后核对真实PR、head SHA与B2 workflow结果，草稿/已推送不等于CI成功 | 待填写 |

复核意见与后续动作：待填写。
