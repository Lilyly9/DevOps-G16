# E3 并行测试基线 —— 任务分配（A 组 3 人 / B 组 3 人）

> **依据**：课程《E3_并行测试基线_20260910.pptx》（39 页）与《E2 成员分工与交付物说明.pdf》。
> **角色延续**：A1 = BuildChecker、A2 = EChecker、A3 = 公共任务模型/一致性检查；B1 = DRAFT、B2 = MDFixer、B3 = 公共设计文档。
> **填表口径**：本文档只写 `A1/A2/A3/B1/B2/B3` 角色代号，姓名、Git 作者名与提交 SHA 由本人在 §8 补填，不由他人代填。

---

## 0. E3 一句话目标

E3 **不要求实现四个服务**，而是为四个服务各准备一份"**能判断对错、别人能重跑**"的测试基线：

| 基线要素 | 具体要求 |
| --- | --- |
| 固定的项目版本与环境 | 真实 commit SHA + 工具版本 + OS/架构 |
| 本次修改或故障是什么 | MD / RD、C0→C1→C2 变化、构建失败、故意注入的坏候选 |
| 预期输出及判断依据 | 程序输出、退出码、预期发现清单、**依据说明** |
| 可重新执行的命令 | README 里别人照着敲就能复现 |
| 实际运行或失败记录 | 原始日志与退出码；未完成也要记录卡点 |

**成功判据**：换一个组员、换一台机器，按 README 执行能得到同样的观察结果；且"人工预期答案"与"实际运行日志"分得清楚。

---

## 1. 四个服务的测试基线（对应 PPT E3/4）

| 工具 | 准备输入 | 预期证据 | 归属 |
| --- | --- | --- | --- |
| BuildChecker | `main.c` / `Makefile` / 头文件 | MD、RD 及人工依据 | A1 |
| EChecker | C0 / C1 / C2 与历史图预期 | 错误变化与命令变化 | A2 |
| DRAFT | README、源码、构建命令 | 成功输出、失败日志 | B1 |
| MDFixer | 固定 MD 报告、Makefile | Patch、验证与拒绝案例 | B2 |

> 先各自独立准备样本，**E12 才接入另一组的真实数据**。E3 阶段两组不需要互相等待。

---

## 2. 组级清单（对应 PPT E3/5、E3/6、E3/10）

**A 组：为全量检测和增量检测准备可判断对错的输入**

- MD / RD：一个缺失声明、一个冗余声明及人工依据
- C0：记录声明正确的初始提交和构建配置
- C1 / C2：一次新增 `include`，一次只改编译命令
- 保存：真实 SHA、预期报告、命令、输出与失败记录

**B 组：环境生成和依赖修复可并行准备**

- DRAFT：选择项目，写明构建和功能验证命令
- 失败样例：保存可定位的构建失败日志
- MDFixer：准备固定 MD 报告及其对应 Makefile
- 参考答案：说明期望补丁和怎样判断修复有效

**共同提交要求（PPT E3/10）**

- 共同信息：README、环境、命令与日志；仓库、SHA 与个人贡献
- 未完成也要记录：当前代码与失败日志、卡在哪里、试过什么、下一步

---

## 3. 目录与命名规范（对应 PPT E3/13）

课程**实验包**结构（若已从课程获取，直接在其内工作）：

```text
E3实验包/
  fixtures/md-rd/            # 课程人工样例源码
  fixtures/commits/C0 C1 C2/ # 真实提交
  fixtures/draft/
  scripts/run_lab.py         # 基线生成器
  scripts/verify_docker.py
  work/本次运行/             # 真实 Git 提交与参考修复 + observations.json / commands.json
  evidence/linux-verified/   # 实际命令与观察结果
```

本仓库（`DevOps-G16`）用于保存**我们自己产出**的证据与人工答案，镜像同一套结构：

