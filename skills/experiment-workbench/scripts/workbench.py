"""Local experiment cards. Python 3.9+, standard library only."""
import argparse
import html
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sys
import tempfile

ASSETS = Path(__file__).resolve().parents[1] / "assets"
PROFILE = ".experiment-workbench.json"
MARKER = "<!-- experiment-workbench:board/v1 -->"
RUN = {"running", "paused", "failed", "completed", "cancelled"}
STATES = RUN | {"draft", "planned"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def text(value, label):
    require(isinstance(value, str) and value.strip(), f"Missing text: {label}")
    return value


def identifier(value):
    require(re.fullmatch(r"[\w][\w.-]{0,95}", text(value, "ID")) and
            not value.endswith("."), f"Invalid ID: {value!r}")
    return value


def decode(raw):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "Duplicate JSON key")
        return obj
    data = json.loads(raw, object_pairs_hook=unique)
    require(isinstance(data, dict), "Expected a JSON object")
    return data


def safe(root, relative):
    """Only use plain project-relative paths, including for existing files."""
    path = root
    for part in text(relative, "path").split("/"):
        require(part not in ("", ".", "..") and part.lower() != ".git" and
                not re.search(r'[\\:\x00-\x1f]', part), f"Unsafe path: {relative}")
        path = path / part
        require(not path.is_symlink(), f"Symlink not supported: {path}")
    return path


def validate_profile(root, profile):
    require(profile.get("version") == 1, "Expected profile version 1")
    text(profile.get("project"), "project")
    require(profile.get("language", "en") in ("zh", "en"), "language: zh or en")
    modules = profile.get("modules")
    require(isinstance(modules, dict) and modules, "Define at least one module")
    roots = []

    def reserve(rel, directory):
        path = safe(root, rel)
        if path.exists():
            require(path.is_dir() if directory else path.is_file(), f"Wrong type: {rel}")
        key = Path(str(path).casefold())
        for other in roots:
            require(key != other and other not in key.parents and key not in other.parents,
                    f"Overlapping paths: {rel} and {other}")
        roots.append(key)

    reserve(PROFILE, False)
    for name, mod in modules.items():
        identifier(name)
        require(isinstance(mod, dict), f"Invalid module {name}")
        text(mod.get("purpose"), f"{name}.purpose")
        reserve(mod.get("cards"), True)
        if mod.get("workspace") is not None:
            reserve(mod["workspace"], True)
    if profile.get("assets") is not None:
        reserve(profile["assets"], False)
    if profile.get("dashboard") is not None:
        require(text(profile["dashboard"], "dashboard").endswith(".html"), "Expected .html")
        reserve(profile["dashboard"], False)
    dirs = profile.get("workdirs", [])
    require(isinstance(dirs, list), "workdirs must be a list")
    require(len({identifier(d).casefold() for d in dirs}) == len(dirs), "Duplicate workdir")


def setup(root, args):
    path = safe(root, PROFILE)
    require(not path.exists(), f"Existing profile: {path}. Review it in place.")
    if args.config:
        raw = sys.stdin.read() if args.config == "-" else Path(args.config).read_text(encoding="utf-8")
    else:
        raw = (ASSETS / (args.template + ".json")).read_text(encoding="utf-8")
    cfg = decode(raw)
    if args.project:
        cfg["project"] = args.project
    if args.language:
        cfg["language"] = args.language
    validate_profile(root, cfg)
    data = json.dumps(cfg, ensure_ascii=False, indent=2) + "\n"
    print(data, end="")
    if args.apply:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(data)
        print(f"Created {path}")
    else:
        print(f"Preview only: {path}", file=sys.stderr)


def validate_card(card):
    require(card.get("schema") == "workbench/v1", "Unknown card schema")
    text(card.get("title"), "title")
    state = text(card.get("status"), "status")
    require(state in STATES, f"Bad status: {state}")
    for key in ("parent", "hypothesis", "criterion", "finding", "deviation", "next"):
        require(isinstance(card.get(key), str), f"Expected text: {key}")
    for key in ("runs", "evidence", "decisions"):
        require(isinstance(card.get(key), list), f"Expected list: {key}")
    if state != "draft":
        for key in ("hypothesis", "criterion", "next"):
            text(card[key], key)
    runs = {}
    for row in card["runs"]:
        require(isinstance(row, dict), "Run must be an object")
        key = identifier(row.get("id"))
        require(key not in runs, f"Duplicate run: {key}")
        status = text(row.get("status"), "run.status")
        require(status in RUN, f"Bad run status: {status}")
        text(row.get("snapshot"), "run.snapshot")
        if status == "completed":
            text(row.get("artifact"), "run.artifact")
        if status in ("cancelled", "failed"):
            text(row.get("reason"), "run.reason")
        runs[key] = status
    require(state not in ("draft", "planned") or not runs, "Runs already exist")
    if state in ("running", "failed", "completed"):
        require(state in runs.values(), f"No {state} run")
    require(state == "running" or "running" not in runs.values(), "Run still active")
    if state == "completed":
        for key in ("finding", "deviation"):
            text(card[key], key)
    if card["finding"].strip():
        require(card["evidence"], "Finding without evidence")
    for key in card["evidence"]:
        require(runs.get(identifier(key)) == "completed", f"Invalid evidence: {key}")
    for entry in card["decisions"]:
        require(isinstance(entry, dict), "Decision must be an object")
        for field in ("by", "action", "reason", "at"):
            text(entry.get(field), "decision." + field)
        if "run" in entry:
            require(identifier(entry["run"]) in runs, "Unknown decision run")


