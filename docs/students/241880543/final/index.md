# B16/B2 期末交付记录

负责人：李敏君 / 241880543。当前代码和原件以本仓库为准；旧ZIP为各自生成时的快照。

## 最新云端验证：2026-12-01 16:57（北京时间）

**AUTOMATED_CHECKS_PASSED，failed_checks为空。** 真实ETA项目已完成五阶段，四目标UP、三面板/数据源、四份指标、四类范围查询及完整任务日志全部通过。原件为 `evidence/microservices/B2-241880543/ssh-live-20261201T085721999559Z/`，独立只读复核为 `evidence/microservices/B2-241880543/cloud-review-20261201-01/review.json`；124份manifest文件哈希及传输ZIP哈希一致。

- job：`job-b3caf2fc2bba444e8430b12400114f90`；trace：`trace-b8470e90ea8f4ba4994d5372fa2d455a`。
- base：`adf19dc421c99eb44f9be2d2fcc8f2addbd89318`；target：`1b1b0c4712e67e38c703ef6e310776e0c4ce4cb9`。
- 实际使用目标提交中已声明的e12-profile.json，SHA256为`b7d37051c32c3ddb7d5fc6d4f740290bfc3782d4768cbb19856211db4330ec07`，没有选择教学替代输入。
- MD为eta_cli.o缺少defaults.h；补丁增加该依赖，SHA256为`02c5087bea9a505a77f83a2fd7955419db8c0a9aa193337a9f26aaa79a8795f0`；验证6项检查均通过，输出eta_seconds=13，修改头文件后的期望/实际均为eta_seconds=20，最终MISSING为0。
- 成功任务有12条关联事件。累计结束调用：BuildChecker3、DRAFT1、EChecker1、MDFixer2；MDFixer包含成功修复和一次身份拒绝，失败计数1。
- 额外身份拒绝job为`job-53020bcff3104746ae86badc88fd98ac`，422/REPORT_IDENTITY_MISMATCH，Makefile不变、拒绝输出目录未创建；此项不是B3的服务中断实验。
- 原输入HEAD/干净状态/candidate SHA前后一致；四业务容器身份、原镜像以及Prometheus/Grafana容器保留。

`acceptance_passed=false`保留实际Targets页面截图、B1独立复核、PR/远端CI及B1/B3集成/故障窗口确认，不能由自动工具代签。原summary的scope描述采集阶段；实际新任务及部署行为以deployment/deployment.json和本节为准。该E14验证本身仍不独立证明原生E12的DRAFT镜像交接。


| B2要求 | 已完成及证据 | 剩余事项 |
| --- | --- | --- |
| 四服务任务/失败/阶段耗时指标 | 四份真实HTTP指标及计数/直方图通过，有成功任务和真实拒绝调用 | metrics代码PR与人工复核 |
| Prometheus | 实际e14-*四目标全部UP，地址为本组服务名:8080/metrics | 实际Targets页面截图 |
| Grafana | http://prometheus:9090，数据源PBFA97CFB590B2093；b16-b2-241880543三面板已创建/导出 | 可选演示截图/录屏 |
| 统一日志与job检索 | UTC统一字段、12条同job/trace的五阶段开始/成功事件 | B1独立检查 |
| MDFixer | 当前真实项目MD/目标/补丁/验证/最终无MISSING通过；身份拒绝422且源快照不变 | B1/B3集成确认 |
| 范围查询 | up、任务结果、失败量、阶段p95同窗口原始响应及检查通过 | B3已有合格故障窗口的索引或补采 |
| 报告与发布 | 个人段落、实验记录、ADR、AI使用、证据及发布入口已整理 | 普通终端提交/推送/草稿PR、实际远端CI |

- [当前原件summary](../../../../evidence/microservices/B2-241880543/ssh-live-20261201T085721999559Z/summary.json) / [独立复核](../../../../evidence/microservices/B2-241880543/cloud-review-20261201-01/review.json)
- [本人还需配合的任务](HANDOFF_20261201.md) / [B1复核表](B1_REVIEW.md)
- [报告段落](REPORT_SECTION_B2.md) / [实验记录](../../../../Microservice_Lab/templates/实验记录_B2_241880543.md)
- [实际问题与历史原件](LIVE_FINDINGS_20261201.md) / [设计决定](ADR.md)
- [提交/推送/PR/CI](PUBLISH.md) / [PR正文](PR_BODY.md)
- [Targets页面截图步骤](CAPTURE_TARGETS.md)
- [当前服务器续做与回退](DEPLOY_EXISTING_SERVER.md) / [只读SSH采集](SSH_COLLECTION.md)

本地E14回归81项运行、80项通过/1项Linux专用跳过，见deploy-preflight-20261201-02/；随后新增5项发布契约通过，未改动已实测的业务入口。旧E12回滚/准入20项和扫描器5项在对应版本通过。历史真实E12及21条同DRAFT镜像执行记录另行复核，不混用任务身份。所有原件、失败尝试和源码SHA保留。
