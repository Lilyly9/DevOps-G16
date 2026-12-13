# AI 使用记录

每位成员只填写自己的工作。记录应说明 AI 提供了什么建议、人工怎样判断，以及最终如何验证。

## A3

### 工具与任务

- 工具：OpenAI Codex
- 任务：阅读 E2 分工材料，设计四个服务共用的异步任务 Schema，整理 README 中的公共契约说明。

### 提示摘要

要求按照课程文件规定的 A3 分工和执行顺序，在现有仓库中完成公共任务模型。

### AI 建议

- 使用 JSON Schema Draft 2020-12 描述公共格式。
- 分开描述创建请求、HTTP 202 受理响应和完整任务记录，避免创建请求伪造尚未产生的 `job_id`。
- 统一四类 `job_type` 和六类 `status`。
- 将服务专有内容保留在 `input` 和 `output`，把系统执行错误与 MD/RD 检测发现分开。
- 为大型依赖图、日志和 Patch 定义公共产物引用。

### 人工采纳、修改与拒绝

- 采纳生命周期分层，因为课程材料中的创建请求、202 响应和可查询 Job 所处阶段不同。
- 采纳课程规定的公共字段、任务类型和状态名称。
- 保留可选扩展字段，以支持后续兼容扩展。
- 没有把 EChecker 的 `baseline` 等服务专有字段写进公共层，避免公共 Schema 侵入 A1、A2、B1、B2 的职责。
- 没有生成其他成员的 request/response，也没有填写未知成员姓名或声称他们已经确认设计。

### 验证

- 使用 `jq empty contracts/task.schema.json` 验证 JSON 语法。
- 使用 `check-jsonschema --check-metaschema` 完成 Draft 2020-12 元 Schema 校验。
- 检查任务类型、状态枚举和 `jobRecord` 的八个必需公共字段。
- 两个合法生命周期样例通过公共 Schema；非法任务类型、成功但无输出、失败但无错误三个反例均被拒绝。
- 使用 `git diff --check` 检查空白错误。

### 最终一致性复核

- 在 A1/A2/B1/B2 和 B3 文件全部进入 `main` 后，重新读取四个服务的请求、响应、专有 Schema、产物、校验脚本及公共文档。
- 使用临时依赖运行四个 `validate.py`，全部完整通过；同时验证公共 Schema、八个公共样例和仓库内 19 个 JSON 文件。
- 根据实际结果清理文档中的过期状态，包括“等待 A1/A2”“缺少 jsonschema 未运行”和已可从 Git 历史解析的提交 SHA。
- 没有修改四个服务的接口样例、服务专有 Schema、产物或校验逻辑；未把离线 fixture 验证描述成真实服务联调。

## A1

### 工具与任务

- 成员：焦龙（Git 作者 `illusiri`）。
- 工具：OpenAI Codex。
- 任务：阅读课程 PPT、论文背景及成员分工，检查 A3 的公共模型，在指定 DevOps-G16 仓库内完成 BuildChecker 接口样例，并仅更新 README 中 A1 相关信息和进度。

### 提示摘要与 AI 建议

- 用户先要求解释 E2，再明确本人为 A1，并要求等待 A3 完成公共模型后开展工作。
- A3 完成后，用户指定 `第2次上机实验/Project/DevOps-G16`，要求完成 A1 工作并更新 README；随后明确姓名为焦龙，其他无关 A1 的信息不要动。
- AI 建议沿用 `jobSubmission` / `jobAccepted` / `jobRecord` 分层，FULL_CHECK 的发现使用 `SUCCEEDED` + `output.findings`。
- AI 建议补充人工 MD/RD 样例、可实际读取的图和报告、服务专有 Schema 与离线校验，检查下游交接所需的仓库版本、配置和任务来源。

### 人工指示与本次处理

- 已确认的人工指示：本人角色为 A1、姓名为焦龙；只处理指定仓库内的 A1 内容，不修改其他成员信息。
- 本次按 A3 模型保留公共字段，将专有约束放入 BuildChecker 自己的 Schema，未修改公共 Schema。
- 样例全部标明 `MANUAL_FIXTURE`，使用占位仓库、镜像和提交；未声称运行真实检测器。
- `repo://`、图格式、镜像 digest 和幂等处理属于 AI 辅助形成的 A1 提案，待本人及消费方审阅；没有代写“全组已采纳”或伪造人工确认。
- 未代做 A2/B1/B2 的接口或 B3 的公共设计文档。

### 验证

- 使用 Python `jsonschema 4.23.0` 的 Draft 2020-12 校验器及 `referencing 0.30.2`，离线解析公共 Schema 引用。
- 两份 Schema 元校验通过；创建、完成、受理、失败、超时共五种合法消息通过公共和服务 Schema。
- 读取三份 `repo://` 产物，核对生产任务、仓库/commit、配置、内联与文件报告、图节点/边及 MD/RD 示例证据。
- 十个非法消息反例被拒绝；四个交接反例（提交不一致、生产任务不一致、统计不一致、路径越界）被拒绝。
- 校验命令：`python contracts/buildchecker/validate.py`；仅为离线契约检查，不是算法验证或组间联调。
- 关联文件：`contracts/buildchecker/`、README 的 A1 信息、本记录及 CONTRIBUTIONS 的 A1 部分。提交版本见 CONTRIBUTIONS。

## A2

### 工具与任务

