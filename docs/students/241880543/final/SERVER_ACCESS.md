# B2 服务器定位记录

## 最新登录与完整验证成功（2026-12-01 16:57）

用户普通PowerShell独立SSH登录成功，随后部署验证入口完成AUTOMATED_CHECKS_PASSED，job为`job-b3caf2fc2bba444e8430b12400114f90`。此前16:54认证失败已解除。真实原件见`evidence/microservices/B2-241880543/ssh-live-20261201T085721999559Z`；助手进程的直连限制仍存在，不能与用户终端认证情况混淆。

## 最新认证失败（2026-12-01 16:54，北京时间）

用户在普通PowerShell重跑部署验证入口，SSH已经显示密码提示，随后返回`Permission denied (publickey,password)`。本机原件`evidence/microservices/B2-241880543/ssh-live-20261201T085401723658Z/connection-failure.json`记录SSH退出255。此轮未认证成功、未执行服务端验证，不能与助手进程此前连接阶段的Permission denied混为同一问题；也不能仅凭客户端消息确定是密码输入错误、密码变更或服务端账户策略。

先用普通`ssh root@47.97.103.111`确认登录，输入已确认密码时核对大小写和末尾英文句点；终端不回显字符属正常。若仍失败，请B1/服务器管理员确认当前root登录凭据和账户状态，不重复尝试未知密码。登录成功后退出远程shell，再在本机仓库运行`python scripts/collect_b2_ssh.py --deploy-b2`。本记录不包含密码。

## 最新：用户已实际登录

2026-12-01用户提供成功执行只读SSH检查的终端输出：主机 `iZbp106a3t3mzz3nfabuarZ`、root、仓库 `/root/241880555/DevOps-G16`、Compose 2.40.3、项目 `e13e14`。四业务容器healthy，Prometheus/Grafana运行；镜像为 `course-e11e12:241880555`、`prom/prometheus:v3.5.1`、`grafana/grafana:13.3.0`。

这是用户实跑输出，不是助手独立连接的结果。助手在当前Windows执行环境重试SSH仍返回建立连接时Permission denied，未到密码验证。用户提供的服务器密码未写入代码、日志或报告。后续使用 [普通终端采集入口](SSH_COLLECTION.md)，在一次SSH登录中读取现有服务，并将证据回传本机供继续检查。以下此前的定位和失败记录按日期保留。

2026-11-30，用户授权从本机查找课程服务器连接信息。未修改服务器或本机连接设置。

| 已核对来源 | 结果 |
| --- | --- |
| `e7/reports/B3-241880597.md` 的“云端验证” | B16 历史服务器为 `47.97.103.111`，当时运行 Ubuntu 22.04.5 与 Docker；这不是本次可用性检查 |
| 当前用户 SSH 配置 | 未发现 config 或可用 SSH 别名；known_hosts 明文项没有这台服务器 |
| PowerShell 历史、PuTTY 会话、常见 SSH 客户端配置位置、VS Code 已存远程标识 | 未找到可确认属于本次 B16 的用户名和连接参数 |
| 电脑控制工具 | 启动返回 `Managed execution requires a usable CODEX_CLI_PATH`；未成功读取连接窗口 |
| 当前执行环境 | 既有网络操作返回 WinError 10013 / getaddrinfo 失败；本轮未重复尝试或通过 UI 终端绕过限制 |

地址已定位，登录用户名、端口和服务器当前授权连接方式仍未确认。没有读取私钥正文、尝试口令或将 A16 地址作为 B16 使用；没有把历史服务器记录计为本轮云端部署证据。

在能访问服务器的普通终端连接后，先只读核对 `hostname`、`whoami`、`docker version`、仓库路径和 `git status --short --branch`。确认是本组服务器及自己的目录，再按 [monitoring/README.md](../../../../monitoring/README.md) 部署和收集；不要在共享目录覆盖他人任务。

提交推送的当前限制与普通终端入口见 [PUBLISH.md](PUBLISH.md)。服务器连接与 Git 发布是两个独立步骤；取得一方结果不代表另一方已完成。

2026-12-01复核：本机SSH目录存在密钥文件，但没有config；仅查看文件元数据，未读取私钥正文。电脑控制初始化仍返回CODEX_CLI_PATH不可用。对历史地址47.97.103.111:22的只读TCP连接返回WinError10013，未尝试认证。原件见 `evidence/microservices/B2-241880543/recheck-20261201-01/server-connectivity.json`。这些结果不证明远端主机离线，也不能确认其当前SSH端口。

## 用户确认连接后的实际尝试（2026-12-01）

用户提供 `ssh root@47.97.103.111`，现已确认登录用户root，命令未指定其他端口，因此此次使用SSH默认22端口。实际SSH只读连接退出1：`ssh: connect to host 47.97.103.111 port 22: Permission denied`。失败发生在建立连接阶段，尚未进入身份验证，不能判定密码或密钥错误，也未执行远程命令。当前阻碍是执行环境的连接权限；不再将用户名列为待确认项。原件见 `evidence/microservices/B2-241880543/ssh-20261201-01/connection.json`。
