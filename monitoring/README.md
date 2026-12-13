# B16 可观测性接入（B2 / 241880543）

**2026-12-01实测更新：**现有B1栈四服务指标、四Targets UP、Grafana三面板、真实ETA五阶段及四类范围查询全部通过，完整原件/当前状态见 [交付索引](../docs/students/241880543/final/index.md)。当前服务器使用实际e14-* job和专用兼容入口，续做见 [DEPLOY_EXISTING_SERVER.md](../docs/students/241880543/final/DEPLOY_EXISTING_SERVER.md)。以下初始接入方案及早期采集步骤保留，当前无需重复初始化。

## 已有运行中服务器：先采集

2026-12-01用户实际终端输出确认：仓库为 `/root/241880555/DevOps-G16`，Compose项目为 `e13e14`，四业务容器healthy，Prometheus/Grafana已经运行；当前镜像为 `prom/prometheus:v3.5.1`、`grafana/grafana:13.3.0`。这不等于指标、面板和任务日志已验收通过。

在电脑普通PowerShell执行以下入口，可一次SSH登录采集现有服务，并自动把原件保存回本机仓库：

```powershell
cd 'D:\LearningResources\大三上\DevOps\Project\DevOps-G16'
python scripts/collect_b2_ssh.py
```

按提示在终端输入SSH密码。详细行为、输出位置、缺口判定与限制见 [SSH_COLLECTION.md](../docs/students/241880543/final/SSH_COLLECTION.md)。采集入口不重启或部署服务；下文初始化Compose命令仅供首次部署或经B1确认重建时参考。当前应先取得已有栈的指标与日志原件。