- 成员：万宇；Git 作者：`adscfe <asdfs1243@noreply.gitcode.com>`。
- 工具：GitHub Copilot（VS Code，模型 DeepSeek V4 Flash）。
- 任务：在 A3 公共任务模型和 A1 BuildChecker 交接约定的基础上，完成 EChecker 增量检测接口样例，并只更新 README 中 A2 的信息与进度。

### 提示摘要与 AI 建议

- 用户先说明本人为 A2，要求完成任务并只更新属于本人的内容，姓名等未知信息不得由他人代填。
- AI 建议沿用 `jobSubmission` / `jobAccepted` / `jobRecord` 分层，`job_type` 使用公共枚举中的 `INCREMENTAL_CHECK`。
- 用户提供课程《E2 需求与接口契约》PPT 路径后，AI 提取备查页（EChecker 输入输出），发现自己的初版字段名与模板不同：模板是 `input.base_commit` 与扁平的 `baseline.{actual_graph_uri, commit, configuration_id}`。人工决定改向模板对齐，把 A2 自己的补充（`producer_job_id`、`error_report_uri`）单独标注为待确认项，而不是默默发明字段。
- 用户提供姓名（万宇）和 Git 身份（`adscfe`）后，AI 填入 README 小组信息、CONTRIBUTIONS 与 AI_USAGE，未改动其他成员的姓名和贡献。
- AI 把“模板之外的补充字段是否保留”“`base_commit` 与 `baseline.commit` 的冗余如何处理”列为待确认项并保持硬校验；用户的口径是“冗余跳过，提示，命名合理即可，不强制”，于是 AI 把重复值的一致性从拒收条件降为 `WARN` 提示（并补一条正向测试证明“不一致也受理”），其余项按提示、不强制处理。这说明人工比 AI 更愿意接受课程模板带来的冗余，AI 只负责把口径写回契约与校验。
- AI 建议把 `baseline` 定义为“上一次检测任务 + 基线提交 + 配置 + `ACTUAL_GRAPH` + `ERROR_REPORT`”，并用基线的 `ERROR_REPORT` 判定 `NEW` / `CARRIED_OVER` / `RESOLVED`，而不是凭猜测推断历史发现。
- AI 建议实际图采用“受影响目标重建、其余边复用基线”的合并策略，使 EChecker 产出的 `ACTUAL_GRAPH` 能继续作为下一次增量检测的基线。

### 人工指示与本次处理

- 已确认的人工指示：角色为 A2；交付完整版（请求/结果样例、专有 Schema、离线校验、接口 README、人工产物）；只更新本人负责的文件与本人条目。
- `baseline` 的字段集合、`resolution` 的语义（只表示不再检出，不表示某人修复）、`changed_paths` 作为提示、基线哈希是否强制、`reused_targets` 的粒度，均标记为 A2 提案或待确认项并写入接口 README 的交接表，没有声称全组已采纳。
- 样例全部标明 `MANUAL_FIXTURE`，使用占位仓库、镜像和提交；未运行检测器，未构建镜像。
- 未代做 A1/B1/B2 的接口或 B3 的公共设计文档，也未填写其他成员的姓名和贡献。

### 验证

- 使用 Python 3.11.9 的 `jsonschema` Draft 2020-12 校验器及 `referencing` 离线解析公共 Schema 引用。
- 两份 Schema 元校验通过；创建、完成、受理、运行中、失败、超时共六个合法消息通过公共和服务 Schema。
- 实际读取 A1 的 `ACTUAL_GRAPH` 与 `ERROR_REPORT`，核对仓库、提交、配置和任务来源，并检查基线增量闭合（基线发现 = 复用 + 解决）与未重检目标的图合并。
- 二十五个非法消息反例被拒绍，包括缺少 `baseline`、`baseline` 缺少 `commit` / `actual_graph_uri` / `error_report_uri`、`base_commit` 与头提交相同、结论计数不一致等。
- 十二个交接反例被拒绍，包括基线配置不一致、基线产物来源不一致、增量未闭合、产物路径越界、未重检目标被改动；`base_commit` 与 `baseline.commit` 不一致则故意保留为可受理，只输出提示。
- 校验命令：`python contracts/echecker/validate.py`；仅为离线契约检查，不是算法验证或组间联调。
- 关联文件：`contracts/echecker/`、README 的 A2 信息、本记录及 CONTRIBUTIONS 的 A2 部分。提交版本见 CONTRIBUTIONS。

## B1

### 工具与任务

- 成员：郭德林；Git 作者：`DelinGuo`。
- 工具：Claude Code（模型 Claude Sonnet 4.6）。
- 任务：在 A3 公共任务模型和 A1/A2/B2 既有样例的基础上，完成 DRAFT 环境生成接口样例，并只更新 README 中 B1 的信息与进度。

### 提示摘要与 AI 建议

- 用户要求完成成员 B1 对应的部分。AI 发现当前仓库不存在 `contracts/draft/` 文件且 git 历史无 B1 提交，判断前次会话生成的样例随仓库重新克隆丢失，本次在当前仓库重建。
- AI 从课程 PPT《E2_需求与接口契约_20260910.pptx》备查页提取 DRAFT 语义：输入为 `repository.url + commit`、`build.command + verify_command`、`max_iterations` 与时间限制（slide 20）；输出为 Dockerfile 与镜像引用、每轮日志/修改/选择理由、最终构建和验证结果；创建端点参考 slide 27 的 `POST /v1/dockerfile-jobs`；slide 4 确认 DRAFT 交接内容为环境、镜像、日志。
- AI 建议用两轮迭代样例说明迭代语义：第 1 轮缺 bison 构建失败，第 2 轮补齐后通过两条成功判据，产出 DOCKERFILE 一份与 BUILD_LOG 两份共三份产物。
- AI 建议 `validate.py` 除 Schema 校验外，实际读取 A1/A2/B2 的请求样例，核对 `producer_job_id`、镜像 digest 和 `configuration_id` 一致，把「三个下游消费 DRAFT 输出」变成可执行的检查。

