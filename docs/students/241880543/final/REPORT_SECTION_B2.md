# B2 可观测性报告段落

负责人：李敏君 / 241880543。本段可合并至B组报告；截至2026-12-01，四服务监控与真实ETA项目五阶段验证已实测通过；Targets页面截图、B1人工复核与PR/CI尚未完成。

## 目标与实现

本组链路为DRAFT、BuildChecker全量检查、EChecker增量检查、MDFixer修复和最终复验。B2提供可按任务追踪的日志及按阶段聚合的监控，配合B1核对MDFixer输入、补丁、验证与最终无MISSING。

四角色共用标准库模块observability.py，导出devops_tasks_total、devops_task_failures_total及devops_stage_duration_seconds直方图。标签限定service/stage/result；job_id与trace_id只用于日志。计数统计已结束的阶段调用，不等于唯一任务数；同job的基线和目标全量检查分别计数，进程重启后计数归零。耗时以秒计，面板以histogram_quantile计算阶段p95，空闲窗口可能为NaN。

统一JSON日志包含UTC timestamp、service、level、job_id、trace_id、stage、event及duration_ms，失败额外记录error_code/retry_count。不打印完整业务请求、密码或异常原文。业务执行用串行锁，HTTP以线程响应健康和指标抓取，避免长构建阻塞抓取。编排保留任务身份并区分full-check/recheck。

为兼容B1当前云版本，新增b2_service.py并调用原service.py的业务函数，保留旧lab_*指标；通过附加Compose文件仅切换四业务命令，复用原运行镜像SHA和原监控容器。原B1源码不覆盖。Prometheus继续以实际e14-* job抓取四服务:8080/metrics。Grafana复用http://prometheus:9090和现有UID，专属三面板展示up、服务/结果计数、阶段耗时p95。

## 实际验证与问题处理

用户普通终端通过单次OpenSSH执行受限入口，服务器内读取真实HTTP/API及日志，自动回传本机。采集保存原始响应、传输ZIP、执行源文件SHA及逐文件哈希；Grafana凭据仅用于服务端回环API，必要脱敏保留原始/保存字节哈希。测试中的合成HTTP响应另行标记，不计云端证据。

云端原件ssh-live-20261201T085721999559Z确认四业务健康、四Targets全部UP、四份新增指标通过身份/计数/直方图检查，三面板已创建并导出，四类范围查询通过。真实ETA项目job `job-b3caf2fc2bba444e8430b12400114f90` / trace `trace-b8470e90ea8f4ba4994d5372fa2d455a` 完成全部五阶段，成功链有12条关联事件。原输入HEAD/状态/candidate哈希及四业务容器身份前后一致；原镜像和监控容器保持。

增量报告识别eta_cli.o缺少defaults.h，MDFixer补丁增加该声明，SHA256 `02c5087bea9a505a77f83a2fd7955419db8c0a9aa193337a9f26aaa79a8795f0`。补丁应用、构建、make test、行为输出、头文件变化和最终无MISSING六项检查全部通过；原输出eta_seconds=13，头文件变更后为eta_seconds=20。对另一个job/trace发送旧任务报告得到422/REPORT_IDENTITY_MISMATCH，成功快照Makefile不变，失败计数增加1。

首轮失败源于历史请求未启用profile而当前B1入口默认教学布局。实际目标提交自带已声明配置，验证入口读取该配置，记录原请求和配置哈希，仅在新work快照缺失时复制；原项目与Git提交身份保留。修正后采用真实项目配置完成复验，没有使用教学替代输入。

另发现Prometheus按毫秒返回采样时间，而采集器曾用微秒边界严格校验，产生不足1ms的越界误判。后续发送前先将两端量化到毫秒；旧响应与失败summary保留，不修改健康值。新增对应回归；修正后的四类实际范围响应已通过。

最新本地E14回归81项运行、80项通过、1项Linux专用快照测试跳过；原E12回滚/准入20项及扫描器5项在前次对应版本通过。11项部署保护覆盖原源码拒绝、既有配置与提交绑定、新快照及原项目保留、原镜像使用、目标限定和面板不覆盖。当前命令、stdout/stderr及源哈希见deploy-preflight-20261201-02/。后续发布入口新增5项离线契约，验证草稿PR只引用已推送SHA、既有PR不覆盖、CI结果按确切提交和最近运行判断；未联网或写Git。

## MDFixer核查与材料

新增核查工具对本人2026-11-23真实E12归档只读复核：报告内外层目标及job/trace、补丁SHA、验证和最终无MISSING一致，21条实际执行记录均使用DRAFT镜像。这是历史原件复核；当前E14的DRAFT产物是否被后续实际执行独立采用，仍不能仅凭相同runtime镜像断言。

教师ZIP的15份原始源码按字节导入Microservice_Lab/，保留课程提交脚本，新增B16说明和本人实验记录。教师project.py对接原生E12异步API，四服务E14是自定义入口，两者job/trace和日志不得混用。各次历史证据可以集中索引，不能替代变更后的监控验证。

交付代码/配置位于labs/e11e12/observability.py、labs/e13e14/、monitoring/及scripts/；证据位于evidence/microservices/B2-241880543/；设计、贡献及AI使用见本目录ADR.md、CONTRIBUTIONS.md和AI_USAGE.md。

五阶段产物/日志和范围查询已取得并独立核查124份manifest哈希；仍需实际Targets页面截图、B1独立复核、B3已有合格故障窗口确认或补采，以及提交/PR/远端CI。B2负责个人段落和相关证据；B组统一汇总报告与20分钟汇报材料。
