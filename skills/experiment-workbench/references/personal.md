# 个人版操作示例

由助手操作。用本 Skill 下的 `scripts/workbench.py` 绝对路径作为 `TOOL`，项目根目录作为 `ROOT`。多模块时直接用模块路径，例如 `ROOT="$PWD/search"`，这样 `search/v1` 与其他模块独立。只管理一个主模块，跨模块来源写在记录里。以下命令都可去掉 `--apply` 预览。无需 `init`。

## 创建副本

```bash
python3 "$TOOL" --root "$ROOT" new v1 --title "基础搜索" --copy src/search.py --copy test_search.py --apply
python3 "$TOOL" --root "$ROOT" new v2 --parent v1 --title "忽略大小写" --copy src/search.py --copy test_search.py --apply
```

每个 `--copy` 指定一份文件。加 `--parent v1` 从 v1 当前副本取文件，再加 `--from-run 01` 则取 v1 第一次运行时冻结的文件。先检查相对路径、配置、依赖和未提交差异。密钥与大文件不要复制，外部数据只读引用，记录版本与位置。脚本自动创建总表、版本记录和工作区。检查 Git 未跟踪工作区，别改正式项目的忽略规则。

## 保存一次运行

```bash
python3 "$TOOL" --root "$ROOT" snapshot --apply v2 -- python3 -B test_search.py
```

命令只准备文件。先确保 `code/` 里只有允许留存的源码和配置。脚本把整个副本复制到新编号的 `snapshot/`，把 `--` 后的参数原样保存为 `command.sh`。不要传凭据、重定向符或未核实的命令。环境、依赖与外部数据需另外记录。

核对脚本打印的实际运行目录，获准后用 `sh "$RUN_DIR/command.sh"` 仅执行一次，`RUN_DIR` 指该目录。脚本会从快照创建 `tmp/code/` 执行副本，合并标准输出和错误到 `logs/output.log`。程序可读取环境变量 `RUN_DIR` 写入其 `results/`。主动核对退出码和真实产物。该目录布局不限制程序访问外部路径，发现绝对写入、导入正式版或输出混用时先修正，重做快照。

## 更新记录

保留 `experiments/v2/README.md` 首行标题及「基于」「结果」「状态」这三个单行字段。其他内容可自由补充。下面是一条示例记录。

```markdown
# v2 · 忽略大小写

- 基于：v1
- 改动：查询词和笔记正文都忽略大小写。
- 结果：02 通过 12/12，基线 9/12。
- 状态：待确认
- 下一步：确认是否合入 src/search.py。

## 运行与决定
- 01：11/12，空输入失败。见 workspace/v2/runs/01/logs/output.log。
- 02：12/12，使用同一套测试。见 workspace/v2/runs/02/logs/output.log。
```

```bash
python3 "$TOOL" --root "$ROOT" index --apply
```

总表只重建标记之间的内容，手工备注放在标记外。每次有新结果或用户决定都更新原记录和总表。换机器时共享必要的快照、配置、环境和数据引用，单靠总表不能复现。
