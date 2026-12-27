# Experiment Workbench

**让 Codex 跨 Session 管理实验的 Skill。** 换个对话，依然能查进度、沿用基线、比较结果、交接实验。

> **你在新对话里问**　上次给工具调用加了格式惩罚，为什么最后没采用？
>
> **Codex 读取项目记录后回答**　100 题里，出现格式错误的题数从 8 降到 2，但任务成功数也从 71 降到 69。你当时要求成功率不能下降，所以保留了基线。下一步是找出哪些题从成功变成了失败。

你不用找回原来的聊天，也不用记住运行 ID。每次把关键进展写进项目里的**实验卡**，下一次对话就能从卡片找到对应的配置、运行记录、报告和决策。

[5 个 Session 的完整案例](#五次对话完成一个实验) · [安装与使用](#快速开始) · [跨会话如何接手](#跨会话如何接手) · [English](#english) · [MIT](LICENSE)

## 五次对话完成一个实验

假设你在训练一个会调用工具的 AI 助手。工具调用偶尔会有格式错误。**在强化学习（RL）时加一项惩罚，能让助手更可靠地完成任务吗？**

下面每一步都在**同一项目的新对话**中进行。想亲手试一遍，请先[安装 Skill](#快速开始)，再打开一个空目录，按顺序发送下面的请求。数据、版本和报告路径均为虚构，只演示如何保存和读取记录，全程无需训练模型。

### Session 1 · 定好基线，关掉对话

```text
$experiment-workbench
用 solo 模板初始化这个练习项目，建立 baseline 实验卡。只记录模拟数据。
基线不加格式惩罚。模型 M1，代码 v1，训练集 train-v1，训练 3 轮，种子 7。
用 eval-v1 的固定 100 题，每题测一次。后续方案要让出现格式错误的题数
至少减少 3 题，同时任务成功数不能下降。
模拟运行 base-01 已启动。请记下配置和下次要检查的事项。
```

**留下的记录**　`experiments/baseline/README.md` 里有基线配置、判断标准、运行 ID 和待核对的两项指标。即使结果明天才出来，也能按今天定的标准做决定。

### Session 2 · 第二天，补上基线结果

```text
$experiment-workbench
接着昨天的基线。模拟报告 reports/base-01.json 显示运行已完成，
100 题都有结果，8 题出现格式错误，71 题任务成功。请更新原卡，
告诉我下一版要达到什么水平。
```

**接手结果**　Codex 找到 `base-01`，把状态从运行中改为已完成，沿用卡片里的标准算出门槛。新方案要做到**格式出错最多 5 题，任务成功至少 71 题**。你没有重新输入判断标准。

### Session 3 · 沿用基线，只改一个变量

```text
$experiment-workbench
沿用上次的基线，建一个子实验 penalty。唯一改动是每次工具调用格式错误
扣 0.1 分。列出与基线的配置差异，记录模拟运行 trial-01。
这次评测超时，只拿到 96 题结果。请保留失败原因，先别下结论。
```

**继承与变更**　子卡链接到 `baseline`，沿用模型、数据、训练轮数、种子和评测口径。`trial-01` 留在运行历史中。缺了 4 题，暂时无法按原定的 100 题对照。

### Session 4 · 补齐评测，决定是否采用

```text
$experiment-workbench
上次超时后，用同一个加了惩罚的模型重新评测了全部题目。把模拟运行 trial-02
和报告 reports/trial-02.json 追加到原来的子卡。100 题里 2 题出现格式错误，
69 题任务成功。请对照最初的标准，列出结果和依据。
```

| 同一批 100 题 | 基线 `base-01` | 加惩罚 `trial-02` | 是否达标 |
|---|---:|---:|---|
| 出现格式错误的题数 | 8 | 2 | ✓ 减少 6 题 |
| 任务成功数 | 71 | 69 | ✗ 减少 2 题 |

**Codex 的建议**　暂不采用。新方案只满足了第一项要求。仅凭总数还无法判断哪些题退化，也无法确定这 2 题的净变化是否来自随机波动。

**你在同一个 Session 确认决定**

```text
保留基线，把这个决定和原因记到实验卡里，关联到 trial-02。
把按题对比两份报告列为下一步，先不要重跑。
```

### Session 5 · 一周后，换同事接手

```text
$experiment-workbench
我刚接手这个项目。上次给工具调用加了格式惩罚，为什么最后没采用？
去哪儿找证据？今天应该先做什么？只读检查。
```

**新同事拿到的交接摘要**

| 要找的信息 | 从项目记录中读到的内容 |
|---|---|
| 最终决定 | 保留基线。格式错误减少了，但任务成功数低于约定门槛。 |
| 对照依据 | `base-01` 与 `trial-02`，分别指向 `reports/base-01.json` 和 `reports/trial-02.json`。 |
| 排除记录 | `trial-01` 超时，仅返回 96 题，未用于决策。 |
| 下一步 | 获取两份逐题结果，按题目 ID 对齐，分别统计从成功变失败和从失败变成功的题目。 |

这次提问没有给出实验 ID、指标或旧聊天链接。练习目录里只有模拟记录，助手可以追溯当时的决定，但无法核实报告内容。要定位具体失败题，还需要可访问的逐题报告。

## 跨会话如何接手

使用本地 Markdown 时，上面的五次对话共用这几份文件。

```text
项目根目录/
├── .experiment-workbench.json         项目约定，告诉助手去哪里找实验
└── experiments/
    ├── baseline/README.md             基线配置、成功标准、base-01
    └── penalty/README.md              父实验、配置差异、两次运行、决定和下一步
```

- **结束前**，让助手把进度、证据位置和待办写入实验卡。只留在聊天里的信息不会自动带到下个 Session。
- **重新打开时**，在同一项目调用 `$experiment-workbench`。助手先读项目约定和相关实验卡，再核对有权限访问的日志、报告和代码版本。卡片中的状态是上次记录，实时进度需要另行核实。
- **换人或换机器时**，共享最新配置和实验卡，并确保对方能访问需要的报告。只安装 Skill 不会同步项目资料。凭据和敏感样本留在受控存储中。

同一方案重试时，在原卡追加运行。改变主要变量时，派生子卡。这样下一位接手的人既能看到有效结果，也能知道哪些尝试失败过。

## 快速开始

### 安装到 Codex

把下面这段话发给 Codex。

```text
请安装这个 GitHub 仓库里的 experiment-workbench Skill：
https://github.com/NLPJCL/experiment-workbench/tree/main/skills/experiment-workbench
```

<details>
<summary>也可以手动安装（macOS / Linux）</summary>

在本仓库根目录运行。已有同名目录时会停止，避免覆盖你的版本。

```bash
(
  set -eu
  dest="${CODEX_HOME:-$HOME/.codex}/skills"
  mkdir -p "$dest"
  if [ -e "$dest/experiment-workbench" ] || [ -L "$dest/experiment-workbench" ]; then
    echo "已存在同名 Skill，请先检查版本。" >&2
    exit 1
  fi
  cp -R skills/experiment-workbench "$dest/"
)
```

其他支持 Skill 的客户端可以使用整个 [`skills/experiment-workbench/` 目录](skills/experiment-workbench/)。

</details>

### 在你的项目里开始

安装后，在目标项目里打开新对话。如果你已有实验记录，可以先用这段请求试试。

```text
$experiment-workbench
先看看这个项目已有的实验记录。最近验证了什么？结论来自哪次运行？
还有哪些未完成的事？找不到证据的地方请标出来。先不要写文件或启动任务。
```

如果是新项目，可以请助手先提问，再选一种组织方式。

```text
$experiment-workbench
帮我设计一套跨会话的实验记录方式。先问我实验怎么分类、谁负责复核、
结果通常存在哪里。给我看目录和一张示例卡，先不写文件。
```

| 项目 | 起点 | 换一个 Session 可以怎么问 |
|---|---|---|
| 个人开发 | [solo](skills/experiment-workbench/assets/solo.json) | “上次测试编译缓存，冷启动和热启动的耗时差多少？” |
| 团队协作 | [team](skills/experiment-workbench/assets/team.json) | “注册流程 A/B 实验是谁复核的？当时为什么暂缓上线？” |
| 多模块研发 | [pipeline](skills/experiment-workbench/assets/pipeline.json) | “这版模型用的哪批数据？哪份评测报告对应这个版本？” |

已有文档或追踪平台也可以沿用。详见[访谈指南](skills/experiment-workbench/references/onboarding.md)、[架构示例](skills/experiment-workbench/references/architectures.md)和[实验卡格式](skills/experiment-workbench/references/operations.md)。

## 命令行试用

想看看示例中的文件长什么样？在本仓库根目录运行以下命令。只需 Python 3.9+ 标准库，命令会在临时目录创建两张空白卡并关联父子关系，不会启动训练。

```bash
(
  set -eu
  TOOL="skills/experiment-workbench/scripts/workbench.py"
  ROOT="$(mktemp -d "${TMPDIR:-/tmp}/workbench.XXXXXXXX")"
  python3 "$TOOL" --root "$ROOT" init --template solo --project "工具调用可靠性" --apply
  python3 "$TOOL" --root "$ROOT" new baseline --title "无格式惩罚的基线" --apply
  python3 "$TOOL" --root "$ROOT" new penalty --parent baseline --title "格式错误扣分" --apply
  python3 "$TOOL" --root "$ROOT" check
  printf '项目目录 %s\n' "$ROOT"
)
```

看到 `OK: 2 cards, 0 runs` 后，打开最后一行的项目目录即可查看卡片。`new` 只创建草稿。运行记录、证据和决定由助手根据你的输入和实际产物补充。`check` 校验结构和引用，外部报告和结论仍需[单独核对](skills/experiment-workbench/references/evidence.md)。

`init`、`new` 和可选的离线看板命令 `render` 默认只预览，加 `--apply` 才写文件。

## English

**Experiment Workbench helps Codex pick up an experiment in a fresh session.** Save the baseline, runs, evidence, decisions and next steps in your project. Open the same project in a new chat and ask:

```text
$experiment-workbench
Why did we keep the baseline? Show me the runs behind that decision,
what still needs verification, and what I should do next. Read only.
```

Install the [skill directory](skills/experiment-workbench/) and give the new session access to the saved records. The skill does not import old chats. Add `--language en` to `init` for English card templates and dashboards.

## 开发与测试

```bash
python3 -B -m unittest discover -s tests -v
```

测试在临时目录中运行。提交示例时请只使用虚构数据。[Skill 入口](skills/experiment-workbench/SKILL.md) · [MIT 许可证](LICENSE)