### 人工指示与本次处理

- 已确认的人工指示：本人在 README/AI_USAGE/CONTRIBUTIONS 中写入姓名「郭德林」（Git 作者 `DelinGuo`）；其余接口细节为 B1 提案，未声称全组已采纳。
- `configuration_id` 放入 DRAFT 输入、成功判据职责划分、「源码级无法构建时 DRAFT 报 FAILED 还是让 BuildChecker 继续诊断」、迭代耗尽错误码是否复用 `ENV_3002`，均列为待确认项写入接口 README 的交接段。
- 样例全部标明 `MANUAL_FIXTURE`，使用占位仓库、镜像和提交；未运行 DRAFT，未构建真实镜像。
- 未代做 A1/A2/B2 的接口或 B3 的公共设计文档，未修改其他成员的文件与记录段。

### 验证

- 使用 Python 3.14.5 的 `jsonschema 4.26.0` Draft 2020-12 校验器及 `referencing`，离线解析公共 Schema 引用。
- 两份 Schema 元校验通过；创建、受理、完成、失败、超时共五种合法消息通过公共和服务 Schema。
- 实际读取 Dockerfile 与两份逐轮日志，核对 `MANUAL_FIXTURE` 标注、成功判据标记行与请求 commit 一致；实际读取 A1/A2/B2 请求样例核对镜像、配置与生产任务来源。
- 十三个非法消息反例被拒绝；九个非法交接反例（配置不一致、产物引用缺失/类型错误、轮次不连续、末轮非 SUCCESS、生产任务不一致、路径越界、commit 不一致、下游镜像不一致）被拒绝。
- 校验命令：`python contracts/draft/validate.py`；仅为离线契约检查，不是环境构建验证或组间联调。
- 关联文件：`contracts/draft/`、README 的 B1 信息、本记录及 CONTRIBUTIONS 的 B1 部分。提交版本见 CONTRIBUTIONS。

## B2

### 工具与任务

- 工具：claude+deepseek v4-pro
- 任务：完成 MDFixer（REPAIR）接口样例

### 提示摘要与 AI 建议

- 用户先要求明确项目目标并填写 gitignore，随后确认本人为 B2，要求按 A1 的既有风格完成 MDFixer 接口，最后同步进度到 README。
- AI 建议沿用 `jobSubmission` / `jobAccepted` / `jobRecord` 分层，REPAIR 的修复结果使用 `SUCCEEDED` + `output` 表示。
- AI 建议 MDFixer 仅消费 `type == MISSING` 的发现，通过 `error_report_uri` 引用 BuildChecker 的 ERROR_REPORT，并把 Patch 作为 `GIT_PATCH` 产物传递。
- AI 建议补充服务专有 Schema、可实际读取的 Git Patch 产物和离线校验，检查报告来源的仓库、commit、配置与生产任务一致性。

### 人工采纳、修改与拒绝

- 采纳生命周期分层与公共字段，将专有约束放入 MDFixer 自己的 Schema，未修改公共 Schema。
- 采纳「只消费 MISSING、不删除 RD」的边界，与课程「修复只针对 Missing Dependency」一致。
- 样例全部标明 `MANUAL_FIXTURE`，使用占位仓库、镜像和提交；未声称运行真实修复或重检。
- `repo://`、`error_report_uri`、Patch 产物和「拒绝候选仍为 SUCCEEDED」属于 AI 辅助形成的 B2 提案，待本人及消费方审阅；没有代写「全组已采纳」或伪造人工确认。
- 未代做 A2/B1 的接口或 B3 的公共设计文档，也未代填本人姓名或其他成员信息。

### 验证

- 使用 Python `jsonschema`（4.18+）的 Draft 2020-12 校验器及 `referencing`，离线解析公共 Schema 引用。
- 两份 Schema 元校验通过；创建、完成、受理、失败、超时、拒绝候选共六种合法消息通过公共和服务 Schema。
- 读取引用的 ERROR_REPORT 与 Git Patch 产物，核对报告仓库/commit/配置、仅消费 MISSING、Patch 内容与生产任务来源。
- 十二个非法消息反例被拒绝；五个非法交接反例（消费 RD、报告 commit 不一致、Patch 引用缺失产物、生产任务不一致、路径越界）被拒绝。
- 校验命令：`python contracts/mdfixer/validate.py`；仅为离线契约检查，不是算法验证或组间联调。
- 关联文件：`contracts/mdfixer/`、README 的 B2 信息、本记录及 CONTRIBUTIONS 的 B2 部分。提交版本见 CONTRIBUTIONS。

## B3 - 公共契约与集成

### 工具

OpenAI Codex

### 任务

检查 DRAFT、FULL_CHECK、INCREMENTAL_CHECK、REPAIR 四类接口契约的一致性，并补充公共 Job 模型的状态/错误语义、README、Backlog、ADR、接口集成检查和 B3 贡献记录。

### AI 建议