```text
e3/
  README.md                  # E3 基线总表 + 复现命令（A3 + B3 共维护，全员确认）
  env/                       # 环境点检输出（版本号、OS、CPU 架构）
  fixtures/
    md-rd/                   # A1：MD/RD 样例快照（main.c / config.h / unused.h / Makefile / Makefile.before）
    commits/C0/ C1/ C2/      # A2：三个真实提交的内容快照与构建配置
    draft/                   # B1：README、main.c、Makefile、Dockerfile.broken、Dockerfile.reference
    mdfixer/                 # B2：固定 MD 报告、Makefile.before、reference.patch、四种声明风格样例
  expected/                  # 人工预期答案与判断依据（与真实日志严格分开）
    buildchecker-md-rd.json
    echecker-c0-c1-c2.md
    draft-sample.md
    mdfixer-reference.md
  work/<run-id>/             # 实际运行记录：commands、observations、原始日志、退出码
  evidence/linux-verified/   # A1：strace 原始跟踪
```

**命名纪律**

- 每次运行**新建** `work/<日期-编号>/`，不覆盖旧证据
- 人工答案一律标注来源：`provenance: "INSTRUCTOR_ORACLE"`（课程样例）或 `MANUAL_EXPECTED`（我们自己的预期）
- **人工报告不得计入工具准确率**（PPT E3/23）
- 日志文件名带版本：`c0-clean-build.log`、`c2-incremental.log`

---

## 4. 角色任务总表

| 角色 | 任务 | 主要交付物 | 验收条件 |
| --- | --- | --- | --- |
| **A1** | MD/RD 人工基线与"实际读取"证据 | `e3/fixtures/md-rd/`、`e3/expected/buildchecker-md-rd.json`、`e3/evidence/linux-verified/` | 两个故障各有一条可核验依据；strace 能指到 `config.h` 的读取 |
| **A2** | C0/C1/C2 真实提交链与增量基线 | `e3/fixtures/commits/C0\|C1\|C2/`、`e3/expected/echecker-c0-c1-c2.md` | 三个 SHA 可 checkout；各版本输出与预期发现一致（10 / 12 / 增量12、clean19） |
| **A3** | A 组公共口径、环境点检与一致性校验 | `e3/env/`、`e3/README.md` 的 A 组段、校验脚本 | 目录/命名对齐；证据字段与 `contracts/task.schema.json` 不冲突；可一键检查证据齐全 |
| **B1** | DRAFT 样本 + 失败/成功双层判据 | `e3/fixtures/draft/`、`e3/expected/draft-sample.md` | `make && ./hello` 输出 `hello E3`、退出码 0；`Dockerfile.broken` 失败日志可定位 |
| **B2** | MDFixer 固定输入、参考补丁与拒绝案例 | `e3/fixtures/mdfixer/`、`e3/expected/mdfixer-reference.md` | 四种声明风格各有一份参考修复；修复有效性有"再改头文件也重建"的证据 |
| **B3** | B 组公共口径、基线总表与文档沉淀 | `e3/README.md` 的 B 组段、`docs/backlog.md`、`docs/adr.md` | 全员确认的基线总表；E3 未决项进 Backlog |

---

## 5. A 组任务明细

### A1｜BuildChecker：MD / RD 人工基线（PPT E3/16–23、29）