def collect(root, cfg):
    cards = {}
    for module, spec in cfg["modules"].items():
        folder = safe(root, spec["cards"])
        if not folder.exists():
            continue
        for sub in sorted(folder.iterdir()):
            if sub.is_symlink():
                print(f"Skipped link: {sub}", file=sys.stderr)
                continue
            if not sub.is_dir():
                continue
            path = sub / "README.md"
            require(not path.is_symlink(), f"Linked card: {path}")
            if not path.is_file():
                print(f"Skipped directory without README: {sub}", file=sys.stderr)
                continue
            raw = path.read_text(encoding="utf-8-sig")
            if not raw.startswith("<!-- experiment-workbench"):
                print(f"Skipped legacy record: {path}", file=sys.stderr)
                continue
            try:
                match = re.match(r"<!-- experiment-workbench:v1 -->\n```json\n(.*?)\n```(?:\n|$)", raw, re.S)
                require(match, "Invalid card header")
                card = decode(match[1])
                validate_card(card)
                key = module + "/" + identifier(sub.name)
                cards[key] = card
            except ValueError as error:
                raise ValueError(f"{path}: {error}") from error
    visited = set()
    for key in cards:
        chain = set()
        node = key
        while node and node not in visited:
            require(node in cards, f"{key}: missing parent {node}")
            require(node not in chain, f"{key}: parent cycle at {node}")
            chain.add(node)
            node = cards[node]["parent"]
        visited.update(chain)
    return cards


def create_files(folder, work, content, subdirs, sources, args):
    for target in (folder, work):
        if target:
            require(not target.exists(), f"Refusing to replace {target}")
    print(folder / "README.md")
    if work:
        print(work, subdirs)
    for relative, source in sources.items():
        print(source, "->", work / "code" / relative)
    if not args.apply:
        print("Preview only", file=sys.stderr)
        return
    if work:
        work.mkdir(parents=True)
        if sources:
            # Keep local copies and outputs out of Git without changing project rules.
            with (work / ".gitignore").open("x", encoding="utf-8") as ignore:
                ignore.write("*\n")
        for sub in subdirs:
            (work / sub).mkdir()
        for relative, source in sources.items():
            dest = work / "code" / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            with source.open("rb") as src, dest.open("xb") as out:
                shutil.copyfileobj(src, out)
            shutil.copymode(source, dest)
    # Record a new experiment only once all inputs have been copied.
    folder.mkdir(parents=True)
    with (folder / "README.md").open("x", encoding="utf-8") as stream:
        stream.write(content)


INDEX_START = "<!-- experiment-workbench:index -->"
INDEX_END = "<!-- /experiment-workbench:index -->"
VERSION = re.compile(r"v[1-9][0-9]{0,8}")


def personal_index(root, apply, *, validate_only=False):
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
    if INDEX_START in original or INDEX_END in original:
        require(original.count(INDEX_START) == original.count(INDEX_END) == 1 and
                original.index(INDEX_START) < original.index(INDEX_END), "Invalid index markers")
        data = original.partition(INDEX_START)[0] + table + original.partition(INDEX_END)[2]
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


def personal(root, args):
    """Start an isolated experiment without a project profile."""
    key = identifier(args.id)
    require(not args.module and VERSION.fullmatch(key), "Use a version ID such as v1")
    require(args.copy, "Specify each input file with --copy")
    title = text(args.title, "title").strip()
    require(len(title.splitlines()) == 1, "Use a single-line title")
    base = root
    origin = "正式文件"
    require(not args.from_run or args.parent, "--from-run requires --parent")
    if args.parent:
        origin = identifier(args.parent)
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
        personal_index(root, False, validate_only=True)
    create_files(folder, work, content, ["code", "runs"], sources, args)
    if args.apply:
        personal_index(root, True)


