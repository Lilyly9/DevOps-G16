# B2服务器实测、修正与证据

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

## 较早实测：2026-12-01 16:17起（北京时间）

原件目录：`evidence/microservices/B2-241880543/ssh-live-20261201T081747676801Z/`。由用户普通终端运行SSH入口得到，保存完整传输ZIP、执行源哈希和逐文件哈希，独立于单元测试数据。

| 检查 | 实际结果 |
| --- | --- |
| 四业务服务 | B2兼容入口已启用、健康；仍为原不可变镜像f22141ff5d9ca00fbb691e4df240090f1f1673200b54c8bb12d0227ca392205e |
| 原源码及监控容器 | 原service.py/orchestrate.py/compose.yaml哈希核对；Prometheus/Grafana容器身份保持 |
| /metrics | 四份实际HTTP响应通过devops_*身份/计数/直方图结构校验，保留原lab_*指标；当次新增阶段调用为0 |
| Targets | 四个e14-*目标实际全部UP，地址和角色一致 |
| Grafana | 专属面板b16-b2-241880543实际创建并导出，三个查询通过检查；数据源复用PBFA97CFB590B2093 |
| 完整任务 | 未通过；job-a7add9c1d5954ba4a69ed56b82e1a575在snapshot阶段报Unsupported teaching project profile，尚未调用业务服务 |
| 范围查询检查 | 原响应有真实数据，但客户端微秒窗口与Prometheus毫秒时间产生不足1ms边界差，四项被拒绝；旧响应和结论保留 |

### 项目入口修正

历史成功请求 `work/e14-real-pair-b1-01` 指向ETA项目，提交adf19dc421c99eb44f9be2d2fcc8f2addbd89318 → 1b1b0c4712e67e38c703ef6e310776e0c4ce4cb9，源码为eta_cli.c/estimate.c等。原请求未启用profile，当前B1默认布局要求main.c/helper.c/config.h，因此在任何HTTP阶段前失败。

新增b2_verify_project.py保留原编排，通过既有e12-profile.json启用声明的工程布局；配置只可来自确切输入提交、输入目录、该历史工作快照，或同仓库/同提交对的E13配置副本。记录原请求SHA、配置来源与SHA，缺少时不编造。兼容教学输入可作为监控验证，但必须在报告中保留TEACHING_COMPATIBLE标记，不能写作新真实项目完成。

已有原始源码和输入仓库不改写；配置仅在新的工作快照缺失时补入，已有配置不覆盖；Git提交身份保持。验证五阶段和MDFixer拒绝后再次采集才可认定自动检查通过。当前修正已本地验证，云端重跑结果待取得。

### 时间边界修正

首次部署采集窗口末尾为1796113150.274644，Prometheus按毫秒返回1796113150.275，导致严格检查误判越界。后续请求开始/结束均先量化到毫秒，保存并校验同一请求边界；不放宽健康值、不改旧响应。新增针对微秒采集时间的消费者回归。

## 较早原件

- `ssh-live-20261201T065453241235Z/`：初次只读采集。实际四目标UP，只有lab_*指标、Grafana面板为空、截取尾部没有job事件。
- `ssh-collector-20261201-01/existing-target-review.json`：对初次Targets原件的新增离线复核。初版只认devops-business造成误判，后续接受实际e14-*，原始标签/UP值和旧summary不覆盖。
- `ssh-live-20261201T071316650872Z/`：只读源码快照及目录清单，据此制作兼容入口，未读取.env。
- `deploy-preflight-20261201-01/`、`deploy-preflight-20261201-02/`：各版本离线检查，不能替代云端结果。

仍需：修正后完整任务/范围查询、实际Targets页面截图、B1独立复核、B3故障窗口证据、代码提交/PR/CI及最终报告收口。