| ID | 任务 | 命令 / 操作 | 预期观察 | 产物 |
| --- | --- | --- | --- | --- |
| A1-1 | 环境检查 | `git --version`、`make --version`、`cc --version`、`python3 --version`、`strace --version` | 记录 OS 与 CPU 架构、编译器与 GNU Make 版本 | `e3/env/toolchain-<成员>.txt` |
| A1-2 | 生成样例与真实提交 | `cd E3实验包 && python3 scripts/run_lab.py`，记下末行 `EVIDENCE_DIR=...` | 自动创建样例副本、C0/C1/C2 tag、固定报告与参考补丁 | 生成的 `work/<本次时间>/` 路径记录 |
| A1-3 | MD/RD 故障项目对照 | 样例源码：`main.c` 内含 `#include "config.h"`；`Makefile` 写 `main.o: main.c unused.h` | `config.h` 被读取但未声明 → **MD**；`unused.h` 被声明但未读取 → **RD** | `e3/fixtures/md-rd/` 源码快照 |
| A1-4 | 第一次完整构建 | `cp -R fixtures/md-rd /tmp/e3-md-rd-<编号> && cd ... && make && ./app` | 输出 `1`；`config.h` 存在所以编译会成功——**此时不能据"成功"判断声明正确** | `work/<run>/md-rd-clean.log` + 退出码 |
| A1-5 | 只修改头文件（MD 后果） | 改 `config.h`：`#define VALUE 1` → `2`，确认其 mtime 晚于 `main.o`，然后 `make && ./app` | **仍输出 `1`**（Make 认为 `main.o` 不需要更新，程序成功但结果过时） | 修改前后内容 + `md-rd-touch-header.log` |
| A1-6 | 与 clean build 对照 | `make clean && make && ./app` | 输出 `2`；`1` vs `2` 的差异证明确有漏重建 | `md-rd-clean-rebuild.log` |
| A1-7 | 观察 RD 后果 | 改 `unused.h`（仅改注释 `/* still unused */`）后 `make` | 再次出现 `cc -c main.c -o main.o`、`cc main.o -o app`（功能不变但多余编译） | `md-rd-redundant.log` |
| A1-8 | 保存固定发现报告 | 按 PPT 格式写报告，含 `provenance` 与两条 `findings`，并写每条依据 | MD：`main.o → config.h`；RD：`main.o → unused.h` | `e3/expected/buildchecker-md-rd.json` |
| A1-9 | Linux 原始跟踪证据 | 在自己的 Linux 副本：`make clean`；`strace -ff -o trace.log -e trace=%file,%process make`；`grep config.h trace.log*`；`make -pn` | 能记录进程、路径与文件访问；区分编译器与构建器的读取 | `e3/evidence/linux-verified/trace.log*`、`make-pn.txt` + 观察说明 |

- 报告骨架（照抄 PPT E3/23 字段，值按实际填写）：

```json
{
  "provenance": "INSTRUCTOR_ORACLE",
  "findings": [
    { "type": "MISSING",    "target": "main.o", "dependency": "config.h" },
    { "type": "REDUNDANT",  "target": "main.o", "dependency": "unused.h" }
  ]
}
```

- **必须写清的一句结论**：`只看到 openat 还不足以直接判 MD`，本阶段只是原始证据，构图与归一化留给 BuildChecker（PPT E3/29）。
- **Mac 提示**：构建行为可看 Mac，`strace` 只在 Linux 环境做（PPT E3/7、E3/16）。系统头文件不在本人工答案集合内。

### A2｜EChecker：C0 / C1 / C2 增量基线（PPT E3/24–28）

| ID | 任务 | 内容 | 预期观察 | 产物 |
| --- | --- | --- | --- | --- |
| A2-1 | C0 初始正确版本 | `main.c` 含 `#include "config.h"`，输出 `BASE + MODE`（默认 `MODE=0`）；`Makefile` 写 `main.o: main.c config.h` | clean build 输出 **10**；`main.o` 的项目依赖已声明；**这份 commit 的图可作历史基线** | `e3/fixtures/commits/C0/` + SHA |
| A2-2 | C1 增加 include 但漏声明 | `main.c` 增加 `#include "feature.h"`，输出 `BASE + FEATURE + MODE`；新增 `feature.h`：`#define FEATURE 2`；`Makefile` 保持 `main.o: main.c config.h` | C1 输出 **12**，但**这并不说明无 MD**；随后只改 `feature.h` 才显示漏重建；预期发现 **`main.o` 缺 `feature.h`** | `e3/fixtures/commits/C1/` + SHA |
| A2-3 | C2 只改编译命令 | `CFLAGS = -O0` → `-O0 -DMODE=7`，源码保持 C1；用 `make -n -B main.o` 取命令快照 | **增量 = 12；clean = 19**（普通 make 的时间戳检查漏掉命令变化） | `e3/fixtures/commits/C2/` + 命令快照 |
| A2-4 | 基线选择与配置记录 | 记录历史基线用 C0 的图；固定构建配置 `MODE=0` | 基线版本与配置必须匹配，否则增量不可比（E2 已定的 `baseline.configuration_id` 口径） | `e3/expected/echecker-c0-c1-c2.md` |
| A2-5 | 增量 vs 全量对照 | 按 PPT E3/28 表填实测值 | 见下表 | 对照表 + 日志 |

