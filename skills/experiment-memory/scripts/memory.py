"""Keep experiment copies, per-run snapshots and a Markdown index."""
import argparse
import html
import os
from pathlib import Path
import re
import shlex
import shutil
import sys
import tempfile

INDEX_START = "<!-- experiment-memory:index -->"
INDEX_END = "<!-- /experiment-memory:index -->"
VERSION = re.compile(r"v[1-9][0-9]{0,8}")


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(value, label):
    require(isinstance(value, str) and value.strip(), f"Missing text: {label}")
    return value


def safe(root, relative):
    """Only use plain project-relative paths, including for existing files."""
    path = root
    for part in text(relative, "path").split("/"):
        require(part not in ("", ".", "..") and part.lower() != ".git" and
                not re.search(r'[\\:\x00-\x1f]', part), f"Unsafe path: {relative}")
        path = path / part
        require(not path.is_symlink(), f"Symlink not supported: {path}")
    return path


def refresh_index(root, apply, *, validate_only=False):
    """Regenerate only our table. Each record remains the source of truth."""
    dest = safe(root, "experiments/README.md")
    require(dest.parent.is_dir(), "No experiments directory")
    original = dest.read_text(encoding="utf-8") if dest.exists() else "# 实验总表\n"
    rows = [INDEX_START, "| 版本 | 实验 | 基于 | 结果 | 状态 |",
            "|---|---|---|---|---|"]
    versions = [p.name for p in dest.parent.iterdir() if VERSION.fullmatch(p.name)]
    for key in sorted(versions, key=lambda v: int(v[1:]), reverse=True):
        record = safe(root, f"experiments/{key}/README.md")
        if not record.is_file():
            continue
        body = record.read_text(encoding="utf-8")
        title = body.partition("\n")[0].lstrip("# ").removeprefix(key + " · ")
        fields = dict(re.findall(r"^- (基于|结果|状态)：(.*)$", body, re.M))
        values = [title] + [fields.get(k, "—") for k in ("基于", "结果", "状态")]
        cells = " | ".join(html.escape(v).replace("|", "&#124;") for v in values)
        rows.append(f"| [{key}]({key}/README.md) | {cells} |")
    table = "\n".join(rows + [INDEX_END])
    # Refresh pre-rename indexes in place without duplicating their table.
    start, end = INDEX_START, INDEX_END
    previous = ("<!-- experiment-workbench:index -->", "<!-- /experiment-workbench:index -->")
    if any(marker in original for marker in previous):
        require(start not in original and end not in original, "Conflicting index markers")
        start, end = previous
    if start in original or end in original:
        require(original.count(start) == original.count(end) == 1 and
                original.index(start) < original.index(end), "Invalid index markers")
        data = original.partition(start)[0] + table + original.partition(end)[2]
    else:
        data = original + "\n\n" + table + "\n"
    if validate_only:
        return
    if not apply:
        print(data)
        return
    if data != original:
        require(not dest.exists() or dest.read_text(encoding="utf-8") == original,
                "Index changed. Reread the records and refresh the index again.")
        atomic_text(dest, data)
    print(dest)


def private_name(name):
    return name.casefold() in {".git", ".env"} or name.casefold().startswith(".env.")


def snapshot(root, args):
    """Prepare one run from the current copy. Never execute the user's command."""
    key = args.id
    require(VERSION.fullmatch(key), "Invalid version")
    require(safe(root, f"experiments/{key}/README.md").is_file(), "Missing experiment record")
    code = safe(root, f"workspace/{key}/code")
    runs = safe(root, f"workspace/{key}/runs")
    require(code.is_dir() and runs.is_dir(), "Missing workspace")
    numbers = [int(p.name) for p in runs.iterdir() if re.fullmatch(r"[0-9]{1,12}", p.name)]
    dest = runs / f"{max(numbers, default=0) + 1:02d}"
    require(not dest.exists() and not dest.is_symlink(), f"Run already exists: {dest}")
    for path in code.rglob("*"):
        require(not path.is_symlink() and (path.is_file() or path.is_dir()),
                f"Linked or special file in code: {path}")
        require(not private_name(path.name),
                f"Remove private files from code before taking a snapshot: {path}")
    # Run a disposable copy so generated files cannot alter the snapshot or live code.
    command = """#!/bin/sh
set -eu
RUN_DIR=$(CDPATH= cd "$(dirname "$0")" && pwd)
export RUN_DIR
mkdir "$RUN_DIR/tmp"
cp -R "$RUN_DIR/snapshot" "$RUN_DIR/tmp/code"
cd "$RUN_DIR/tmp/code"
export TMPDIR="$RUN_DIR/tmp"
exec """ + shlex.join(args.argv) + ' >"$RUN_DIR/logs/output.log" 2>&1\n'
    print(dest)
    if not args.apply:
        print("Preview only", file=sys.stderr)
        return
    dest.mkdir()
    shutil.copytree(code, dest / "snapshot", symlinks=True)
    for sub in ("logs", "results"):
        (dest / sub).mkdir()
    (dest / "command.sh").write_text(command, encoding="utf-8")


