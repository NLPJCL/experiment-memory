"""Local experiment cards. Python 3.9+, standard library only."""
import argparse
import html
import json
import os
from pathlib import Path
import re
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
    for target in (folder, work):
        if target:
            require(not target.exists(), f"Refusing to replace {target}")
    card = dict(schema="workbench/v1", title=args.title.strip(), parent=parent, status="draft",
                hypothesis="", criterion="", runs=[], finding="", deviation="", evidence=[],
                decisions=[], next="")
    validate_card(card)
    lang = cfg.get("language", "en")
    body = (ASSETS / f"card.{lang}.md").read_text(encoding="utf-8")
    body = body.replace("{{workspace}}", work.relative_to(root).as_posix() if work else "—")
    header = json.dumps(card, ensure_ascii=False, indent=2)
    content = "<!-- experiment-workbench:v1 -->\n```json\n" + header + "\n```\n\n" + body
    print(folder / "README.md")
    if work:
        print(work, cfg.get("workdirs", []))
    if not args.apply:
        print("Preview only", file=sys.stderr)
        return
    folder.mkdir(parents=True)
    with (folder / "README.md").open("x", encoding="utf-8") as stream:
        stream.write(content)
    if work:
        work.mkdir(parents=True)
        for sub in cfg.get("workdirs", []):
            (work / sub).mkdir()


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
    commands.add_parser("check")
    board = commands.add_parser("render", help="Preview or write an offline dashboard")
    for sub in (init, create, board):
        sub.add_argument("--apply", action="store_true", help="Write files (default is preview)")
    args = parser.parse_args()
    root = args.root.resolve(strict=True)
    require(root.is_dir(), "Project root must be a directory")
    if args.command == "init":
        setup(root, args)
        return
    cfg = decode(safe(root, PROFILE).read_text(encoding="utf-8"))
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