- 保留 A1/A2/B1/B2 的服务专有字段，通过现有 `contracts/task.schema.json` 统一公共生命周期字段，不重建第二套 Schema。
- 把 MD/RD 作为 `SUCCEEDED + output.findings`，只把系统执行异常放入 `job.error`。
- 用 artifact reference/URI 传递图、报告、日志和 Patch，不在课程尚未确定时绑定具体对象存储。
- 通过跨文件值比较核对 DRAFT 镜像、FULL_CHECK 图/报告、EChecker 基线和 MDFixer 的 MISSING-only 消费规则。
- 将 `trace_id` 不连续、线性 fixture 缺口、基线字段重复和 build 字段差异列为待两组确认事项，不自行改写成员接口。

### 人工判断

- 采纳了统一 Job 字段、状态/错误分离、通用产物引用和 B3 文档记录建议，并只对公共 Schema 增补语义说明。
- 将建议中的接口“统一”限定为公共字段和可验证的交接关系；服务专有 build 字段、EChecker 的双基线字段和现有 `ERROR_REPORT` 命名仅作为评审事项保留。
- 未修改 A1/A2/B1/B2 的 request、response、服务专有 Schema、校验脚本和产物，因为现有文件内部一致，且未确认的命名/策略不能由 B3 单方面决定。
- 现有贡献文件名为 `CONTRIBUTIONS.md`（复数），因此在该文件追加 B3 记录，没有另建重复的 `docs/CONTRIBUTION.md`。

### 验证

- 已人工检查 DRAFT → FULL_CHECK、FULL_CHECK → INCREMENTAL_CHECK、FULL_CHECK → REPAIR 的数据链路，并确认单条 INCREMENTAL_CHECK → REPAIR fixture 尚缺，已记录为待确认问题。
- 已使用 PowerShell `ConvertFrom-Json` 检查仓库内 19 个 JSON 文件，全部通过语法解析。
- 已执行公共字段/枚举与跨文件值比较：四个完成态响应公共字段齐全，job type/status 枚举一致，DRAFT 镜像/配置/生产任务衔接一致，FULL_CHECK 产物 URI 可被 EChecker/MDFixer 引用，REPAIR 只消费 MISSING，MD/RD 未被当成 FAILED；检查结果均通过。
- 已尝试运行 `contracts/draft/validate.py`、`contracts/buildchecker/validate.py`、`contracts/echecker/validate.py`、`contracts/mdfixer/validate.py`，但当前 Python 环境缺少 `jsonschema`，均在导入阶段退出；因此未将服务专有 Schema 校验记录为通过，也未安装额外依赖。
- 已检查 Markdown 本地链接、代码围栏和尾随空白；结果以本次最终检查输出为准。

## A3：E3 补充

本阶段的提示、AI 建议、修正与真实验证见 [A3 E3 AI 使用记录](e3/docs/A3_AI_USAGE.md)。该记录未声明全组已确认或虚构人工签字。

## A3：E4 补充

本阶段的请求、执行与真实验证范围见 [A3 E4 AI 使用记录](e4/docs/A3_AI_USAGE.md)。

## B1：E3 补充

本阶段的提示、AI 建议、修正与真实验证见 [B1 E3 AI 使用记录](e3/docs/B1_AI_USAGE.md)。该记录未声明全组已确认或虚构人工签字。

## B3：E3 补充

本阶段的提示、AI 建议、修正与真实验证见 [B3 E3 AI 使用记录](e3/docs/B3_AI_USAGE.md)。该记录未声明全组已确认或虚构人工签字。

### E3 A3 跨组收尾（2026-10-05）

A3 对 B 组实际复跑及四服务验收见 [收尾报告](e3/docs/A3_CROSS_REVIEW.md)，统一校验命令为 `python3 e3/validate_e3_all.py`。总表全员确认由用户明确提供，技术核验通过。

### E4 A3 本人交付收尾（2026-10-05）

本人按 B 组 README 在独立克隆成功重跑修正版，记录完整 SHA、成功路径和终端输出来源；交付及共同待办见 [A3 报告](e4/A3_REVIEW.md)。B1/B2 双人对照尚未提供，不代填或声明全组通过。
## A2：E5–E7 补充

### 工具与任务

- 成员：万宇；Git 作者：`adscfe <asdfs1243@noreply.gitcode.com>`；学号 241880496。
- 工具：GitHub Copilot（VS Code）。
- 任务：本阶段承担 E6（BuildChecker 自动检测与修复复检），按组内私发的任务分工文档 §1 的低耦合约定独立完成，不改动 A1/A3 的职责范围。

### 提示摘要与 AI 建议

- 用户要求 E5–E7 分工尽量避免"一个人做完另一个才能开始"，并确认 A/B 共用一个仓库。
- AI 核对实验包入口后指出：`lab_cloud.py` 的 `e5`/`e6`/`gate` 各自复制 fixture 并自采证据，E6 不读 A1 的 `work/`；B 轨道可用 `--replay`，B2 也不必等 B1。
- AI 指出默认镜像名 `course1020-<service>:local` 会被多人互相覆盖，建议统一 `--image course1020-<service>:<学号>`。
- AI 建议补充测试落成独立文件 `tests/test_extra_<学号>.py`，避免多人改同一测试文件。
- AI 建议仓库按阶段分目录（`e5/`、`e6/`、`e7/`），代码只保留一份，避免三份副本分叉导致 A2 的新增测试进不了 E7 的 gate 与 CI。

