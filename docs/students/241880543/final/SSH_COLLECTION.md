# 当前服务器的 B2 采集入口

当前四服务指标、Grafana三面板、真实项目五阶段及四类范围查询已通过自动检查，无需重复部署。部署续做请见 [DEPLOY_EXISTING_SERVER.md](DEPLOY_EXISTING_SERVER.md)，命令为 `python scripts/collect_b2_ssh.py --deploy-b2`；下文普通采集命令只读已有状态，不启动业务任务。

用户提供的实际终端输出已确认：主机 `iZbp106a3t3mzz3nfabuarZ`，用户root，仓库 `/root/241880555/DevOps-G16`；Compose项目为 `e13e14`。四个业务容器healthy，Prometheus/Grafana运行中，镜像为 `course-e11e12:241880555`、`prom/prometheus:v3.5.1`、`grafana/grafana:13.3.0`。六容器状态最初来自用户终端输出；随后真实SSH采集已证明Targets、四份指标和面板结果，详见LIVE_FINDINGS_20261201.md。完整任务链仍需重跑。

本会话SSH仍在建立连接时被环境拒绝。因此，由用户在电脑上的普通PowerShell执行下面的入口；采集结果自动保存到本机当前仓库，供后续直接核查，不必逐条复制API输出。

```powershell
cd 'D:\LearningResources\大三上\DevOps\Project\DevOps-G16'
python scripts/collect_b2_ssh.py
```

提示密码时在终端输入服务器密码即可。程序只调用一次系统OpenSSH，沿用已确认的known_hosts；密码不作为参数，也不进入Python程序、文件或报告。首次尚未确认主机指纹时应先按已有SSH登录流程核对主机；本例用户已完成。

入口读取已有六容器的状态、实际镜像与挂载、当前仓库身份、四份HTTP指标、Prometheus Targets及瞬时/范围查询、Grafana健康/数据源/面板导出，以及最近48小时各服务最多50000行日志。它使用现有Grafana容器环境中的API凭据，在服务器回环地址发起请求；凭据仅在内存使用，不导出docker inspect完整内容，不跟随HTTP重定向，输出额外检查已知凭据是否需要脱敏。

采集不部署、重启或修改服务器配置，也不启动业务任务；远程校验器通过SSH临时在内存执行，复用本地经过测试的指标/日志验证模块，服务器磁盘不写采集文件。原件、哈希及必要的脱敏标记自动保存到本机新的 `evidence/microservices/B2-241880543/ssh-live-<UTC时间>/`，旧证据不覆盖。每份采集另保留ZIP和执行源文件哈希。

会优先选择日志中最新的完整成功五阶段任务；没有完整任务时保留真实的部分任务，或将job_id记录为null，不编造任务身份。也可明确指定本次实际任务：

```powershell
python scripts/collect_b2_ssh.py --job 实际job_id
```

主机、仓库、项目参数缺省值已与用户输出一致，需要变更时可使用 `--host`、`--remote-repo`、`--project`。`--check`只验证本地入口，不连接服务器，不产生云端证据。

终端输出的新目录和 `summary.json` 包含所有检查项与缺口。`AUTOMATED_CHECKS_PASSED`仅表示该次自动检查通过；`COLLECTED_WITH_GAPS`及退出码2表示已采集，但仍有缺口；退出码1表示连接或传输失败。所有模式的 `acceptance_passed` 均为false，因为Targets实际页面截图、B1人工复核、PR/CI引用及当次B1/B3实验仍需分别核对，不能由自动采集代填。

如果服务器采用了与本地B2方案不同但有效的指标名、日志格式或面板查询，工具会保留其原件并标出与本地约定的差异，后续依据教师允许的实际接入方式核查，不据此自动覆盖服务器代码。服务器已经有运行中的监控，部署续做使用上述专门入口，普通采集仍保持只读。

完成后回复“采集完成”即可。助手可直接读取当前仓库新增的证据目录，继续定位缺口。

初次实跑发现：实际Targets四目标全部UP，但使用B1的e14-*抓取job，现已按真实地址/角色兼容该命名，原始标签与响应不改写；详见LIVE_FINDINGS_20261201.md。为读取B1较新源码并保留既有功能，新增 `--source-only` 模式，读取指定业务源码、Compose/监控配置和work目录清单，不读取.env或修改服务。这一模式输出SOURCE_SNAPSHOT_COLLECTED，表示已取得源码快照，不表示监控或任务验收通过。