def new(root, args):
    key = args.id
    require(VERSION.fullmatch(key), "Use a version ID such as v1")
    title = text(args.title, "title").strip()
    require(len(title.splitlines()) == 1, "Use a single-line title")
    base = root
    origin = "正式文件"
    require(not args.from_run or args.parent, "--from-run requires --parent")
    if args.parent:
        origin = args.parent
        require(VERSION.fullmatch(origin), "Invalid parent version")
        source = "code"
        if args.from_run:
            require(re.fullmatch(r"[0-9]{2,12}", args.from_run), "Invalid run ID")
            source = f"runs/{args.from_run}/snapshot"
        base = safe(root, f"workspace/{origin}/{source}")
        require(base.is_dir() and safe(root, f"experiments/{origin}/README.md").is_file(),
                f"Missing parent record or code: {origin}")
        if args.from_run:
            origin += "/" + args.from_run
    sources = {}
    for name in args.copy:
        src = safe(base, name)
        require(not any(private_name(part) for part in name.split("/")), "Refusing private files")
        require(name.split("/")[0].casefold() not in {"experiments", "workspace"},
                f"Use --parent for an experiment: {name}")
        require(src.is_file(), f"Expected a source file: {name}")
        sources[name] = src
    folder = safe(root, f"experiments/{key}")
    work = safe(root, f"workspace/{key}")
    content = (f"# {key} · {title}\n\n"
               f"- 基于：{origin}\n- 改动：已复制文件，尚未修改\n"
               f"- 结果：未运行\n- 状态：准备中\n- 下一步：在 `workspace/{key}/code/` 中修改并验证\n"
               f"- 运行记录：`workspace/{key}/runs/`\n")
    if safe(root, "experiments").exists():
        refresh_index(root, False, validate_only=True)
    for target in (folder, work):
        require(not target.exists(), f"Refusing to replace {target}")
    print(folder / "README.md")
    for relative, src in sources.items():
        print(src, "->", work / "code" / relative)
    if not args.apply:
        print("Preview only", file=sys.stderr)
        return

    work.mkdir(parents=True)
    (work / ".gitignore").write_text("*\n", encoding="utf-8")
    (work / "runs").mkdir()
    for relative, src in sources.items():
        dest = work / "code" / relative
        dest.parent.mkdir(parents=True, exist_ok=True)
        with src.open("rb") as source_file, dest.open("xb") as out:
            shutil.copyfileobj(source_file, out)
        shutil.copymode(src, dest)

    folder.mkdir(parents=True)
    with (folder / "README.md").open("x", encoding="utf-8") as stream:
        stream.write(content)
    refresh_index(root, True)


def atomic_text(dest, page):
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_text(page, encoding="utf-8")
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


def inspect_project(root):
    """List bounded path hints only. Version identity needs a human or agent review."""
    hints = {"experiments", "workspace", "results", "runs", "reports", "outputs",
             "eval", "logs", "configs", "src", "scripts", "tests"}
    skip = {"node_modules", "venv", "__pycache__", "dist", "build", "data", "datasets",
            "checkpoints", "models", "images"}
    pending = [(root, 0)]
    remaining = 100
    print("Read-only inventory (names only, up to 100 entries)")
    while pending and remaining:
        folder, depth = pending.pop(0)
        try:
            with os.scandir(folder) as entries:
                visible = []
                for entry in entries:
                    if entry.name.startswith(".") or entry.is_symlink() or not entry.name.isprintable():
                        continue
                    visible.append((entry.name, entry.is_dir(follow_symlinks=False)))
                    if len(visible) > remaining:
                        break
        except PermissionError:
            print("Skipped inaccessible folder:", folder.relative_to(root))
            continue
        for name, directory in sorted(visible)[:remaining]:
            child = folder / name
            print(child.relative_to(root).as_posix() + ("/" if directory else ""))
            remaining -= 1
            if not directory or depth >= 2 or name.casefold() in skip:
                continue
            if depth == 0 or name.casefold() in hints or folder.name.casefold() in hints:
                pending.append((child, depth + 1))
    if not remaining:
        print("Inventory limited. Inspect the relevant module separately.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path, help="Existing project root")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("inspect", help="List project structure without writing files")
    create = commands.add_parser("new", help="Copy source files into a new experiment")
    create.add_argument("id")
    create.add_argument("--title", required=True)
    create.add_argument("--parent", default="")
    create.add_argument("--copy", action="append", required=True, metavar="FILE",
                        help="Copy a relative source file (repeat for more files)")
    create.add_argument("--from-run", help="Copy from a numbered snapshot of --parent")
    overview = commands.add_parser("index", help="Refresh the experiment table")
    snap = commands.add_parser("snapshot", help="Save the code and command without launching it")
    snap.add_argument("id")
    snap.add_argument("argv", nargs="+", help="Command after --")
    for sub in (create, overview, snap):
        sub.add_argument("--apply", action="store_true", help="Write files (default is preview)")
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    require(root.is_dir(), "Project root must be a directory")
    if args.command == "inspect":
        inspect_project(root)
    elif args.command == "new":
        new(root, args)
    elif args.command == "snapshot":
        snapshot(root, args)
    else:
        refresh_index(root, args.apply)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