### 人工指示与本次处理

- 人工决定：接受"一人一阶段、代码单副本"的结构（代码放 `e5/`，`e6/`、`e7/` 只放证据与报告）；接受本阶段在本地 WSL2 执行（组内云主机本次无可用凭据）。
- AI 建议把 WSL 内存从 2GB 提到 8GB 以满足课程最低 4 GiB；改动在用户目录 `.wslconfig`，已备份原文件，不入仓库。
- AI 新增的两项测试聚焦"声明解析 × 集合差"的衔接（`# Not a target:` 段跳过、order-only 前置被真实读取仍报 MISSING），不重复已覆盖的 trace 边界。
- AI 未代做 A1 的 E5 与 A3 的 E7/CI，两处保持占位，等待本人完成。

### 验证

- `doctor` 0 problems；`build` 15 passed；`e6` 退出码 1、2 条错误；`e6 --fixed` 退出码 0、`findings=[]`；`verify_e6_evidence.py` `passed=true`、`changed_inputs=["Makefile"]`。
- 新增 2 项测试后重建镜像 17 passed；自证 `gate` 8/8 `passed=true`、退出码 0。
- 目录重构后重跑 `verify_e6_evidence.py` 仍为 `passed=true`，确认路径变更未影响证据链。
- 证据：`e6/evidence/A2-241880496/`；报告：`e6/reports/A2-241880496.md`。

## B2：E6-B 补充（241880543，2026-10-25）

- 工具：Codex；任务为两轮构建、同镜像运行验证、五项证据复核和源码解释，仅承担 B2。
- AI 实际检查 Git 状态、同步 main 并建立 `e5-7/B2-241880543`；只配置本仓库提交身份，没有修改全局 Git 配置或远程设置。
- 用户指定的三份指南及任务分工文件在当前工作区缺失，因此依据实际 B 包 README、入口、验证脚本、服务源码与测试工作，没有编写替代课程实现。
- 环境为 Windows，`python3` 是不可用的商店别名，Docker 不存在。课程入口平台检查返回 2；证据校验实际返回 1 / `passed=false`，没有成功构建或运行记录。
- 实际运行本地既有 B 包单测 **24 passed**；语法检查 14 个 Python 文件通过；候选准备的静态调用通过。明确区分带 Docker 桩的单测和真实 Docker 实验。
- AI 整理 [报告与五项核对表](e6/reports/B2-241880543.md)、[原始证据索引](e6/evidence/B2-241880543/index.md)和[待执行 Linux 续跑步骤](e6/reports/B2-241880543-linux.md)。续跑文档中的独立复核代码尚未用于真实成功实验。
- 未宣称用户已人工确认；未代做 B1/B3/A 组、CI 或合并演示；未修改 JSON 迎合预期；没有 push 或 PR。本地提交由用户后续明确授权。

## A2：E8—E10 补充（241880496，2026-11-10）

- 工具：GitHub Copilot（VS Code 会话）；任务为按 A 轨道三份手册逐条执行、把 Linux 会话命令等价映射到 Windows + Docker Desktop、整理阶段证据与草拟文档。
- AI 建议 1：新增 `work/_run/run_stage.ps1`，把手册每一步映射为一次 `docker run`（同一镜像、`--network none`、`--cap-add SYS_PTRACE`、仓库挂载到 `/course`），并逐条追加 `STEP_EXIT_CODE`。采纳，因其与 `classroom_helpers.sh:lab_python` 等价且可手工复现。
- AI 建议 2：在 `labs/e8e10/lab.py` 新增 `invalidation()`（`lab.py:48`）并在 `scan()` 返回 `invalidation` 键（`lab.py:81`），附 3 项自有用例。采纳，理由与替代方案见 [本人 ADR](docs/students/241880496/e8-e10/ADR.md)。
- AI 建议 3：按目标失效（只刷新受影响目标）。**拒绝**：会改变 `refreshed` 既有期望，破坏 `test_profile.py:test_include_added_invalidates_cache` 与 E9-A 手册第 7 步断言，属跨阶段口径变更，列入扩展计划。
- AI 建议 4：把 E10 的 `full/inc` 比值写成加速倍数。**拒绝**：实测 0.74–1.18 且抖动同量级，只在报告保留原始中位数与解释。
- 人工纠正：首版步骤脚本以默认 ANSI 读入，导致容器内 `结论.txt` 文件名与内容乱码；改为显式 UTF-8 读取 + UTF-8 控制台输出后，用新 OUT 重跑三条路线，坏样本删除。
- 人工核对：全部断言先写独立预期再运行；报告中的耗时、内部 commit 前缀、`trace/t.14:579`、`make-db.txt:1044` 均取自本次实际输出，未照抄教师示例；证据取舍（剔除 `*.o`/`app`/内部 `.git`，保留 `project-git-log.txt`）由本人确认。
- 验证：`python run_lab.py build` 退出 0；E8/E9/E10 A 轨道逐步 `STEP_EXIT_CODE=0`；`python3 -m unittest discover -s labs/e8e10 -p 'test_*.py' -v` 为 `Ran 10 tests ... OK`（原 7 + 本人 3）。
- 边界：课程参考实现（`run_lab.py`、`labs/e8e10/lab.py` 原逻辑、`test_profile.py`、工作流）不是本人自主开发；未改动 `test_profile.py` 与工作流，未代填他人结论，Actions 结果以 GitHub 实际记录为准。
- 证据：`e8|e9|e10/evidence/A2-241880496/`；报告：`docs/students/241880496/e8-e10/`。