| 版本 | 人工预期发现 | 程序行为（实测填写） |
| --- | --- | --- |
| C0 | 无 MD/RD（本例范围） | clean = 10 |
| C1 | MD：`main.o → feature.h` | clean = 12 |
| C2 | 上述 MD 仍存在 | 增量 = 12；clean = 19 |

- 每个版本都要保存：**真实 SHA（git tag `C0`/`C1`/`C2`）**、构建命令、输出、退出码、失败记录。
- 后续交给 E10/E12：真实增量/全量报告一致性、报告差异与耗时（现在**不做**，只在文档里留接口）。
- 判定基线是否成立的自检：`C2` 用 C1 的产物构建时仍输出 `12`，`make clean` 后才输出 `19`——这条差异就是"命令变化未被普通重建捕获"的证据。

### A3｜A 组公共口径、环境与一致性校验（沿用 E2 的 A3 职责）

| ID | 任务 | 内容 | 产物 / 验收 |
| --- | --- | --- | --- |
| A3-1 | 目录与命名规范落地 | 按 §3 建立 `e3/` 骨架，规定 `work/<run-id>/`、日志命名、人工标签写法 | 骨架可被 A1/A2 直接使用；无重名冲突 |
| A3-2 | 环境记录模板与汇总 | 汇总 A 组各人的工具链版本、OS、CPU 架构 | `e3/env/README.md` + 各人输出文件 |
| A3-3 | 与 E2 公共模型对齐 | 检查 E3 证据字段与 `contracts/task.schema.json`（`artifact_id`/`type`/`uri`/`producer_job_id`/`configuration_id`）不冲突；E3 需新增字段时先记 Backlog，不擅自改公共 Schema | 对齐检查结论写入 `e3/README.md` |
| A3-4 | 基线清单表模板 | "版本 / 配置 / 命令 / 预期 / 实际 / 依据 / 出处"七列 | 模板 + A1/A2 填完 |
| A3-5 | 证据齐全性校验 | 写或复用校验脚本，检查：预期文件存在且标注来源、每个 work/<run> 有命令与日志、SHA 可 checkout | `e3/validate_e3.py`（或说明复用 E2 脚本的办法），运行退出码 0 |
| A3-6 | A 组 README 段 | 汇总 A 组基线、复现命令、已知限制 | `e3/README.md` A 组段 |

---

## 6. B 组任务明细

### B1｜DRAFT：样本项目 + 失败/成功双层判据（PPT E3/30–33）

| ID | 任务 | 内容 | 预期观察 | 产物 |
| --- | --- | --- | --- | --- |
| B1-1 | 准备 DRAFT 样本 | 用课程人工样例 Tiny Greeting：`fixtures/draft/main.c`、`Makefile`、`README` | README 给出：构建 `make`；验证 `./hello` | `e3/fixtures/draft/` |
| B1-2 | 第一层：编译通过 | 执行 `make` | 退出码 **0**；可执行文件确实生成；保存构建日志 | `work/<run>/draft-build.log` |
| B1-3 | 第二层：功能验证 | 运行 `./hello` | 标准输出 **`hello E3`**；进程退出码 **0** | `work/<run>/draft-run.log` |
| B1-4 | 失败样例：故意缺工具链 | `Dockerfile.broken`：`FROM python:3.13-slim` + `COPY main.c Makefile ./` + `RUN make` + `CMD ["./hello"]` | 构建**非零退出**；日志可定位到 **`make: not found`** | `e3/fixtures/draft/Dockerfile.broken` + 失败日志 |
| B1-5 | 参考修复与验证 | `Dockerfile.reference` 增加 `RUN apt-get update && apt-get install -y --no-install-recommends gcc make libc6-dev && rm -rf /var/lib/apt/lists/*` | 构建成功；`docker run --rm <image>` 输出 `hello E3` | `Dockerfile.reference`、Dockerfile diff、build 退出码、日志、**镜像 ID** |
| B1-6 | 样本清单 | 按 PPT E3/33 填：项目项 / 来源 / 输入 / 命令 / 失败候选 / 参考成功 | 别人按清单能重跑 | `e3/expected/draft-sample.md` |

