"""Offline acceptance tests. All writes are confined to disposable projects."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SKILL = Path(__file__).resolve().parents[1] / "skills/experiment-memory"
TOOL = SKILL / "scripts/memory.py"


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "Independent project"
        self.root.mkdir()

    def call(self, *args, error=None):
        p = subprocess.run([sys.executable, "-B", str(TOOL), "--root", str(self.root), *args],
                           text=True, encoding="utf-8", capture_output=True)
        if error:
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(error, p.stderr)
        else:
            self.assertEqual(0, p.returncode, p.stderr)
        return p

    def create(self, key, *args):
        self.call("new", key, "--title", "Trial", *args, "--apply")
        return self.root / "experiments" / key / "README.md"

    def test_inspect_empty_and_existing_projects_is_read_only(self):
        self.call("inspect")
        self.assertEqual([], list(self.root.iterdir()))
        files = ["README.md", "src/search.py", "results/dev/v1/result.txt",
                 "results/dev/v2/result.txt", "results/report.json", "data/sample.txt",
                 ".env", ".agents/skills/anything", "repo/.git/config"]
        for name in files:
            path = self.root / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("private content")
        (self.root / "alias").symlink_to(self.root / "results")
        def state():
            return {p: (p.stat().st_mtime_ns, p.stat().st_size) for p in self.root.rglob("*")}
        before = state()
        view = self.call("inspect").stdout
        for name in ("README.md", "src/search.py", "results/dev/v1/", "results/dev/v2/",
                     "results/report.json"):
            self.assertIn(name, view)
        for hidden in ("private content", "alias", ".env", ".agents", ".git", "sample.txt"):
            self.assertNotIn(hidden, view)
        self.call("inspect", "--apply", error="unrecognized arguments")
        self.assertEqual(before, state())

    def test_inspect_finds_module_records_without_importing_history(self):
        folder = self.root / "search/experiments"
        folder.mkdir(parents=True)
        table = folder / "README.md"
        table.write_text("notes")
        (folder / "v3").mkdir()
        view = self.call("inspect").stdout
        self.assertIn("search/experiments/README.md", view)
        self.assertIn("search/experiments/v3/", view)
        self.assertEqual("notes", table.read_text())
        self.assertFalse((self.root / "experiments").exists())
        self.assertFalse((self.root / "search/workspace").exists())

    def test_inspect_limits_large_listings(self):
        for i in range(150):
            (self.root / str(i)).touch()
        view = self.call("inspect").stdout
        self.assertIn("Inventory limited", view)
        self.assertEqual(sum(line.isdigit() for line in view.splitlines()), 100)

    def test_copies_are_independent(self):
        original = self.root / "src/search.py"
        original.parent.mkdir()
        original.write_text("original")
        config = self.root / "settings.toml"
        config.write_text("limit = 8")
        args = ("--title", "Search", "--copy", "src/search.py", "--copy", "settings.toml")
        self.call("new", "v1", *args)
        self.assertEqual({"src", "settings.toml"}, {p.name for p in self.root.iterdir()})
        self.call("new", "v1", *args, "--apply")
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

    def test_rejects_unsafe_or_missing_inputs_before_writing(self):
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

    def test_index_preserves_notes_and_orders_versions(self):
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

    def test_module_roots_do_not_share_versions(self):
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

    def test_refresh_after_rename_preserves_notes_and_one_table(self):
        (self.root / "a.py").touch()
        self.create("v1", "--copy", "a.py")
        path = self.root / "experiments/README.md"
        expected = "before\n" + path.read_text() + "after\n"
        previous = expected.replace("experiment-memory:index", "experiment-workbench:index")
        path.write_text(previous)
        self.call("index")
        self.assertEqual(path.read_text(), previous)
        self.call("index", "--apply")
        self.assertEqual(path.read_text(), expected)
        path.write_text(previous + expected)
        self.call("index", "--apply", error="Conflicting index markers")
        self.assertEqual(path.read_text(), previous + expected)

    def test_invalid_table_does_not_leave_partial_version(self):
        (self.root / "a.py").touch()
        self.create("v1", "--copy", "a.py")
        path = self.root / "experiments/README.md"
        saved = path.read_text().split("<!-- /experiment-memory:index -->")[0]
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

    def test_rejects_invalid_version_and_linked_workspace(self):
        (self.root / "a.py").touch()
        for name in ("../v1", "v0", "v1/b"):
            self.call("new", name, "--title", "Trial", "--copy", "a.py",
                      "--apply", error="version ID")
        outside = self.root.parent / "elsewhere"
        outside.mkdir()
        (self.root / "workspace").symlink_to(outside, target_is_directory=True)
        self.call("new", "v1", "--title", "Trial", "--copy", "a.py",
                  "--apply", error="Symlink")
        self.assertFalse(list(outside.iterdir()))
        self.assertFalse((self.root / "experiments").exists())


if __name__ == "__main__":
    unittest.main()