## A2：E13-E14 补充（241880496）

- 工具：GitHub Copilot（VS Code 会话）。
- 工作：接入教材包的 A→B 报告交接脚本，在流水线读取固定报告前校验 SHA256，并新增 C2/C3/C8 与交接定向测试。
- 人工核对：保留原有契约和幂等实现，只补报文传输校验；定向测试使用临时目录，不修改真实项目或工作证据。
- 验证：交接测试 3 项、原契约测试 10 项、A2 专项测试 4 项均通过；未把本机回归写成真实跨组或远端 CI 通过。
- 服务器核验：服务器定向及契约测试 22 项通过；tokenstat E11-A 和报告导出成功；C2/C3 分别按预期返回 `STALE_REPORT` / `ARTIFACT_HASH_MISMATCH`；C8 API 两次 202 同 job、不同比 target 409 冲突。H1 jsmn 完整 E12 在隔离候选增加 `strace` 后五阶段成功。
- E14 实测：在本机 Docker Desktop 29.5.2 跑通固定样例及 H1 jsmn 两次五阶段 E2E，核对报告 SHA、阶段 job/trace 和产物 SHA；扫描 332 个文本文件，0 hits、0 errors。第一次本机 E14 因 Windows CRLF 转换导致 patch 不匹配，按 Linux LF 方式检出后重跑成功。
- 证据：服务器原始请求/结果见 `docs/students/241880496/e13-e14/evidence/server-2026-11-21/`；H1 E12 和两次 E14 成功结果见 `docs/students/241880496/e13-e14/evidence/successful-runs-2026-11-21/`。
- 未代做：真实配对组项目 E2E、C1-C8 全集的独立复核、H2/H3、故障恢复、RC 发布和远端 CI；不宣称整组 E13/E14 验收通过。

## B2：E13–E14 本地工作（241880543，2026-11-22）

- 工具：OpenAI Codex。用户明确要求完成 B2 并 push、创建 PR。
- 根据本轮分工核查 C5：修复最终动态重检抛出异常后候选 Makefile 未恢复的问题；扩充验证器对执行异常的结果落盘和前后 SHA256；新增 10 项 B2 契约及隔离 C5 留证入口。
- 本轮相关测试 31 项通过；实际 Git 损坏补丁拒绝留证通过。容器 / 最终重检的异常与成功契约使用测试替身，真实 Docker、H1 及 E14 四容器未运行。完整测试及环境限制以个人证据索引为准。
- 当前会话拒绝终端联网、源仓库 .git 写入和 WSL 访问；fetch、创建分支、push、PR、Issue 与远端 CI 未完成，已向用户说明。用户关于仓库地址的追问已答复，未将其当作权限已解除。
- 没有修改他人测试、代填整组通过结论或创建 RC。报告、ADR、PR 草稿与证据见 docs/students/241880543/e13-e14/index.md。当前改动未提交，源码起点与实现摘要分别记录。

### B2 本轮续验

- 通过授权保存原始 stash 并同步 origin/main 28c94de，创建 student/241880543/e13-e14；AI_USAGE 冲突保留双方记录。
- 实际运行 Linux 75 项全量、3 项交接、21 项 E8/E10 回归，全部通过；真实 DRAFT 和同镜像 C5 三条路径通过。原失败尝试保留，不将契约模拟视为真实运行。
- E14 镜像构建存在软件源联网失败，H1/H3/C1 输入未齐全；不申报无证据项目通过。旧权限和未提交描述为历史记录。

### B2 再次续做（2026-11-22）

- 保留所有现有暂存、未暂存和未跟踪改动；本轮 Windows B2 10 项、报告交接 3 项通过，并核验源码 / 证据摘要及两个 ZIP 的完整性。
- 补齐 E13-14 分工表 B2 行、缺陷 Issue 正文及可直接运行的 submit.py。入口默认校验已通过；发布模式会保留同步 stash、检查贡献白名单、正常 push 并创建草稿 PR，不发布 RC，不将远端 CI 或缺输入项目写为通过。
- 实际 fetch 因源仓库 Git 元数据权限失败，GitHub 只读连接、WSL 与独立本地 clone 也失败。本轮没有完成提交、push、Issue、PR 或 CI，发布模式未运行；源码未再修改，旧 Linux / Docker 证据不冒充本轮重跑。

- 用户新增材料后，已阅读任务分工、两份课件和操作手册，并从用户本机「作业」目录的原始学生包提取教师三项目 ZIP，保留许可与 Git 历史。本轮 H1/H3 实际通过 Git 完整性、GCC 编译运行输出 1、静态依赖扫描及补丁适用性预检；原始失败尝试也保留。官方 E12 在 Windows 入口退出 2，完整 Docker/strace 流程未启动，不能判定通过。新增 run_teacher.py、TEACHER_RUNS.md 和原始项目 / 运行归档；H1/H3 缺输入已解决，Linux 执行限制及 C1 当次报告仍待解决。

- 最后通过只读 HEAD bundle 在 D:/workspace/DevOps-G16-B2-e13e14-snapshot-20261122 保存独立本地实现提交 `8ec82c35c2a9a6d5774dbaf04cad33e10e564e53`，原工作区 Git 状态不动。独立检出 13 项测试通过，暂存源码和原始证据字节摘要核对通过；证据属性改为全部保留原始字节，避免换行转换破坏哈希。独立检出实际 fetch/push 仍失败，未创建 Issue/PR 或声称远端 CI 通过。

