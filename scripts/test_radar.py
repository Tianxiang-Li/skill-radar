"""Offline end-to-end checks. Do not use real accounts or the user's HOME."""

import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import collect
import github_rank as gh
import install
import inventory
import radar
import topics
import watch


class Radar(unittest.TestCase):
    def setUp(self):
        offline = patch.object(watch.catalog, "scan", side_effect=lambda *_: watch.radar.empty_feeds())
        offline.start()
        self.addCleanup(offline.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.work = self.root / "run"
        self.work.mkdir()
        self.target = self.root / ".codex/skills"
        self.note = dict(
            title="AI 写作 Skill",
            text="英文润色 Humanizer",
            author="not retained",
            url="https://www.xiaohongshu.com/explore/" + "b" * 24 + "?secret=hide",
            raw={"likes": 14, "collects": 22},
        )
        self.entry = dict(
            repo="demo/write", paths=["skills/draft"], license="MIT", categories=["writing"]
        )
        self.row = dict(self.entry, stars=45, week=10)
        self.ranks = dict(at="test", rows=[self.row], searched=1, errors=0)
        for stub in (
            patch.object(watch, "BASE", self.root / "reports"),
            patch.object(inventory, "h", self.root),
            patch.object(Path, "home", return_value=self.root),
        ):
            stub.start()
            self.addCleanup(stub.stop)

    def cli(self, *args):
        with patch.object(sys, "argv", ["watch.py", *args]):
            return watch.main()

    def make(self, name="draft", **kwargs):
        md = self.work / "stage" / name / "SKILL.md"
        md.parent.mkdir(parents=True, exist_ok=True)
        md.write_text(f"---\nname: {name}\ndescription: Draft prose\n---\nReview prose.")
        (md.parent / "LICENSE").write_text("MIT")
        return dict(
            dict(
                repo="demo/write",
                path="skills/draft",
                license="MIT",
                name=name,
                sha256=hashlib.sha256(md.read_bytes()).hexdigest(),
                commit="1" * 40,
                dependencies="no external libraries",
                test="verified content",
                free=True,
                dependencies_ok=True,
                test_ok=True,
            ),
            **kwargs,
        )

    def exercise(self, *args, **kwargs):
        def reviewer(work):
            self.work = work
            result = self.make(*args, **kwargs)
            (work / "review.json").write_text(json.dumps([result]))
            return "offline fixture"

        return reviewer

    def test_persist_and_override(self):
        self.cli("configure", "--categories", "写作", "dev", "writing")
        self.assertEqual(watch.preferences(), ("writing", "dev"))
        with patch.object(gh, "scan", return_value=self.ranks) as scan:
            self.cli("github", "--categories", "career")
            scan.assert_called_once_with(keys=("career",))
        self.assertEqual(watch.preferences(), ("writing", "dev"))

    def test_setup_is_local_and_never_authorizes_other_actions(self):
        with (
            patch.object(watch, "has_agent", return_value=False),
            patch.object(watch, "run") as run,
            patch.object(watch.sp, "run") as subprocess,
        ):
            self.assertEqual(self.cli("setup"), 0)
            for flags in (["--install"], ["--with-xhs"], ["--github-cli"], ["--categories", "nope"]):
                with self.assertRaises(SystemExit):
                    self.cli("setup", *flags)
            self.assertFalse((watch.BASE / "preferences.json").exists())
            run.assert_not_called()
            subprocess.assert_not_called()

    def test_setup_saves_only_first_choice_and_gh_is_per_run(self):
        with (
            patch.object(watch, "has_agent", return_value=False),
            patch.object(gh, "scan", return_value=self.ranks) as scan,
            patch.object(watch, "collect") as xhs,
            patch.object(watch, "enable") as enable,
            patch.object(install, "execute") as install_skills,
        ):
            self.assertEqual(self.cli("setup", "--categories", "写作", "办公", "--github-cli"), 0)
            scan.assert_called_once_with(gh.get_cli, keys=("writing", "office"))
            self.assertEqual(self.cli("setup", "--categories", "dev"), 0)
            scan.assert_called_with(keys=("dev",))
            self.assertEqual(watch.preferences(), ("writing", "office"))
            self.assertFalse((watch.BASE / "xhs-window.json").exists())
            for mock in (xhs, enable, install_skills):
                mock.assert_not_called()

    def test_setup_protects_legacy_job_without_saved_categories(self):
        with patch.object(watch, "AGENTS", self.root), patch.object(gh, "scan", return_value=self.ranks):
            old = self.root / "local.codex.ui-skills-on-start.plist"
            old.write_text("original")
            self.assertEqual(self.cli("setup", "--categories", "writing"), 0)
            self.assertIsNone(watch.preferences())
            self.assertEqual(old.read_text(), "original")

    def preview(self):
        self.row["paths"].append("skills/sibling")
        self.ranks["rows"].append(dict(self.row, repo="demo/better", paths=["."], stars=100))
        with (
            patch.object(watch, "has_agent", return_value=False),
            patch.object(gh, "scan", return_value=self.ranks),
        ):
            self.assertEqual(self.cli("setup", "--categories", "writing"), 0)
        return next((watch.BASE / "runs").iterdir())

    def test_preview_selected_path_only_with_fresh_inventory_and_receipts(self):
        first = self.preview()
        args = ("once", "--install", "--from-run", first.name, "--select", "demo/write:skills/draft")
        with (
            patch.object(gh, "scan") as scan,
            patch.object(watch.catalog, "scan") as platforms,
            patch.object(watch, "collect") as xhs,
            patch.object(watch, "audit", side_effect=self.exercise()) as review,
        ):
            self.assertEqual(self.cli(*args), 0)
            selected = json.loads((self.work / "selected.json").read_text())
            self.assertEqual(
                [(e["repo"], e["paths"]) for e in selected], [("demo/write", ["skills/draft"])]
            )
            self.assertTrue((self.target / "draft/SKILL.md").is_file())
            self.assertEqual(len(json.loads((self.work / "installed.json").read_text())), 1)
            self.assertFalse((first / "installed.json").exists())
            self.assertEqual(self.cli(*args), 0)
            review.assert_called_once()
            for mock in (scan, platforms, xhs):
                mock.assert_not_called()

    def test_preview_rejects_changed_inputs_out_of_scope_and_unpaired_flags(self):
        first = self.preview()
        selected = "demo/write:skills/draft"
        args = ("once", "--install", "--from-run", first.name, "--select")
        with patch.object(install, "execute") as install_skills, patch.object(gh, "scan") as scan:
            for item in ("demo/write:skills/sibling", "other/repo:."):
                self.assertEqual(self.cli(*args, item), 2)
            self.assertEqual(self.cli(*args, selected, "--categories", "dev"), 2)
            self.assertEqual(self.cli("once", "--install", "--from-run", "..", "--select", selected), 2)
            for flags in (
                ["--from-run", first.name],
                ["--select", selected],
                [*args[2:], selected, "--with-xhs"],
            ):
                with self.assertRaises(SystemExit):
                    self.cli("once", "--install", *flags)
            (first / "github.json").write_text("{}")
            self.assertEqual(self.cli(*args, selected), 2)
            scan.assert_not_called()
            install_skills.assert_not_called()

    def test_no_implicit_auto_install(self):
        with self.assertRaises(SystemExit):
            self.cli("once", "--install")
        with self.assertRaises(ValueError):
            topics.parse(["design", "missing"])

    def test_each_interest(self):
        for key in topics.ALL:
            self.assertIn(key, topics.matches(topics.TOPICS[key][0], [key]))
            self.assertTrue(
                any(topics.TOPICS[key][1] in q for q in topics.github_queries([key], "2026-01-01"))
            )
        self.assertEqual(topics.parse(["全部"]), topics.ALL)

    def test_replay_dedup_and_filter(self):
        f = self.root / "notes"
        other = dict(
            self.note,
            url=self.note["url"].replace("b" * 24, "a" * 24),
            title="UI 技能",
            text="设计 Hallmark",
            raw={"likes": 9999, "collects": 9999},
        )
        f.write_text(json.dumps(dict(ok=True, items=[self.note, self.note, other])))
        notes = collect.collect([f], keys=["writing"])
        self.assertEqual(len(notes["notes"]), 1)
        self.assertEqual(radar.links(notes), ["blader/humanizer"])
        self.assertNotIn("not retained", str(notes))
        self.assertNotIn("hide", str(notes))

    def test_three_signals_and_author_cap(self):
        r = dict(self.row, repo="blader/humanizer", week=20)
        n = dict(mentions=["Humanizer"], author_group=1, likes=20, saves=3, excerpt="real text")
        data = dict(notes={"one": n, "two": n, "three": dict(n, author_group=2)})
        cs, _ = radar.combine(data, dict(rows=[self.row, r]), ["writing"], [])
        self.assertEqual(cs[0]["heat"], 46)
        self.assertEqual(cs[0]["score"], 85)
        self.assertEqual(cs[0]["authors"], 2)
        self.assertEqual(cs[1]["points"]["heat"], 0)
        self.assertLess(cs[1]["points"]["week"], 30)

    def test_missing_is_not_zero_history(self):
        candidates, _ = radar.combine(
            {}, dict(rows=[dict(self.row, week=None, license=None)]), ["writing"], []
        )
        self.assertIsNone(candidates[0]["week"])
        self.assertTrue(candidates[0]["skip"])
        self.assertIn(
            "缺失",
            watch.scoring.render(candidates, dict(weights={}, matched_entries=0, cross_listed=0)),
        )

    def test_source_path_not_repo_only(self):
        local = [dict(source=["DEMO/WRITE.git", "skills/draft/SKILL.md"], name="old")]
        row = dict(self.row, paths=["skills/draft", "skills/other"])
        cs, _ = radar.combine({}, dict(rows=[row]), ["writing"], local)
        self.assertEqual(cs[0]["paths"], ["skills/other"])
        self.assertEqual(cs[0]["excluded"], 1)

    def test_installed_then_skipped(self):
        self.cli("configure", "--categories", "writing")
        with (
            patch.object(gh, "scan", return_value=self.ranks),
            patch.object(watch, "collect", return_value=dict(status="OK", notes={})),
            patch.object(watch, "audit", side_effect=self.exercise()) as review,
        ):
            self.assertEqual(self.cli("once", "--install"), 0)
            self.assertTrue((self.target / "draft" / "SKILL.md").is_file())
            receipt = json.loads(next((watch.BASE / "runs").glob("*/candidates.json")).read_text())[0]
            self.assertEqual(receipt["tested"], 15)
            self.assertEqual(receipt["score"], 100)
            self.assertEqual(inventory.inventory()[0]["source"], ["demo/write", "skills/draft"])
            self.assertEqual(self.cli("once", "--install"), 0)
            self.assertEqual(review.call_count, 1)
            self.assertIn("重复", (watch.BASE / "最新报告.md").read_text())

    def test_same_blob_nested_alias(self):
        def get(path):
            if path.startswith("/search"):
                return dict(items=[dict(full_name="a/demo", stargazers_count=30)])
            if "/git/trees" in path:
                return dict(
                    tree=[
                        dict(path=name, sha="abc", type="blob")
                        for name in ("skills/writing/SKILL.md", "SKILL.md")
                    ]
                    + [dict(path="other/writing/SKILL.md", sha="def", type="blob")]
                )
            return []

        row = gh.scan(get, keys=("writing",))["rows"][0]
        self.assertEqual(row["paths"], [".", "other/writing"])
        self.assertEqual(row["mirror_count"], 1)

    def test_reject_receipt(self):
        for invalid in (
            dict(free=False),
            dict(test_ok=False),
            dict(dependencies_ok=False),
            dict(path="other"),
            dict(license="NOASSERTION"),
            dict(sha256="bad"),
            dict(repo="outside/repo"),
            dict(test=""),
            dict(commit="HEAD"),
        ):
            with self.subTest(invalid=invalid):
                work = self.root / str(len(list(self.root.iterdir())))
                work.mkdir()
                report = install.execute(
                    work, [self.entry], [], self.exercise(**invalid), None, 1, self.target
                )
                self.assertIn("跳过", report)
                self.assertFalse(self.target.exists())

    def test_alias_body_and_no_overwrite(self):
        record = self.make()
        md = self.work / "stage/draft/SKILL.md"
        allowed = {("demo/write", "skills/draft", "MIT")}
        alias = dict(inventory.inspect(md), name="other")
        with self.assertRaisesRegex(ValueError, "正文相同"):
            install.publish(md.parent, record, allowed, [alias], self.target)
        (self.target / "draft").mkdir(parents=True)
        with self.assertRaises(FileExistsError):
            install.publish(md.parent, record, allowed, [], self.target)

    def test_block_symlinks(self):
        record = self.make()
        tree = self.work / "stage/draft"
        (tree / "outside").symlink_to(self.root)
        with self.assertRaises(ValueError):
            install.publish(tree, record, {("demo/write", "skills/draft", "MIT")}, [], self.target)

    def test_locked_package_tampering(self):
        with self.assertRaises(ValueError):
            install.locked(
                dict(repo="blader/humanizer", paths=["."], license="MIT"),
                self.work,
                lambda path: dict(content="YWJj"),
            )

    def test_legacy_scheduler_is_untouched(self):
        old = self.root / "local.xhs-ui-skill-watch.plist"
        old.write_text("existing")
        with patch.object(watch, "AGENTS", self.root), patch.object(watch.sys, "platform", "darwin"):
            with self.assertRaises(SystemExit):
                watch.enable(True)
        self.assertEqual(old.read_text(), "existing")


if __name__ == "__main__":
    unittest.main()
