E12 流水线及 E14 独立服务编排在最终 BuildChecker 异常或超时时可能留下候选 Makefile。将修复验证和最终重检纳入恢复边界，仅全部成功且无 MISSING 才保留补丁；其余退出恢复原始字节并保存 rollback.json、失败阶段、commit、job/trace 与 SHA256。

E14 MDFixer 对同一报告字节进行哈希和解析，复用内外层 commit 校验，并检查任务身份。拒绝时保留 STALE_REPORT、ARTIFACT_HASH_MISMATCH、REPORT_IDENTITY_MISMATCH 等公共错误码，HTTP 和编排结果一致。

修复 E7 A/B 扫描对凭据读取表达式的误报，保留字面量及强格式密钥检测和完整历史扫描。E14 复用既有 e12-profile/project_path 支持真实项目，并对历史基线统一使用目标项目配置。

2026-11-30 本地验证：新增 12 项 E14 个人契约；合计 36 项测试通过、1 项 Linux Git 快照集成跳过。五种生产 Handler 内存拒绝重放、真实 Git 损坏补丁拒绝、运行日志扫描及 diff 检查均退出 0。新增独立留证入口及 B2 CI 工作流。WSL/Docker 环境受限，没有真实 HTTP 网络或容器重跑，工作流尚未远端执行，本轮改动未提交或更新线上 PR。详见 docs/students/241880543/e13-e14/FOLLOWUP_20261130.md 和 evidence/continuation-20261130/manifest.json。

2026-11-23 历史实跑（只证明当时源码）：

- Linux E11/E12 75 项、E14 5 项、扫描回归 3 项全部通过；已有 10 项 B2 契约及真实 C5 三路径原件。
- H1 jsmn、H3 tiny-AES-c 官方 E12 全五阶段成功，各 20 条同镜像执行记录通过核对，最终无 MISSING。
- C1：A1 transfer-eta 当次 A 侧报告经 SHA 校验交给 B2，B2 构建、补丁验证及动态复验通过；首次 HTTP 软件源失败和 HTTPS 派生候选均归档。
- 四个独立 HTTP 服务完成固定样例、H1、H3、transfer-eta 五阶段；健康、job/trace、报告 SHA、补丁接受和最终无 MISSING 均核验。
- 受控 DRAFT 超时返回 TIMEOUT，前后源摘要不变且无新增残留容器；随后新 job/trace 的正常任务五阶段成功。
- E7 修复提交 b376720 的 E7 A/B、E8/E10、E11/E12 远端检查全部成功；最新提交以实际 Checks 为准。

证据：docs/students/241880543/e13-e14/index.md 与 evidence/continuation-20261123/verified-runs.json。四服务按课程 Compose 的设置使用 docker run 启动；构建网络和 Git 环境适配均留原件。整组门禁与 RC 未申报通过。本次仅提交人工审查，不合并或发布 RC。

历史审计核对过 9 个归档、1736 项产物引用、8 次完整五阶段和 61 条同镜像执行记录。本轮仍需当次配对报告的 C2/C3/C7 独立验收、变更源码的容器回归、远端 CI；Compose、跨机共享部署、发布级回退及整组门禁待对应负责人汇总。旧成功不用于验收本轮源码，不合并或发布 RC。

Closes #31