- 2026-11-23 B2 续验：Codex 修复 E7 A/B 扫描误报并增加正反例；补齐 E14 真实项目配置复用，基线使用目标配置。实际执行 H1/H3、当次 C1 报告交接及四容器固定/未知/真实项目验证，逐项状态和原件见个人索引；不以健康响应代替五阶段或整组门禁。

## B2：E13–E14 文档要求续做（241880543，2026-11-30）

- 工具：OpenAI Codex。按用户要求读取当前 E13–E14 分工、本人实现和历史证据，继续处理 B2 的修复回滚、报告拒绝、动态重检与独立测试。
- AI 实现 E14 编排修复/最终重检事务边界，复用报告哈希和内层 commit 检查，补统一错误码、12 项契约、独立留证脚本与 CI 工作流，并更新本人报告、ADR、证据索引和任务表。
- 实际本地测试 36 项通过、1 项 Linux 集成跳过；实际 Git 拒绝损坏补丁。报告场景使用有标签的教学 fixture 和生产 HTTP Handler 内存重放；回滚单测注入远端调用和快照传输，均不冒充真实 HTTP、Docker 或整组验收。
- Windows WSL 调用被拒绝，Docker 不在 PATH，Git 传输辅助进程和回环连接也受环境限制。保留环境错误、命令、原始日志、退出码和哈希；未以模拟成功补齐 C7，未重跑四容器，未触发远端 CI、提交/push 或修改线上 PR。
- 本轮原件与历史原件分开存放，旧成功不用于变更后源码的验收。可选 C7 真实 E12 入口已提供但本轮未运行；具体限制见 docs/students/241880543/e13-e14/FOLLOWUP_20261130.md。

## B2：期末可观测性任务（241880543，2026-11-30）

- Codex 读取最新 FINAL_TASKS_B16.md，确认 B2 本轮主责为 /metrics、Prometheus、Grafana 和统一日志；将这一交付与前一轮按旧 E13–E14 文档实施的回滚修复分开记录，保留既有改动和证据。
- AI 实现标准库指标/日志模块、四服务接入、阶段透传、抓取/面板配置、同网络 overlay、采集/本地验证脚本与 11 项新契约，查阅 Prometheus/Grafana 官方格式和 provisioning 文档。
- 实际本地 47 项测试通过、1 项 Linux 集成跳过。指标原件来自真实生产 Handler 的内存 GET；拒绝来自实际 Git fixture 的过期报告；没有模拟成功的四服务链路或伪造 UP。原始 services.log/job-trace.log 只覆盖本地 MDFixer 拒绝。
- 完整收集器实际尝试在线依赖并返回失败，保留 Docker 缺失、WinError 10013 和缺少 Grafana 环境的原始记录。课程 Microservice_Lab 包与云 SSH 待定位，未通过其他途径绕过环境限制，未创建/推送提交或更新线上 PR。
- B2 当前代码、规范、部署步骤和范围见 docs/students/241880543/final/index.md；evidence/microservices/B2-241880543/ 分开保存本轮原件，历史结果不套用于当前源码。

### B2 老师文件核对（2026-11-30）

- Codex 阅读老师新提供的4页期末项目报告/汇报要求全文，结合已经读过的 B16 分工，整理本人主责、配合及全员义务，生成可合并的本人报告段落。
- Microservice_Lab.zip 的身份与大小已确认；按文件传输入口实际下载失败，原生读取无可读内容，因此没有推断包内脚本、虚构接入或要求用户重复上传，改为询问本机路径及 SSH 别名。
- 只修改文档并更新源包，执行代码未变化，复用对应版本的47项通过/1项跳过记录并保留旧源包。B2 云上、课程包接口和远端提交验收仍待完成，不代写其他组员或整组结论。

### B2 读取本地实验包并适配（2026-11-30）

- 用户提供本地ZIP路径后，Codex实际读取并恢复课程文档文件名，核对README、docs/01–03、app、Compose、监控和两个脚本；保存完整来源SHA，导入15份未修改原始源码，不把教师work示例计为本人证据。
- AI实现课程格式的B2独立产物核验，新增12项明确使用人工构造报告的契约；核验工具本身只读既有任务，不运行新E12，不仅凭image_id判交接通过。
- 使用本人历史真实C1/E12归档再次检查，MD/补丁/验证绑定及21条实际DRAFT镜像执行记录通过。原件、来源日期和本次复核命令独立保存；没有声称是新云任务。
- 已补B16接入说明、本人实验记录和当前源包，标明E12 API与自定义四服务入口的区别。未代做B1/B3主责或修改原始教师代码，云SSH、真实监控采集及PR/CI仍待执行。

### B2 提交推送尝试（2026-11-30）

- 用户授权提交、推送后，Codex读取分支、远端、完整改动与既有59项测试证据；实际分支创建返回Permission denied，Git远端查询返回getaddrinfo线程启动失败，未声称提交或推送成功。
- 审查发现两项真实扫描误报，针对环境变量无默认值读取和教师模板的随机生成值作限定识别，保留字面量、默认值、后缀与强格式密钥检测；5项扫描回归通过，当前待发布内容扫描无命中。
- 准备审查快照清单、普通终端发布脚本和说明；脚本拒绝未知改动/错误基线/文件哈希变化，只普通推送并核对远端SHA。本会话只运行只读检查，不更改保护、提权或从其他终端绕过限制。