依据 [FINAL_TASKS_B16.md](https://chatgpt.com/library?file_id=libfile_6830fdd4212c8191a5065c493b5e31ee&account_id=personal) §2，为现有 `labs/e13e14` 四服务接入指标、日志和面板。已核对本地教师包，原始源码位于 [Microservice_Lab](../Microservice_Lab/README.md)，本组方案符合 docs/02 使用实际服务名/指标名的规则。课程步骤和两个入口的契约见 [B16/B2 接入说明](../Microservice_Lab/docs/04_B16_B2接入.md)；云上实跑尚待执行。B2 及全员期末范围见 [个人清单](../docs/students/241880543/final/SCOPE_AND_CHECKLIST.md)。

## 服务与指标

| Compose 服务名 | 容器抓取地址 | 当前主机回环端口 | 阶段 |
| --- | --- | --- | --- |
| buildchecker | `http://buildchecker:8080/metrics` | 18081 | full-check、recheck |
| echecker | `http://echecker:8080/metrics` | 18082 | incremental-check |
| draft | `http://draft:8080/metrics` | 18083 | draft |
| mdfixer | `http://mdfixer:8080/metrics` | 18084 | repair |

| 指标 | 含义 | 标签 |
| --- | --- | --- |
| `devops_service_info` | 进程服务身份，值为 1 | service |
| `devops_tasks_total` | 已结束的服务阶段调用次数，包括成功、失败、超时 | service、stage、result |
| `devops_task_failures_total` | 失败或超时的阶段调用次数 | service、stage、result |
| `devops_stage_duration_seconds` | 阶段调用耗时直方图，导出 bucket/sum/count | service、stage、result；bucket 增加 le |

`result` 只取 `succeeded/failed/timed_out`。各已知阶段初始化零值，便于首次执行前采样；计数在进程重启后归零。一次 job 的两次 full-check 属于两次阶段调用，计数不等同于唯一 job 数。耗时从取得业务执行锁后计量，单位秒；日志用毫秒。HTTP 健康检查和指标抓取不增加业务计数。

`job_id/trace_id` 不作为指标标签，以结构化日志关联任务。服务使用线程化 HTTP 入口响应抓取，业务 `/v1/run` 仍持独立锁串行执行。模块只使用 Python 标准库，不增加现有课程镜像的 pip 依赖。

## 统一日志契约

| 字段 | 约定 |
| --- | --- |
| timestamp | ISO 8601、UTC，包含 `+00:00` 时区和毫秒 |
| service | 上表的 Compose 服务名 |
| level | 正常事件 INFO；失败事件 ERROR |
| job_id / trace_id | 原请求透传；合法任务的全阶段保持一致；无法解析的请求为 null |
| stage | 上表中的有界阶段名；编排明确区分 full-check 与 recheck |
| event | stage_started、stage_succeeded、stage_failed、stage_timed_out |
| duration_ms | 非负毫秒；started 事件为 0 |
| error_code | 失败或超时必填，如 STALE_REPORT、REPAIR_REJECTED、TIMEOUT |
| retry_count | 非负整数，原请求未指定时为 0；本模块不增加自动重试 |

保留旧读者所需的 `role/elapsed_ms/status`，不输出整个请求、异常原文或凭据。每条业务事件独占一行 JSON。B1/B3 在自己的服务中可复用 `labs/e11e12/observability.py` 的 `ServiceMetrics` 和 `log_event`；请求透传现有 job/trace，不在阶段服务内重新生成。

## 云服务器接入

以下在本组云服务器仓库根目录执行。使用与既有四服务相同的 Compose 项目名，并以 B1 的最终编排为准。先在本地 env 文件填写绝对 E14_ROOT、已验证的 E14_IMAGE 和 Grafana 管理员密码；不要把实际 env 文件加入 Git。

```bash
mkdir -p work
cp monitoring/.env.example work/b16-monitoring.env
# 编辑 work/b16-monitoring.env，填写上述值。
PROJECT=b16  # 改为本组现有的 Compose 项目名
dc=(docker compose --project-name "$PROJECT" --env-file work/b16-monitoring.env \
  -f labs/e13e14/compose.yaml -f monitoring/compose.observability.yaml)
"${dc[@]}" config --quiet
"${dc[@]}" config --services
"${dc[@]}" up -d
"${dc[@]}" ps
```

overlay 只补充 Prometheus/Grafana，沿用四服务的同一 Compose 默认网络。Prometheus 通过服务名和 8080 抓取，Grafana 数据源固定为 `http://prometheus:9090`。依赖等待 healthcheck；启动后验证六服务状态。主机端口默认 Prometheus 19090、Grafana 13000，均只绑定回环地址。

默认监控镜像标签为 `prom/prometheus:v3.16.0` 和 `grafana/grafana:13.3.2`，来源是 2026-11-30 查阅的官方发布页；尚未在本环境拉取或运行。服务器可在 env 中指定已核验的固定镜像，留存实际 image ID/digest。

## 面板与证据

数据源和面板随容器自动 provisioning，面板 UID `b16-observability`，三个面板分别显示 `up`、按服务/结果累计计数、按服务/阶段的耗时 p95。面板使用 UTC。没有阶段调用的时间窗可无 p95 数据，不填造零值。

运行真实五阶段 job 后，在同一服务器收集本次原件：

```bash
# 将实际密码放入当前进程环境；下面的脚本不会输出该值。
# GRAFANA_ADMIN_USER 缺省为 admin。
python3 scripts/collect_observability.py \
  --project "$PROJECT" --env-file work/b16-monitoring.env \
  --job 实际job_id --trace 实际trace_id \
  --out evidence/microservices/B2-241880543/server-01
```

收集器保留 Compose config 退出码、ps、四服务日志、四份 `/metrics`、Prometheus Targets/瞬时查询/时间范围查询原始响应、Grafana 面板/数据源原始响应，以及精确匹配 job_id 的 `job-trace.log`。完整验收要求四目标 UP，五个阶段都有开始和成功终态（包括独立的 recheck），trace 一致且日志落在指标时间窗内。四份指标还须通过服务身份、有界标签、失败计数和累计直方图一致性校验。`--env-file` 供 Compose 使用；Grafana API 认证单独从进程的 `GRAFANA_ADMIN_PASSWORD` 读取，不解析/执行 env 文件。

B3 故障窗口使用 `--allow-down`，并指定覆盖故障前、中、后的 UTC 起止时间。先让四服务被抓取至少两次，再执行任务；恢复后等到 Prometheus 再次抓取，再选结束时间。例中的时间和任务身份必须替换为实际值：

```bash
python3 scripts/collect_observability.py \
  --project "$PROJECT" --env-file work/b16-monitoring.env \
  --job 实际job_id --trace 实际trace_id --allow-down \
  --window-start '2026-11-30T08:00:00Z' --window-end '2026-11-30T08:15:00Z' \
  --range-step 5 --since 30m \
  --out evidence/microservices/B2-241880543/fault-01
```

默认窗口为采集开始前30分钟，间隔5秒；自定起止时间必须同时提供并带时区，最长24小时，最多11000个间隔。`--since` 控制 Docker 日志保留范围，应覆盖整个指标窗口；它不代替 `--window-start/--window-end`。查询按 `job="devops-business"` 限定本组目标。`range-{up,task-results,failures,stage-p95}.raw` 保存 Prometheus 原始矩阵，旁边 JSON 记录 URL/响应哈希；summary.json 记录窗口、样本量、序列完整性和各服务 down 样本数。空闲阶段的 p95 NaN 保留为缺失值，不改成0。

确认 Targets 报告某目标 down 时，该目标 HTTP 抓取不可用会单独记录；返回了错误服务或无效指标仍是校验错误。故障模式可留存未完成链路和部分时间序列，始终 `acceptance_passed=false`，即使恢复后全 UP 也只输出 COLLECTED。完整正常任务应另收一份不带 `--allow-down` 的证据。已有日志可用 `--trace-only --logs-file services.log` 独立检索，该模式只验证日志；不指定窗口时可以处理历史日志。

Targets UI 截图须来自服务器实际 Targets 页；可经 SSH 端口转发访问 19090。Grafana 有已生成的三面板 JSON，实际部署后另保存 API 导出响应或截图。当前代码检查和本地 Handler 输出不能代替这些运行证据。

## 本地回归

```bash
PYTHONPATH=labs/e11e12:labs/e8e10 python3 -m unittest discover -s labs/e13e14 -p 'test_*.py' -v
python3 scripts/verify_observability.py --out work/b2-observability-local-01
```

最后一条使用真实生产 Handler 的内存请求和真实 Git 拒绝过期报告，保存四份指标格式与 MDFixer 日志，不建立网络连接，不把任务/Targets/容器模拟成成功。

参考：[Prometheus 文本格式](https://prometheus.io/docs/instrumenting/exposition_formats/)、[Grafana provisioning](https://grafana.com/docs/grafana/latest/administration/provisioning/)、[Prometheus 发布页](https://prometheus.io/download/)、[Grafana 发布页](https://grafana.com/grafana/download/)。
