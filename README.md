# Experiment Workbench · 实验管理

**先聊清楚你的项目，再决定怎么管实验。** 一个适用于个人、团队和多模块项目的 Agent Skill。可在已有系统里记录，也可用本地 Markdown 和离线 HTML。无需云账号、训练平台或数据库。

An MIT-licensed skill for experiment planning, reproducible handoffs and evidence-based reviews. Ask in your own language. The optional CLI runs offline with Python 3.9+ and its standard library. Use `--language en` for English card bodies and dashboards.

[Skill 入口](skills/experiment-workbench/SKILL.md) · [访谈流程](skills/experiment-workbench/references/onboarding.md) · [三种架构](skills/experiment-workbench/references/architectures.md) · [演示看板](examples/dashboard.html) · [MIT](LICENSE)

## 开始使用

在支持此类 Skill 的客户端中安装 `skills/experiment-workbench/` 整个目录。以下是 Codex 用户级安装示例，在本仓库根目录执行。若已有同名版本，命令会停止，便于先检查差异。

```bash
(
  set -eu
  dest="${CODEX_HOME:-$HOME/.codex}/skills"
  mkdir -p "$dest"
  test ! -e "$dest/experiment-workbench" && test ! -L "$dest/experiment-workbench" || exit 1
  cp -R skills/experiment-workbench "$dest/"
)
```

在新会话打开你实际工作的项目，然后试试下面的请求。

> 使用 $experiment-workbench。我想管理这个项目的实验。先看已有结构，用一两轮问题了解我们怎么协作，给出最简单的目录设计和一张示例卡。先不要改文件。

> Use $experiment-workbench to onboard our product team. Ask which team owns each decision, map our current tracking system, and preview a minimal experiment layout before writing files.

助手先了解你在验证什么、按什么找历史记录、记录和产物放哪里。个人可以不设审批和独立工作区，团队可按归属与角色安排。已有追踪平台时继续沿用原来的运行 ID。确认落地后，可把约定保存到项目根的 `.experiment-workbench.json`，下一次从配置和实验记录接手。

## 选一个起点

| 模板 | 适合 | 默认记录位置 |
|---|---|---|
| [solo](skills/experiment-workbench/assets/solo.json) | 个人研究、性能优化、论文对照 | `experiments/<id>/README.md`，不建工作区 |
| [team](skills/experiment-workbench/assets/team.json) | 多产品线、A/B 试验、独立分析 | `teams/<team>/experiments/<id>/README.md` |
| [pipeline](skills/experiment-workbench/assets/pipeline.json) | 多阶段数据、系统与模型实验 | `<module>/experiments/<id>/README.md` 和独立工作区 |

模板只是起点。团队、路径、语言、工作区、资产登记和评审流程均可按项目调整。模型实验示例包含 `data`、`agent_hub`、`sft`、`rl`、`eval`，不需要的模块可省去。用浏览器本地打开 `examples/dashboard.html` 查看五张虚构实验卡。

## 不接入助手也可以试用

从本仓库根目录执行以下命令，所有示例输出写入一个新的临时目录。

```bash
(
  set -eu
  TOOL="skills/experiment-workbench/scripts/workbench.py"
  ROOT="$(mktemp -d)"
  python3 "$TOOL" --root "$ROOT" init --template solo --project "编译性能" --apply
  python3 "$TOOL" --root "$ROOT" new cache --title "复用编译缓存" --apply
  python3 "$TOOL" --root "$ROOT" new flags --parent cache --title "比较编译参数" --apply
  python3 "$TOOL" --root "$ROOT" check
  python3 "$TOOL" --root "$ROOT" render --apply
)
```

[操作说明和完整卡片](skills/experiment-workbench/references/operations.md)提供自定义 JSON、状态和引用格式。脚本读取带标记的 Markdown 卡，不会把旧文档自动转成新卡。手工填写或让助手维护现有内容后，再做结构检查和看板刷新。生成记录不会启动实验、改动 Git 或向外发送内容。

## 复盘与隐私

- 用一张主卡追踪一个问题。复测增加运行，改变假设则派生新卡。区分结论、证据与负责人决定。
- 看板不复制卡片正文、原始产物路径和运行快照。仍会展示标题、结论、下一步和 ID，分享前检查这些字段。存储敏感材料时只在项目内保留合适的引用。
- 运行产物是否纳入版本控制由项目决定。先核对工作区位置和忽略规则，再放入日志或大文件。
- 结构检查不替代数据核验。验收前按[对照检查表](skills/experiment-workbench/references/evidence.md)确认口径和有效样本。

## 验证

```bash
python3 -B -m unittest discover -s tests -v
```

测试使用隔离的临时目录，覆盖模板、配置、草稿、重复运行、父子关系、越界路径、旧记录和看板。发布或贡献示例时只使用合成数据。