### B2 故障窗口采集与服务器定位（2026-11-30）

- 用户授权自行查找连接信息后，Codex读取本机SSH配置元数据、相关连接配置位置和项目历史部署记录，定位B16历史地址47.97.103.111，未找到当前用户名或可用SSH别名。电脑控制工具返回CODEX_CLI_PATH不可用；未读取私钥正文、尝试登录口令或绕过网络限制。
- AI补齐query_range窗口采集、业务服务身份/有界标签/计数/累计直方图一致性、日志五阶段完成及时间窗校验，并将Grafana与采集查询限定到devops-business。故障采集始终不申报完整正常验收通过。
- 新增13项显式合成Prometheus/日志响应的消费者回归；另调用真实ServiceMetrics，并以新校验只读复核既有四份本地Handler指标。当前相关测试72项通过、1项Linux集成跳过；扫描器5项另计。没有真实HTTP、Docker或云端结果。
- 更新个人报告、接入规范、服务器定位记录、源码包和发布快照。旧证据不覆盖，当前仍未提交/push，也未代填B1/B3复核、Targets、Grafana或远端CI。

### B2 期末要求与当前交付复核（2026-12-01）

- Codex读取B16分工和老师期末要求全文，检查现有实现与材料，补充HANDOFF_20261201.md，列清本人主责、配合、全员报告/汇报义务及未完成项；本次未改业务源码。
- 实际复跑72项相关测试及5项扫描器回归通过，1项Linux专用测试跳过；另保存生产Handler内存请求、真实Git过期报告拒绝、精确job日志检索、扫描及diff检查原件。再次只读复核本人2026-11-23真实E12的MD/补丁/验证和21条同镜像执行记录，未声称新云任务。
- 只查看SSH文件元数据，未读取私钥；电脑控制初始化失败、历史服务器22端口连接被WinError10013拒绝。未认证、未操作云端、未写受保护Git元数据，也未代填人工复核或远端CI通过。B1及本人仍需结合真实服务器原件进行人工验收。

### B2 已有服务器的SSH采集入口（2026-12-01）

- 用户已提供成功SSH检查的输出，确认e13e14项目、B1仓库路径、业务健康状态与现有监控镜像；标明用户来源，未冒充助手独立实跑。助手进程在当前环境直连仍在认证前被拒绝。
- AI新增collect_b2_ssh.py、b2_ssh_worker.py和7项明确合成响应的消费者契约；通过一次系统OpenSSH登录，在服务器内存中执行已有指标/日志校验，读取现有HTTP、Docker日志和Grafana导出，回传本机新证据目录。密码由系统SSH终端读取，不作为参数或写入文件；Grafana凭据仅在服务端内存使用，检查输出脱敏并保留原始/保存字节哈希。
- 采集入口不部署、重启、修改配置或启动业务任务，不编造job_id；只有真实日志存在时才提取任务链。自动检查不替代Targets页面截图、B1人工复核或PR/CI，整体acceptance_passed保留false。真人仍需在普通PowerShell完成受环境限制的SSH调用，再根据原件验收。

### B2 云端兼容接入及验证修正（2026-12-01）

- AI读取实际B1源码快照，新增兼容入口、部署保护与原项目配置验证入口；保留原业务代码/镜像、既有lab_*和e14-*，复用Grafana真实数据源，新增三面板与阶段指标。用户在普通终端发起SSH后自动回传真实原件，未把测试响应作云证据。
- 首轮真实云部署已确认四服务健康、四Targets UP、四份devops_*指标有效和Grafana三面板创建/导出；完整任务因历史请求缺少profile设置在snapshot前置检查失败，保留失败原件。AI据此修正已有配置匹配与新快照补入，记录来源/哈希，不修改输入项目或编造配置；同时修正Prometheus毫秒边界。
- 部署保护11项本地契约通过，包含确切仓库/提交配置绑定、新快照Git身份和原项目保留、镜像/网络参数及面板不覆盖；另新增窗口精度回归。实际服务端修正后重跑、Targets截图、B1复核和PR/CI仍待取得证据，不代签通过。
- 服务器密码由OpenSSH控制台读取，未进入Python参数、文件或报告。当前助手进程无法直连SSH、Git元数据只读；普通终端步骤由用户执行。最新事实以final/index.md和逐次evidence原件为准。

### B2真实项目自动验收与发布入口（2026-12-01 16:57后）

- 用户在普通终端成功执行修正后的部署验证；AI只读核对124份manifest文件、ZIP哈希、五阶段产物、12条日志、四服务指标及四类范围查询。真实ETA任务为job-b3caf2fc2bba444e8430b12400114f90，MD缺少defaults.h，补丁验证6项通过且最终MISSING为0；原输入仓库/候选文件不变。身份拒绝422且成功快照未变，明确不替代B3服务中断实验。
- 更新本人报告、实验记录、ADR、交付清单及真实证据索引。实际Targets页面截图、B1签署和PR/CI仍待取得，不由AI代签。
- 发布入口新增--pr，使用原Git登录在内存调用固定仓库GitHubAPI；普通推送SHA核对后创建/复用草稿PR，现有PR不编辑，不合并，记录确切提交的实际CI。5项离线契约通过，没有执行真实Git写入、GitHub请求或保存凭据。
- 浏览器控制尝试连接本机服务失败，未获得真实UI截图。由用户按CAPTURE_TARGETS.md在普通终端转发并保存实际页面；没有生成替代截图。
