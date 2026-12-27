# 三种可改的组织方式

## 一个人或一条研究线

[solo.json](../assets/solo.json) 用 `experiments/<ID>/README.md` 和可选的 `experiments.html`。例如比较两种压缩算法，原算法是基线，改进版本一张卡，三次重复测量是三次运行。下一次更换数据布局可派生子卡。没有独立工作区或资产清单也可以管理。

## 跨团队协作

[team.json](../assets/team.json) 是一个产品和分析协作的示例。业务线、角色、路径可直接替换。下例说明不使用默认目录和不建本地工作区的情况。

```json
{
  "version": 1,
  "project": "移动端性能",
  "language": "zh",
  "modules": {
    "client": {"purpose": "应用启动与稳定性", "owner": "客户端组", "cards": "mobile/studies", "workspace": null},
    "infra": {"purpose": "测试环境和采集方法研究", "owner": "基础设施组", "cards": "infra/studies", "workspace": null}
  },
  "assets": "assets.md",
  "dashboard": "reports/overview.html",
  "review": "客户端决定是否采用，基础设施组复核。"
}
```

## 多阶段实验流水线

[pipeline.json](../assets/pipeline.json) 提炼自一个同时演进数据、交互系统、训练和评测的工程。适合多阶段复用输入、需要独立运行与版本追踪的团队。没有训练的项目可以删掉训练模块，例如只保留 `data`、`service`、`eval`。模块数与团队人数无关。

```text
project/
├── .experiment-workbench.json
├── assets.md
├── experiments.html
├── data/                   样本、标签和划分策略
├── agent_hub/              交互、提示词和工具
├── sft/                    监督训练
├── rl/                     奖励与策略优化
│   ├── experiments/
│   │   ├── README.md       可选的人工维护索引
│   │   └── reward-v2/README.md
│   └── workspace/reward-v2/
│       ├── code/  snapshots/  configs/
│       ├── data/  intermediate/  tmp/
│       └── logs/  checkpoints/  results/
├── eval/
│   ├── experiments/        评测协议、独立对比
│   └── results/<数据版本>/<对照系列>/
└── batch_runs/<运行ID>/    可选的原始记录区
```

各模块均可有自己的 `experiments/` 和 `workspace/`。目录按需生成。例子中只展开一个模块。运行产物按 `logs/<运行ID>/` 等隔离。项目索引引用同一份正式报告，外部存储只登记逻辑 URI、摘要和访问条件。

例如“局部反馈能否减少错误”以 `rl` 为主，记录上游数据版本、起点模型、奖励实现、预算和评测口径。对照实验只改变局部反馈，复测追加运行。若改为研究评分器偏差，才在 `eval` 派生主卡，并记录父卡 `rl/reward-v2`。

采用该方案时建议在运行前保存基准提交、可恢复差异、必要新增文件、配置与输入指纹。无 Git 可换成带版本的只读归档、手工步骤或实验方案编号。工作区和原件按存储规则保护。在 Git 项目中先检查已有跟踪和忽略状态，必要时给出精确的忽略建议，例如 `/rl/workspace/` 和 `/batch_runs/`。先有授权再改规则，不自动移除已跟踪文件。

若项目采用排名或评审流程，事先定义可比条件、允许的时间范围、缓存来源和决策人。以所有可比运行的最早和最晚有效采集时间检查窗口。缺证据时只归档。窗口、评测器、平台、合入和发布策略均由使用方确定。
