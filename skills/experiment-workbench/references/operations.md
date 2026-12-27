# 本地操作和卡片约定

`ROOT` 是实际项目根目录，`TOOL` 指向安装后的 `scripts/workbench.py`。Python 3.9+，无第三方依赖。所有写入命令去掉 `--apply` 仅打印预览。一次只用一个模板。路径与 ID 不应直接拼接到未转义的 shell 命令中。

```bash
TOOL="$HOME/.codex/skills/experiment-workbench/scripts/workbench.py"
ROOT="$PWD"
python3 "$TOOL" --root "$ROOT" init --template solo --project "编译性能"
python3 "$TOOL" --root "$ROOT" init --template solo --project "编译性能" --apply
python3 "$TOOL" --root "$ROOT" new cache --title "复用编译缓存" --apply
python3 "$TOOL" --root "$ROOT" new parallel --title "增加并行度" --parent cache --apply
python3 "$TOOL" --root "$ROOT" check
python3 "$TOOL" --root "$ROOT" render --apply
```

- `init` 只写根目录的 `.experiment-workbench.json`，已有配置拒绝覆盖。模板可选 `solo`、`team` 或 `pipeline`。也可把对话生成的完整项目 JSON 传给 `init --config -` 的标准输入，或使用 `init --config 文件路径`。预览的标准输出可直接保存为 JSON。用户只要建议时不需运行命令。
- `new` 仅建草稿和配置启用的工作区。多个模块需传 `--module 模块ID`。`--parent` 接受同模块 ID 或 `模块ID/实验ID`。只在当前配置内追踪父子树。多项依赖另列链接。重试时先检查已存在的目录，不覆盖、不删除已写入的文件。
- `check` 只读，核对配置、卡片结构、父子关系、重复运行和证据引用。未标记的历史目录跳过并提示，不计入通过数量。不验证外部链接、真实哈希、统计结论或任务成功。运行前后仍需独立核对原始记录。
- `render` 在通过检查后生成跨模块离线 HTML，输出位置由 `dashboard` 指定。只覆盖带本工具标记的页面。仅包含标题、模块/实验/运行 ID、状态、父级、结论、证据 ID、下一步和项目名。不要在这些字段填私密信息。看板不是排行榜。读取状态时不要刷新页面。
- 更新已有实验时由助手读取最新原文，保留未知字段和正文，局部编辑后再 `check`。无需改用脚本原生格式才能继续管理旧项目。

## 项目配置

必需 `version: 1`、`project` 和非空 `modules`，每个模块至少有 `purpose`、`cards`。可选 `workspace` 为目录或 null。`workdirs` 是每个工作区下要建的一级子目录名。`language` 控制卡片正文和页面语言，取 `zh` 或 `en`，不影响用户使用其他语言填写记录。ID 使用字母、数字、下划线、短横线或点，勿以点或短横线开始。

`owner`、`review`、`assets`、`raw`、`reports` 都是助手维护约定时采用的提示，脚本不会自动写入这些记录，也不会执行其中的命令。可按需增补 `metrics`、`privacy` 等 JSON 字段。项目自定义约定以用户和项目授权为准。路径使用项目根目录内互不嵌套的相对目录和普通文件，不经符号链接。外部平台或绝对路径可在正文记录脱敏引用。

## 原生 Markdown 卡

保留第一行标记和紧跟的 JSON 围栏。正文按需增减。下列是可通过检查的虚构示例。

````markdown
<!-- experiment-workbench:v1 -->
```json
{
  "schema": "workbench/v1",
  "title": "复用编译缓存",
  "parent": "",
  "status": "completed",
  "hypothesis": "缓存能降低重复构建耗时",
  "criterion": "相同项目与机器下中位耗时下降至少 10%，构建结果一致",
  "runs": [
    {"id":"r0","status":"failed","snapshot":"rev-a","reason":"采集器中断"},
    {"id":"r1","status":"completed","snapshot":"rev-a","artifact":"reports/comparison.md"}
  ],
  "evidence": ["r1"],
  "finding": "同机 10 对构建中位耗时从 50 秒降至 42 秒，输出相同",
  "deviation": "首次采集失败，重新采集全部配对",
  "decisions": [
    {"run":"r1","by":"维护者","at":"2026-01-10","action":"继续验证","reason":"补充冷缓存对照"}
  ],
  "next": "在另一台机器复测冷缓存"
}
```
````

- 草稿 `draft` 可留空。离开草稿后填 `hypothesis`、`criterion`、`next`。`planned` 尚未执行。运行和实验共用 `running`、`paused`、`failed`、`cancelled`、`completed`。有运行中的任务时实验保持运行中。
- 运行至少含唯一 `id`、`status`、`snapshot`。终态成功补 `artifact`，失败或取消补 `reason`。快照暂不可核验时如实记录缺口，不能据此声称复现。失败原因写入运行和正文，不能伪装成功。
- `finding` 需要 `evidence` 指向本卡完成的运行。`completed` 需同时说明结论与偏差，无偏差可填“未发现”。结果不支持假设或证据不足也可构成如实的结论。`decisions` 记录实际决定，建议留在正文。外部运行编号可增设 `external_id`。
- 可选的模块索引每个实验一行，列出 ID、主问题、基线、状态、证据链接、取舍和下一步。资产索引按逻辑名称、版本、来源实验与运行、定位符、校验值、访问限制登记。新版本另起一条，避免改写旧证据。
