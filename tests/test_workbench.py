"""Offline acceptance tests. All writes are confined to disposable projects."""
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills/experiment-workbench"
TOOL = SKILL / "scripts/workbench.py"
CONFIG = ".experiment-workbench.json"


def edit(path, **updates):
    head, raw, rest = path.read_text(encoding="utf-8").split("```", 2)
    data = json.loads(raw[4:])
    data.update(updates)
    path.write_text(head + "```json\n" + json.dumps(data) + "\n```" + rest, encoding="utf-8")


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "Independent project"
        self.root.mkdir()

    def call(self, *args, raw=None, error=None):
        p = subprocess.run([sys.executable, "-B", str(TOOL), "--root", str(self.root), *args],
                           input=raw, text=True, encoding="utf-8", capture_output=True)
        if error:
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(error, p.stderr)
        else:
            self.assertEqual(0, p.returncode, p.stderr)
        return p

    def init(self, template="solo"):
        self.call("init", "--template", template, "--apply")

    def create(self, key="a", *args):
        self.call("new", key, "--title", "Trial", *args, "--apply")
        return self.root / "experiments" / key / "README.md"

    def test_personal_copies_are_independent(self):
        original = self.root / "src/search.py"
        original.parent.mkdir()
        original.write_text("original")
        config = self.root / "settings.toml"
        config.write_text("limit = 8")
        args = ("--title", "Search", "--copy", "src/search.py", "--copy", "settings.toml")
        self.call("new", "v1", *args)
        self.assertEqual({"src", "settings.toml"}, {p.name for p in self.root.iterdir()})
        self.call("new", "v1", *args, "--apply")
        self.assertFalse((self.root / CONFIG).exists())
        work = self.root / "workspace"
        first = work / "v1/code/src/search.py"
        self.assertFalse(first.samefile(original))
        first.write_text("first")
        self.call("new", "v2", *args, "--parent", "v1", "--apply")
        second = work / "v2/code/src/search.py"
        self.assertEqual("first", second.read_text())
        self.assertEqual(config.read_bytes(), (work / "v2/code/settings.toml").read_bytes())
        self.assertEqual([], list((work / "v2/runs").iterdir()))
        record = self.root / "experiments/v2/README.md"
        self.assertTrue(record.is_file())
        second.write_text("second")
        self.call("new", "v2", *args, "--apply", error="Refusing")
        self.assertEqual("first", first.read_text())
        self.assertEqual("second", second.read_text())
        self.assertEqual("original", original.read_text())

    def test_personal_rejects_unsafe_or_missing_inputs_before_writing(self):
        (self.root / "a.py").write_text("source")
        (self.root / "alias").symlink_to(self.root / "a.py")
        for name, error in (("missing.py", "Expected a source file"), ("alias", "Symlink"),
                            ("../a", "Unsafe"), (".git/config", "Unsafe")):
            self.call("new", "v1", "--title", "Search", "--copy", "a.py",
                      "--copy", name, "--apply", error=error)
        self.call("new", "v2", "--title", "Search", "--parent", "v1", "--copy", "a.py",
                  "--apply", error="Missing parent")
        self.assertFalse((self.root / "workspace").exists())
        self.assertFalse((self.root / "experiments").exists())

    def test_personal_does_not_override_a_profile(self):
        self.init()
        self.call("new", "v1", "--title", "Search", "--copy", "a.py",
                  "--apply", error="existing project profile")
        self.assertFalse((self.root / "workspace").exists())

    def test_personal_index_preserves_notes_and_orders_versions(self):
        (self.root / "app.py").write_text("base")
        self.create("v2", "--copy", "app.py")
        table = self.root / "experiments/README.md"
        table.write_text("My own notes\n" + table.read_text() + "\nEnd of notes\n")
        self.create("v10", "--parent", "v2", "--copy", "app.py")
        note = self.root / "experiments/v10/README.md"
        note.write_text(note.read_text().replace("未运行", "11 | 12").replace("准备中", "待确认"))
        old = table.read_bytes()
        self.call("index")
        self.assertEqual(old, table.read_bytes())
        self.call("index", "--apply")
        data = table.read_text()
        self.assertLess(data.index("[v10]"), data.index("[v2]"))
        self.assertIn("11 &#124; 12", data)
        self.assertIn("待确认", data)
        self.assertTrue(data.startswith("My own notes\n") and data.endswith("End of notes\n"))
        self.call("index", "--apply")
        self.assertEqual(data, table.read_text())

    def test_can_recover_a_run_without_touching_later_edits(self):
        (self.root / "a.py").write_text(
            "import os, sys, pathlib\nprint(sys.argv[1])\n"
            "pathlib.Path('temp').touch()\n"
            "(pathlib.Path(os.environ['RUN_DIR'])/'results'/'test').write_text('ok')\n")
        (self.root / "config.txt").write_text("old")
        self.create("v1", "--copy", "a.py", "--copy", "config.txt")
        work = self.root / "workspace/v1"
        args = ("v1", "--", sys.executable, "-B", "a.py", "hello $USER")
        self.call("snapshot", *args)
        self.assertFalse(list((work / "runs").iterdir()))
        self.call("snapshot", "--apply", *args)
        run = work / "runs/01"
        self.assertFalse((run / "tmp").exists())
        (work / "code/config.txt").write_text("new")
        self.call("snapshot", "--apply", *args)
        self.assertEqual((work / "runs/02/snapshot/config.txt").read_text(), "new")
        subprocess.run(["sh", str(run / "command.sh")], check=True)
        self.assertEqual((run / "logs/output.log").read_text().strip(), "hello $USER")
        self.assertEqual((run / "results/test").read_text(), "ok")
        self.assertFalse((run / "snapshot/temp").exists())
        self.assertFalse((work / "code/temp").exists())
        self.assertNotEqual(0, subprocess.run(["sh", str(run / "command.sh")],
                                             capture_output=True).returncode)
        self.create("v2", "--parent", "v1", "--from-run", "01", "--copy", "config.txt")
        self.assertEqual((self.root / "workspace/v2/code/config.txt").read_text(), "old")
        self.assertEqual((work / "code/config.txt").read_text(), "new")

    def test_personal_module_roots_do_not_share_versions(self):
        base = self.root
        for module in ("search", "ranking"):
            self.root = base / module
            self.root.mkdir()
            (self.root / "a.py").write_text(module)
            self.create("v1", "--copy", "a.py")
            self.call("snapshot", "--apply", "v1", "--", "echo", "hello")
        for module in ("search", "ranking"):
            self.assertEqual((base / module / "workspace/v1/runs/01/snapshot/a.py").read_text(), module)
            self.assertTrue((base / module / "experiments/README.md").exists())
        self.assertFalse((base / "experiments").exists())

    def test_personal_invalid_table_does_not_leave_partial_version(self):
        (self.root / "a.py").touch()
        self.create("v1", "--copy", "a.py")
        path = self.root / "experiments/README.md"
        saved = path.read_text().split("<!-- /experiment-workbench:index -->")[0]
        path.write_text(saved)
        self.call("new", "v2", "--title", "Search", "--copy", "a.py",
                  "--apply", error="Invalid index markers")
        self.assertEqual(saved, path.read_text())
        self.assertFalse((self.root / "workspace/v2").exists())
        self.assertFalse((self.root / "experiments/v2").exists())

    def test_snapshot_rejects_links_and_env_files(self):
        (self.root / "a.py").touch()
        self.create("v1", "--copy", "a.py")
        work = self.root / "workspace/v1"
        link = work / "code/link"
        link.symlink_to(self.root)
        self.call("snapshot", "--apply", "v1", "--", "echo", "test", error="Linked")
        link.unlink()
        (work / "code/.env").touch()
        self.call("snapshot", "--apply", "v1", "--", "echo", "test", error="private files")
        self.assertFalse(list((work / "runs").iterdir()))

    def test_preview_and_repeated_init(self):
        cfg = self.call("init", "--template", "solo").stdout
        self.assertFalse(list(self.root.iterdir()))
        self.call("init", "--config", "-", "--apply", raw=cfg)
        self.call("init", "--template", "pipeline", "--apply", error="Existing")
        self.call("new", "a", "--title", "Trial")
        self.call("check")
        self.call("render")
        self.assertEqual([CONFIG], [p.name for p in self.root.iterdir()])

    def test_single_and_legacy(self):
        self.init()
        old = self.root / "experiments" / "older" / "README.md"
        old.parent.mkdir(parents=True)
        old.write_text("historical record")
        path = self.create()
        self.assertEqual(self.call("check").stdout.strip(), "OK: 1 cards, 0 runs")
        self.assertIn("Skipped legacy", self.call("check").stderr)
        self.assertEqual("historical record", old.read_text())
        self.assertFalse((self.root / "workspace").exists())
        original = path.read_bytes()
        self.call("new", "a", "--title", "Other", "--apply", error="Refusing")
        self.assertEqual(path.read_bytes(), original)

    def test_team_customization(self):
        text = (SKILL / "references/architectures.md").read_text(encoding="utf-8")
        cfg = json.loads(text.split("```json\n")[1].split("```")[0])
        self.call("init", "--config", "-", "--language", "en", "--apply", raw=json.dumps(cfg))
        self.call("new", "x", "--title", "Test", "--apply", error="Select --module")
        self.create("cold", "--module", "client")
        self.assertIn("Reproduction", (self.root / "mobile/studies/cold/README.md").read_text())
        self.call("render", "--apply")
        self.assertTrue((self.root / "reports/overview.html").is_file())

    def test_multimodule_tree_and_cycle(self):
        self.init("pipeline")
        self.create("train", "--module", "rl")
        self.create("judge", "--module", "eval", "--parent", "rl/train")
        self.assertTrue((self.root / "rl/workspace/train/snapshots").is_dir())
        self.assertIn("2 cards", self.call("check").stdout)
        edit(self.root / "rl/experiments/train/README.md", parent="eval/judge")
        self.call("check", error="cycle")

    def test_missing_parent_and_existing_workspace(self):
        self.init("team")
        self.call("new", "x", "--module", "growth", "--parent", "missing",
                  "--title", "x", "--apply", error="Missing parent")
        (self.root / "teams/growth/workspace/x").mkdir(parents=True)
        self.call("new", "x", "--module", "growth", "--title", "x", "--apply", error="Refusing")
        self.assertFalse((self.root / "teams/growth/experiments").exists())

    def test_invalid_paths(self):
        cfg = json.loads(self.call("init", "--template", "solo").stdout)
        for bad in ("../outside", "/tmp/elsewhere", ".git/config", "x/../../x", "C:\\folder"):
            cfg["modules"]["main"]["cards"] = bad
            self.call("init", "--config", "-", "--apply", raw=json.dumps(cfg), error="Unsafe path")
        self.assertFalse(list(self.root.iterdir()))
        self.init()
        self.call("new", "..", "--title", "bad", "--apply", error="Invalid ID")
        self.call("new", "x/y", "--title", "bad", "--apply", error="Invalid ID")

    def test_unsafe_alias(self):
        self.init()
        link = self.root / "experiments"
        link.symlink_to(self.root.parent, target_is_directory=True)
        self.call("new", "test", "--title", "bad", "--apply", error="Symlink")
        self.assertFalse((self.root.parent / "test").exists())

    def test_duplicate_key_and_overlap(self):
        self.call("init", "--config", "-", raw='{"version":1,"version":1}', error="Duplicate")
        cfg = json.loads(self.call("init", "--template", "solo").stdout)
        cfg["modules"]["main"]["workspace"] = "experiments/raw"
        self.call("init", "--config", "-", raw=json.dumps(cfg), error="Overlapping")

    def test_decisions_failures_and_completed_runs(self):
        self.init()
        path = self.create()
        run = dict(id="01", status="failed", reason="crash", snapshot="rev")
        edit(path, status="failed", runs=[run], criterion="A", hypothesis="B", next="C")
        self.call("check")
        edit(path, finding="bad", evidence=["01"])
        self.call("check", error="Invalid evidence")
        edit(path, finding="", evidence=[], runs=[run, run])
        self.call("check", error="Duplicate run")
        edit(path, status="completed", runs=[run], finding="x", deviation="none")
        self.call("check", error="No completed")
        run.update(id="02", status="completed", artifact="private-locator")
        edit(path, runs=[run], evidence=["02"], decisions=[
            dict(run="missing", by="lead", at="2026-01-01", action="wait", reason="review")])
        self.call("check", error="Unknown decision run")

    def test_documented_card_and_private_fields(self):
        self.init()
        path = self.create()
        document = (SKILL / "references/operations.md").read_text(encoding="utf-8")
        sample = document.split("````markdown\n")[1].split("\n````")[0]
        path.write_text(sample + "\nprivate-note", encoding="utf-8")
        edit(path, title="abc</script><script>bad()</script>")
        self.call("render", "--apply")
        page = (self.root / "experiments.html").read_text(encoding="utf-8")
        self.assertNotIn("private-note", page)
        self.assertNotIn("reports/comparison.md", page)
        self.assertNotIn("<script>bad()", page)
        data = json.loads(re.search(r'id="payload">(.*?)</script>', page)[1])
        self.assertEqual(data["rows"][0]["evidence"], ["r1"])
        self.call("render", "--apply")

    def test_existing_html_protected(self):
        self.init()
        board = self.root / "experiments.html"
        board.write_text("personal page")
        self.call("render", "--apply", error="Unmanaged")
        self.assertEqual(board.read_text(), "personal page")


if __name__ == "__main__":
    unittest.main()
