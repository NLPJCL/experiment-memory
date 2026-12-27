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
