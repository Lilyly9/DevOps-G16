# 当前 B1 服务器的 B2 续做

适用服务器：root@47.97.103.111；仓库 `/root/241880555/DevOps-G16`；Compose 项目 e13e14。服务器原 B1 提交为74743a2e8f25a478f93ac27c47e7f9b13072206c。本入口限定该主机/路径/项目并检查原源码哈希，其他部署使用 monitoring/README.md。

## 在电脑普通 PowerShell 执行

```powershell
cd 'D:\LearningResources\大三上\DevOps\Project\DevOps-G16'
python scripts/collect_b2_ssh.py --deploy-b2
```

按终端提示输入密码，不将密码加入命令、文件或报告。助手进程的SSH连接在认证前被环境拒绝，因此此步需要在电脑普通终端执行；结果自动保存回同一本机仓库，无需手工复制日志。

实际流程：

1. 检查原 B1 源码与HEAD、六容器、角色健康、回环端口和原镜像SHA；筛选此前成功的五阶段输入，对确切base/target提交检查文件布局和已有配置。
2. 仅新增B2指标、兼容服务入口、Compose命令overlay和验证入口。已有同字节B2入口正在运行时保留四个业务容器，不再次重建。原业务实现和编排文件保留，镜像不重新构建。
3. 复用已有Prometheus及Grafana数据源，创建专属三面板；已有同内容面板直接复用，其他内容占用同UID则停止，避免覆盖。
4. 在全新work目录运行已有输入；有已声明项目配置时记录来源/哈希，必要时仅复制到新工作快照。无可用配置的真实项目不会被当作兼容项目运行；若选择教学样例，deployment.json会明确标注。
5. 核对五阶段产物、job/trace、目标提交、MD报告、补丁哈希、验证和最终无MISSING；另发一次真实MDFixer身份不符请求，确认422、失败指标和Makefile不变。这不替代B3的服务中断实验。
6. 保存四份指标、Targets、四类范围查询、Grafana导出和精确任务日志。原始输入HEAD/状态/candidate哈希前后核对，证据返回本机新目录，旧文件不覆盖。

完整执行含构建时可能需要数分钟。返回到PowerShell提示符才代表该次结束。退出码0表示自动检查通过；退出码2表示成功采集但有缺口；退出码1表示连接/传输失败。实际结论以新目录summary.json和deployment/deployment.json为准。

所有模式acceptance_passed均保持false，因为自动程序不代签Targets页面截图、B1人工复核或PR/CI。五阶段E14验证也不能单独证明原生E12的DRAFT镜像交接；该项另查历史真实E12执行记录或由B1补当次记录。

## 检查、只读采集与回退

```powershell
python scripts/collect_b2_ssh.py --deploy-b2 --check
python scripts/collect_b2_ssh.py
```

第一行只在本地编译和校验，不连接。第二行只读现有服务，不部署或发业务请求。`--source-only`只取得白名单源码/目录清单。

每次部署在服务器独立work/b2-observability-deploy-<UTC>/保存restore-commands.json，记录当次进入前的四服务命令。初次切换健康失败会用该文件恢复原命令。其他错误会保留已经健康的B2服务和全部失败证据；不会回滚原项目或删历史目录。人工需要恢复时，使用同一原Compose、同一项目名、该次restore-commands.json和原有运行环境执行up，仅针对四业务服务；具体路径及当次原镜像见deployment.json。重跑时的恢复文件可能记录已经上线的B2命令，应先核对当次记录。