- 记录纪律：**记录所用项目版本与环境**；容器内也要能通过同一验证（PPT E3/30）。
- 失败日志是后续"修复方法"的输入，不要删（PPT E3/31）。

### B2｜MDFixer：固定输入、参考补丁与拒绝案例（PPT E3/34–38）

| ID | 任务 | 内容 | 预期观察 | 产物 |
| --- | --- | --- | --- | --- |
| B2-1 | 固定 MD 报告与对应 Makefile | 给修复器的输入：`main.o` 缺 `config.h` 的**固定报告** + 同一源码版本的 `Makefile`（`Makefile.before`）+ 构建命令与行为测试 | 修复前可重现的旧值（改 `config.h` 后仍输出 `1`） | `e3/fixtures/mdfixer/` |
| B2-2 | 四种声明风格的参考修复 | 按下表各写一份参考补丁 | 四种都能让"再改头文件"触发重建 | `reference.patch` + 四份对比说明 |
| B2-3 | Patch 应用与检查 | `cp Makefile.before Makefile`；`make clean`；`git apply --check reference.patch`；`git apply reference.patch`；`make clean && make`；再把 `config.h` 改成 `VALUE 3` **不 clean** 直接 `make && ./app` | 修复后 clean 输出新值；**再改一次头文件应自动重建**，输出 **3** | 完整命令记录 + 日志 |
| B2-4 | 隐式规则与 `.d` 文件 | `%.o: %.c` 用 `$(CC) -MMD -MP -c $< -o $@`；`-include main.d`；检查生成的 `main.d`（`main.o: main.c config.h`） | 首次缺少 `.d` 不报错；再改头文件能重建 | `main.d` 样例 + 行为日志 |
| B2-5 | 无效候选与恢复 | 原始副本（可构建可测试）→ 候选修改故意加入失败命令 → 验证失败（`make` 非零退出）→ 恢复原 `Makefile` → 构建和测试再次通过 | 验证失败的候选**不被接受**；必须有恢复记录 | 失败日志 + 恢复后通过日志 |
| B2-6 | 参考答案与判据 | 写"期望补丁 + 怎样判断修复有效" | 明确判据：**不能只靠 clean 成功证明 MD 修好了** | `e3/expected/mdfixer-reference.md` |

四种声明风格（PPT E3/35）：

| 风格 | 原声明方式 | 参考修复 |
| --- | --- | --- |
| Target | `main.o: main.c` | 直接补 `config.h` |
| Macro | `main.o: $(DEPS)` | 在 `DEPS` 中补 `config.h` |
| Hybrid | `main.c $(HEADERS)` | 保留直接项，更新头文件宏 |
| Implicit | `%.o: %.c` | 编译生成 `.d`，再 `include` |

- 顺带清理（E2 遗留）：仓库根存在 0 字节文件 `contracts/mdfixer`，疑似误建；B2 在本阶段把它改成目录 `contracts/mdfixer/` 并按 E2 要求补 `request.json`/`response.json`，或说明保留原因。
- MDFixer 只消费 `type == MISSING` 的发现；不要修 RD（E2 已定口径）。

### B3｜B 组公共口径与文档沉淀