def new(root, cfg, cards, args):
    modules = cfg["modules"]
    name = args.module or (next(iter(modules)) if len(modules) == 1 else None)
    require(name in modules, f"Select --module from {list(modules)}")
    spec = modules[name]
    key = identifier(args.id)
    parent = args.parent
    if parent and "/" not in parent:
        parent = name + "/" + parent
    require(not parent or parent in cards, f"Missing parent: {parent}")
    folder = safe(root, spec["cards"] + "/" + key)
    work = safe(root, spec["workspace"] + "/" + key) if spec.get("workspace") else None
    card = dict(schema="workbench/v1", title=args.title.strip(), parent=parent, status="draft",
                hypothesis="", criterion="", runs=[], finding="", deviation="", evidence=[],
                decisions=[], next="")
    validate_card(card)
    lang = cfg.get("language", "en")
    body = (ASSETS / f"card.{lang}.md").read_text(encoding="utf-8")
    body = body.replace("{{workspace}}", work.relative_to(root).as_posix() if work else "—")
    header = json.dumps(card, ensure_ascii=False, indent=2)
    content = "<!-- experiment-workbench:v1 -->\n```json\n" + header + "\n```\n\n" + body
    create_files(folder, work, content, cfg.get("workdirs", []), {}, args)


def render(root, cfg, cards, apply):
    dest = safe(root, cfg.get("dashboard"))
    if dest.exists():
        with dest.open(encoding="utf-8") as stream:
            require(stream.readline().rstrip() == MARKER, f"Unmanaged output: {dest}")
    print(dest)
    if not apply:
        print("Preview only", file=sys.stderr)
        return
    rows = []
    for key, card in cards.items():
        row = {k: card[k] for k in ("title", "status", "parent", "finding", "next", "evidence")}
        row.update(id=key, runs=[dict(id=r["id"], status=r["status"]) for r in card["runs"]])
        rows.append(row)
    payload = json.dumps(dict(project=cfg["project"], lang=cfg.get("language", "en"),
                              rows=rows), ensure_ascii=False).replace("<", "\\u003c")
    template = (ASSETS / "dashboard.html").read_text(encoding="utf-8")
    page = MARKER + "\n" + template.replace("__DATA__", payload)
    dest.parent.mkdir(parents=True, exist_ok=True)
    atomic_text(dest, page)


def atomic_text(dest, page):
    with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as f:
        tmp = Path(f.name)
    try:
        tmp.write_text(page, encoding="utf-8")
        os.replace(tmp, dest)
    finally:
        tmp.unlink(missing_ok=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path, help="Existing project root")
    commands = parser.add_subparsers(dest="command", required=True)
    init = commands.add_parser("init", help="Preview or create the project profile only")
    source = init.add_mutually_exclusive_group(required=True)
    source.add_argument("--template", choices=["solo", "team", "pipeline"])
    source.add_argument("--config", help="Profile JSON file or - for stdin")
    init.add_argument("--project")
    init.add_argument("--language", choices=["zh", "en"])
    create = commands.add_parser("new", help="Preview or create a draft and optional workspace")
    create.add_argument("id")
    create.add_argument("--module")
    create.add_argument("--title", required=True)
    create.add_argument("--parent", default="")
    create.add_argument("--copy", action="append", metavar="FILE",
                        help="Personal mode: copy a relative source file (repeat for more files)")
    create.add_argument("--from-run", help="Copy from a numbered snapshot of --parent")
    overview = commands.add_parser("index", help="Refresh the personal experiment table")
    snap = commands.add_parser("snapshot", help="Save the code and command without launching it")
    snap.add_argument("id")
    snap.add_argument("argv", nargs="+", help="Command after --")
    commands.add_parser("check")
    board = commands.add_parser("render", help="Preview or write an offline dashboard")
    for sub in (init, create, board, overview, snap):
        sub.add_argument("--apply", action="store_true", help="Write files (default is preview)")
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    require(root.is_dir(), "Project root must be a directory")
    if args.command == "init":
        setup(root, args)
        return
    profile = safe(root, PROFILE)
    if args.command in ("index", "snapshot"):
        require(not profile.exists(), "Personal command unavailable with an existing project profile")
        if args.command == "index":
            personal_index(root, args.apply)
        else:
            snapshot(root, args)
        return
    if args.command == "new":
        if not profile.exists():
            personal(root, args)
            return
        require(not args.copy and not args.from_run, "Use the existing project profile without --copy/--from-run")
    cfg = decode(profile.read_text(encoding="utf-8"))
    validate_profile(root, cfg)
    cards = collect(root, cfg)
    print(f"OK: {len(cards)} cards, {sum(len(c['runs']) for c in cards.values())} runs")
    if args.command == "new":
        new(root, cfg, cards, args)
    elif args.command == "render":
        render(root, cfg, cards, args.apply)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as exc:
        sys.exit(str(exc))
