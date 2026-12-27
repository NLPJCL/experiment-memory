# Experiment Workbench

**用 Codex 做个人实验。正式代码留在原处，每版在独立副本里改。换个对话，读一张总表就能接着做。**

## 文件怎么放？

假设你在做笔记搜索。v1 保留原来的搜索逻辑，v2 尝试忽略大小写。

```text
my-project/
├── src/search.py                 正式代码，确认合入前不改
├── experiments/                  实验记录，可以放进 Git
│   ├── README.md                 所有版本的总表，换对话先读它
│   ├── v1/README.md              基线和测试结果
│   └── v2/README.md              改了什么、试了几次、下一步
└── workspace/                    实验文件，默认留在本机
    ├── v1/                       基线副本和运行记录
    └── v2/
        ├── code/src/search.py    平时只改这份副本
        └── runs/
            ├── 01/               第一次测试，保留失败现场
            └── 02/               修好后再测一次
                ├── snapshot/     这一次用的代码和配置
                ├── command.sh    这一次用的命令
                ├── logs/         运行日志
                └── results/      输出结果
```

**改方案开新版本，重测只加一次运行。** 想回到 v2 第一次测试时，可以从 `workspace/v2/runs/01/snapshot/` 开新版本，后来的改动依然保留。

## 换个 Session，怎么接着做？

**第一次**，在项目里告诉 Codex 你的想法。

```text
$experiment-workbench 把当前搜索逻辑作为 v1 跑测试。
基于 v1 开 v2，试试忽略大小写。遇到失败就修复后复测，先别动正式文件。
```

**第二次**，新开对话，只问一句。

```text
$experiment-workbench 上次做到哪了？v2 可以合入吗？
```

Codex 先读 `experiments/README.md`。这个例子的总表只有两行。

| 版本 | 实验 | 基于 | 结果 | 状态 |
|---|---|---|---|---|
| v2 | 忽略大小写 | v1 | 第二次通过 12/12 | 待确认 |
| v1 | 基础搜索 | 正式文件 | 通过 9/12 | 基线 |

再核对版本记录和日志，告诉你发生了什么。

> v2 第一次通过 11 项，空输入测试失败。修复后 12 项全部通过，正式代码还没改。建议只合入 `src/search.py` 的搜索逻辑。你想**合入正式版、仅保留实验，还是继续验证**？

你的选择会和对应的运行编号一起记下来。确认合入后才修改指定的正式文件。不会自动提交或推送。

## 我的项目有多个模块怎么办？

单个项目直接用上面的布局。已有独立模块时，每个模块有自己的总表和版本号，无需挪动正式文件。

```text
search/    →  experiments/ + workspace/    搜索模块的 v1、v2
ranking/   →  experiments/ + workspace/    排序模块的 v1
```

## 安装

把下面这段话发给 Codex，安装后在项目里打开新对话。个人版无需填写配置表。

```text
请安装这个 Skill：
https://github.com/NLPJCL/experiment-workbench/tree/main/skills/experiment-workbench
```

本地脚本使用 Python 3.9+ 标准库。换机器时需带上要复用的快照，外部数据和运行环境需另行准备。

[Skill 说明](skills/experiment-workbench/SKILL.md) · [操作示例](skills/experiment-workbench/references/personal.md) · [旧版项目](skills/experiment-workbench/references/operations.md) · [MIT 许可证](LICENSE)