| ID | 任务 | 内容 | 产物 / 验收 |
| --- | --- | --- | --- |
| B3-1 | B 组目录与命名对齐 | 与 A3 统一 `e3/` 骨架、`work/<run-id>/`、日志与人工标签写法 | B1/B2 产物位置与 A 组一致 |
| B3-2 | E3 基线总表 | 四服务 × 版本/配置/命令/预期/实际/依据，"全员确认"后才算完成 | `e3/README.md` 总表 |
| B3-3 | 文档沉淀 | 把 E3 的基线清单、版本策略、证据位置、未决项写入 `docs/backlog.md`（任务/负责人/产物/验收条件）与 `docs/adr.md`（为什么这样定） | 两份文档首次落地（E2 时仍为空） |
| B3-4 | 相互检查执行与记录 | 按 §10 四个问题逐项检查 A/B 产物，记录问题与修正 | 检查记录 + 修正后的产物 |
| B3-5 | 汇总贡献记录 | 汇总 B 组及全员的 `AI_USAGE.md`、`CONTRIBUTIONS.md` 段落 | 六人条目齐全（姓名由本人填） |

---

## 7. 公共与全员任务

| 任务 | 负责人 | 内容 | 验收 |
| --- | --- | --- | --- |
| README（E3 总表与复现命令） | A3 + B3 共维护 | 环境、命令、目录、如何重跑 | 别人照着 README 能跑通 |
| 环境与命令记录 | 全员 | 每人用自己的环境跑一遍并留证 | 有版本号、命令、输出 |
| 失败与未完成记录 | 全员 | 卡在哪里、试过什么、下一步 | 每条失败记录能定位到具体版本 |
| `AI_USAGE.md` | 每人写自己，B3 汇总 | 用了什么 AI、问了什么、建议被采纳/修改/拒绝、如何验证 | 与 E2 同样的四项格式 |
| `CONTRIBUTIONS.md` | 全员，B3 汇总 | 负责文件 + commit SHA + 作者 | SHA 可 `git log` 追到 |
| 人工/实际分离检查 | A3 + B3 | 确认 `expected/` 与 `work/` 不混、`ORACLE` 标签正确 | 抽查无混写 |

---

## 8. 提交与可追溯要求

| 角色 | 姓名 | Git 作者 | E3 至少提交内容 | SHA（本人填） |
| --- | --- | --- | --- | --- |
| A1 | 待补 | `illusiri`（E2 已有） | `e3/fixtures/md-rd/`、`e3/expected/buildchecker-md-rd.json`、`e3/evidence/linux-verified/` | |
| A2 | 万宇 | `adscfe`（E2 已有） | `e3/fixtures/commits/C0|C1|C2/`、`e3/expected/echecker-c0-c1-c2.md` | 真实提交：C0 `ca57cfb89643e19f0c2ab73637ae2f962f8f7658`、C1 `ef88dd77c8a452fb4f11b2978d0e1157f425e1db`、C2 `900d64c1a60d81d106beb84e4c4593cb576e5a92`（tag C0/C1/C2，已推送）；快照与脚本 `094cb98`；实测证据 `883a94e`；人工预期与本人记录 `f04ea26`，另见 `e3/A2_README.md` |
| A3 | 待补 | 待补 | `e3/env/`、`e3/validate_e3.py`、`e3/README.md` A 组段 | |
| B1 | 待补 | 待补 | `e3/fixtures/draft/`、`e3/expected/draft-sample.md` | |
| B2 | 待补 | 待补 | `e3/fixtures/mdfixer/`、`e3/expected/mdfixer-reference.md` | |
| B3 | 待补 | 待补 | `e3/README.md` 总表、`docs/backlog.md`、`docs/adr.md` | |

**提交纪律**

- 每人的提交只改自己负责的目录，**不代填他人姓名/贡献/SHA**
- 提交信息前缀：`feat(e3):`、`test(e3):`、`docs(e3):`、`fix(e3):`
- 不要提交：被检测项目的构建产物、容器镜像、大体积 trace 原始包（只留关键摘要 + 说明）

---

## 9. 排期与并行关系

