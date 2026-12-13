# B2提交、草稿PR与CI记录

用户已授权提交、推送。当前助手执行环境对.git只读，不能直接完成Git写入；请在电脑普通PowerShell执行准备好的发布入口。

```powershell
cd 'D:\LearningResources\大三上\DevOps\Project\DevOps-G16'
python scripts/publish_b2.py --pr
```

入口先检查完整审查快照的逐文件SHA、基线提交、分支和额外改动，再创建student/241880543/final-observability，只暂存审查清单内文件，提交并普通推送，核对远端SHA。没有强制推送、main合并或RC发布。

--pr在推送验证后沿用原Git登录，必要时通过Git credential helper取得凭据，只在进程内存用于固定GitHub API主机/仓库，不打印或保存。它读取仓库默认分支，确认远端head SHA，再创建草稿PR；若该分支已有PR则复用，不覆盖标题、正文或状态。正文为本目录PR_BODY.md的确切文本。该功能依照GitHub官方REST pull requests API，版本2026-03-10；没有安装额外依赖。

每次收据保存在新的work/b2-publish-<UTC>/result.json，包含提交SHA、推送标记、PR URL和该提交实际Actions状态。只有remote_verified=true才证明推送核实；PUSHED_PR_VERIFIED表示PR引用核实，**不表示CI已通过**。只有ci.b2_ci_passed=true才表示最近一次对应提交的B2工作流成功；队列中、运行中和未找到均不填成功。远端运行需取得实际结果后再交付，脚本不代做人工B1复核。

API权限或网络问题不会删除已推送提交；状态PUSHED_WITH_PR_GAP会保留remote_verified及具体阶段。若提交后推送失败，收据先保存commit；清单内字节和基线未变时可重跑继续，避免重复提交。--pr重跑也会保留已有PR。若新增页面截图、人工复核或其他文件，须先审核并更新发布清单，避免意外暂存未知文件。

只检查、不连接GitHub或写Git：

```powershell
python scripts/publish_b2.py --pr --check
```

不带--pr仍只执行提交/普通推送与SHA核对。Git登录沿用本机原认证配置，不需要把密码或Token发给助手。云端自动验证已经通过，真实证据与剩余截图/复核范围见index.md。此文不代表已执行实际发布。
