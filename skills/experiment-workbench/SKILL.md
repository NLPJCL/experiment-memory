---
name: experiment-workbench
description: 个人项目跨 Session 管理实验版本。用于隔离试验、接手进度、比较版本、从某次运行继续和确认后合入。普通问答不建实验。
license: MIT
---

# 个人实验管理

正式文件留在原处。单项目用项目根目录，多模块项目用本次改动所属模块的目录，各自独立编号。

```text
experiments/README.md       实验总表，换对话先读这里
experiments/v2/README.md    改动、运行结果、决定和下一步
workspace/v2/code/          开发副本，只在这里试改
workspace/v2/runs/01/       一次运行的快照、命令、日志和结果
```

## 接着做

先读总表和相关版本记录，再核对正式文件、副本及运行结果。没有总表就查现有记录。说明上次做到哪、依据和下一步。只问进度或比较时只读，不能把最新编号当作已合入版本。

## 开新版本

改方案开新版，编号从 v1 开始，取记录和工作区中最大编号加一。重测只加一次运行。以下 `TOOL` 指本 Skill 的 `scripts/workbench.py` 绝对路径，`ROOT` 指项目或模块目录。去掉 `--apply` 只预览。

```bash
python3 "$TOOL" --root "$ROOT" new v1 --title "基础搜索" --copy src/search.py --copy test_search.py --apply
```

默认复制正式文件。基于 v1 开 v2 时，加 `--parent v1` 从当前副本复制，再加 `--from-run 01` 可指定第一次运行的快照。仅复制必要的源码、配置和测试。排除密钥和大文件，确认 Git 未跟踪工作区。

## 每次运行

```bash
python3 "$TOOL" --root "$ROOT" snapshot --apply v1 -- python3 -B test_search.py
```

这一步只保存 `code/` 快照和命令。命令中不要写凭据。核对依赖、输入和输出路径，确认不会写回正式目录。获得执行授权后，用脚本打印的目录作为 `RUN_DIR`，执行一次 `sh "$RUN_DIR/command.sh"`。程序在快照副本中运行，日志见 `logs/output.log`，输出写入 `$RUN_DIR/results/`。

核对退出状态和实际产物。重读版本记录，按运行编号追加环境、输入版本、结果路径和失败原因，保留历史。保留标题及「基于」「结果」「状态」三个单行字段，写清下一步。每次更新后刷新总表。

```bash
python3 "$TOOL" --root "$ROOT" index --apply
```

## 确认合入

评测结束先记「待确认」，说明与基线的差异、风险和拟合入文件，主动问 **「合入正式版、仅保留实验，还是继续验证？」** 结果不全时建议暂缓。只读回顾不重复问。

记录时间、运行编号、决定和范围。仅明确同意合入后，核对正式代码的新变化，只应用指定快照中获准的差异，验证成功再标为「已合入」。刷新总表。不自动提交、推送或清理。