```mermaid
graph LR
  S[第0步: 环境点检 + e3/ 骨架<br/>A1/A3 + B3] --> A1[A1 MD/RD 对照实验]
  S --> A2[A2 C0/C1/C2 提交链]
  S --> B1[B1 DRAFT 样本与双层判据]
  S --> B2[B2 固定MD报告与参考补丁]
  A1 --> A1b[A1 strace Linux 证据]
  A2 --> A2b[A2 增量 vs 全量对照]
  B1 --> B1b[B1 失败/成功镜像取证]
  B2 --> B2b[B2 无效候选与恢复]
  A1b --> CHK[相互检查 + 文档汇总<br/>A3 + B3]
  A2b --> CHK
  B1b --> CHK
  B2b --> CHK
  CHK --> FIN[README / AI_USAGE / CONTRIBUTIONS 补齐并提交]
```

- **阶段一（半天）**：环境点检、`e3/` 骨架、规范落地（A1/A3、B3）。四个主线任务**同时开工，互不阻塞**。
- **阶段二（1.5 天）**：A1-4~A1-8、A2-1~A2-3、B1-1~B1-5、B2-1~B2-4。
- **阶段三（1 天）**：A1-9（Linux trace）、A2-5（对照表）、B2-5（拒绝与恢复）、B1-6/B2-6 参考答案。
- **阶段四（半天）**：相互检查 → 修正 → 文档与贡献记录 → 提交。
- **硬约束**：E3 不需要 A/B 两组互等；**E12 才接入真实数据联调**。

---

## 10. 验收清单（对照 PPT E3/11 的四个相互检查问题）

检查人：A 组查 B 组、B 组查 A 组，结论由 A3 + B3 汇总记录。

- [ ] 别人能按 README 运行吗？（命令可复制、路径不越出仓库、环境版本写全）
- [ ] 人工答案和实际日志分清了吗？（`expected/` 有 `ORACLE`/人工标签；`work/` 是真实输出）
- [ ] 预期结果能说明依据吗？（MD/RD 各有一条原因；C0/C1/C2 每个版本有预期发现 + 行为）
- [ ] 失败记录能定位到具体版本吗？（日志带版本、命令、退出码、SHA）

**四服务证据就绪判断**

- [ ] BuildChecker：MD、RD 两种发现各有可核验依据 + Linux 原始跟踪
- [ ] EChecker：C0/C1/C2 三个真实 SHA + 每个版本的预期变化 + 增量/全量差异
- [ ] DRAFT：`hello E3` 成功输出 + `make: not found` 失败日志 + 镜像 ID
- [ ] MDFixer：固定 MD 报告 + 四种声明风格参考补丁 + 无效候选拒绝与恢复记录

---

## 11. 风险与待确认项

| 项 | 说明 | 处理 |
| --- | --- | --- |
| 课程实验包未取得 | 本机未找到 `E3实验包/`（`run_lab.py`、`fixtures/`） | 取得后按 §3 对齐；未取得时用手工等价做法产证据，并在 README 标注"手工等价" |
| `strace` 环境 | Windows/Mac 无原生 `strace`，需 Linux | A1 在 Linux 环境（或 E3/40 的 Docker 实验镜像）完成；Mac 只做构建行为 |
| C2 命令变化 | 普通 make 可能不触发重建，容易被误判为"无问题" | 用 `make -n -B main.o` 命令快照 + clean 对照（12 vs 19）留证 |
| 人工答案被当作工具结果 | 会污染后续准确率评估 | 所有人工文件带 `provenance`；README 明确"人工样例不计入工具准确率" |
| `contracts/mdfixer` 是 0 字节文件 | E2 遗留，应为目录 | B2 在本阶段改为目录并补 E2 的 `request.json`/`response.json`，或说明保留原因 |
| `docs/` 尚不存在 | E2 的 `backlog.md`/`adr.md` 未落地 | B3 在 E3 首次落地，并作为 E3 未决项的去处 |
| E3 后置任务 | E4 环境与密钥、E5 BuildChecker/DRAFT、E8 EChecker/MDFixer、E10 增量/全量一致性、E12 真实数据联调 | 本阶段只留接口与证据，不实现服务 |

---

*本文件为 E3 任务分配，随进展由 A3 与 B3 共同更新；姓名、Git 作者与提交 SHA 由本人补填。*
