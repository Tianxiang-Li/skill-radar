"""Offline workflow fixtures. No third-party scripts, credentials or network."""

import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import companions
import github_rank
import install
import picks
import plan_bundle
import purpose
import radar


def blob(data):
    return hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()


class Intent(unittest.TestCase):
    def test_distinguish_task_outputs(self):
        for name, desc, want in [
            ("writing-plans", "", "dev"),
            ("writing-plans", "Write a novel with three protagonists", "writing"),
            ("writing-skills", "", "dev"),
            ("editing", "Video editing and motion graphics", "media"),
            ("writing", "简历改写与求职建议", "career"),
            ("author", "Before touching code, plan the implementation", "dev"),
            ("copywriting", "Marketing copy", "writing"),
            ("misc", "电子表格", "office"),
            ("misc", "数据分析", "data"),
            ("misc", "界面设计", "design"),
            ("misc", "工作流自动化", "automation"),
        ]:
            with self.subTest(name=name, desc=desc):
                self.assertEqual(purpose.intent(name, desc)[0], [want])

    def test_metadata_and_multiple_paths(self):
        body = b"---\nname: writing\ndescription: >\n  Prepare an implementation plan\n  before touching code\n---\n"

        def fetch(path):
            if path.startswith("/search/"):
                return dict(items=[dict(full_name="sample/skills", stargazers_count=50)])
            if "trees" in path:
                return dict(
                    tree=[
                        dict(path="skills/writing/SKILL.md", type="blob", sha=blob(body)),
                        dict(path="skills/copywriting/SKILL.md", type="blob", sha="copy"),
                    ]
                )
            if "blobs" in path:
                return dict(encoding="base64", content=base64.b64encode(body))
            return []

        dev = github_rank.scan(fetch, keys=("dev",))["rows"][0]
        self.assertEqual(dev["paths"], ["skills/writing"])
        self.assertIn("用途", dev["entries"]["skills/writing"]["basis"])
        self.assertEqual(
            github_rank.scan(fetch, keys=("writing",))["rows"][0]["paths"], ["skills/copywriting"]
        )

    def test_scope_filter_before_ranking(self):
        paths = ["skills/copywriting", "skills/writing-plans"]
        entries = {
            p: dict(tags=[tag], blob="", aliases=[p]) for p, tag in zip(paths, ["writing", "dev"])
        }
        row = dict(
            repo="sample/use",
            stars=2,
            week=1,
            paths=paths,
            categories=["writing", "dev"],
            entries=entries,
            license="MIT",
        )
        result, _ = radar.combine({}, dict(rows=[row]), ["writing"], [])
        self.assertEqual(result[0]["paths"], ["skills/copywriting"])


class Resolution(unittest.TestCase):
    def test_order(self):
        self.assertEqual(
            companions.order("a", dict(a=["b", "c"], b=["d"], c=["d"], d=[])), ["d", "b", "c", "a"]
        )

    def test_reject_cycle_unknown_and_overflow(self):
        for graph in (
            dict(a=["b"], b=["a"]),
            dict(a=["unknown"]),
            dict(a=["../x"]),
            {"a": ["n0"], **{"n" + str(i): ["n" + str(i + 1)] for i in range(13)}},
        ):
            with self.assertRaises(ValueError):
                companions.order("a", graph)

    def test_only_required(self):
        text = "---\nrequires-skills:\n - common\n - core\n---\nOptional: sample\n**REQUIRED SUB-SKILL:** use kit:x or kit:y\n~~~\nRequired skill: example\n~~~"
        self.assertEqual(
            companions.requirements(text, "kit", {"common", "core", "y"}), ["common", "core", "y"]
        )
        for value in ("other:x", "../x", "x; echo", "https://test.invalid/x", "absent"):
            with self.assertRaises(ValueError):
                companions.requirements("---\nrequires-skills: [" + value + "]\n---\n", "kit", {"x"})

    def test_locked_graph(self):
        names = plan_bundle.NAMES
        self.assertEqual(len(set(names)), len(names))
        self.assertEqual(names[-1], "writing-plans")
        self.assertLess(names.index("subagent-driven-development"), names.index("executing-plans"))
        for n in names:
            self.assertIn("SKILL.md", plan_bundle.files_for(n))
        self.assertEqual(picks.CATEGORIES["writing-plans"], ("dev",))

    def test_tampering(self):
        with self.assertRaisesRegex(ValueError, "校验失败"):
            plan_bundle.fetch({"LICENSE"}, lambda url: dict(encoding="base64", content="eA=="))

    def test_conflicting_plugin(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ValueError, "冲突"):
                plan_bundle.inventory_state(
                    [{"name": "executing-plans", "sha256": "foreign"}], Path(folder)
                )

    def test_targeted_repair(self):
        local = [
            dict(
                name=n,
                path=".codex/skills/" + n + "/SKILL.md",
                sha256=plan_bundle.FILES[f"skills/{n}/SKILL.md"],
            )
            for n in plan_bundle.NAMES
        ]
        self.assertEqual(picks.candidates(["writing-plans"], local), [])
        self.assertTrue(picks.candidates(["writing-plans"], local[1:]))


class Bundles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.target = self.base / "target"
        self.entry = dict(repo="sample/kit", license="MIT", paths=["skills/main"], categories=["dev"])
        self.tree = []
        self.receipts = []

    def create(self, name, deps=""):
        folder = self.base / "stage" / name
        folder.mkdir()
        req = ("requires-skills: [" + deps + "]\n") if deps else ""
        raw = f"---\nname: {name}\ndescription: Implementation plan\n{req}---\nFixture {name}".encode()
        (folder / "SKILL.md").write_bytes(raw)
        (folder / "LICENSE").write_bytes(b"MIT")
        path = "skills/" + name
        self.tree.append(dict(path=path + "/SKILL.md", mode="100644", type="blob", sha=blob(raw)))
        return dict(
            repo="sample/kit",
            path=path,
            license="MIT",
            name=name,
            free=True,
            dependencies_ok=True,
            test_ok=True,
            commit="1" * 40,
            test="fixture passed",
            dependencies="none",
            sha256=hashlib.sha256(raw).hexdigest(),
        )

    def fetch(self, path):
        if "commits" in path:
            return dict(sha="1" * 40, tree={"sha": "2" * 40})
        return dict(
            sha="2" * 40,
            tree=self.tree + [dict(path="LICENSE", sha=blob(b"MIT"), type="blob", mode="100644")],
        )

    def exercise(self, change=lambda r: None):
        def reviewer(work):
            root = self.create("main", "helper, leaf")
            root["companions"] = [self.create("helper", "leaf"), self.create("leaf")]
            change(root)
            (work / "review.json").write_text(json.dumps([root]))
            return "sample"

        return install.execute(
            self.base, [self.entry], [], reviewer, self.fetch, 1, self.target, self.receipts
        )

    def test_shared_transitive_dependency(self):
        self.exercise()
        self.assertEqual([x["name"] for x in self.receipts], ["main"])
        saved = json.loads((self.base / "installed.json").read_text())
        self.assertEqual([r["name"] for r in saved], ["leaf", "helper", "main"])
        self.assertTrue((self.target / "leaf/.skill-radar.json").is_file())

    def test_paid(self):
        self.assertIn("跳过", self.exercise(lambda x: x["companions"][1].update(free=False)))
        self.assertFalse(self.target.exists())

    def test_other_commit(self):
        self.assertIn("跳过", self.exercise(lambda x: x["companions"][0].update(commit="5" * 40)))
        self.assertFalse(self.target.exists())

    def test_missing(self):
        self.assertIn("跳过", self.exercise(lambda x: x["companions"].pop()))
        self.assertFalse(self.target.exists())

    def test_unrequested(self):
        self.assertIn("跳过", self.exercise(lambda x: x["companions"].append(self.create("extra"))))
        self.assertFalse(self.target.exists())

    def test_unverified_source(self):
        self.assertIn("跳过", self.exercise(lambda x: self.tree[1].update(sha="f" * 40)))
        self.assertFalse(self.target.exists())

    def test_not_installed_after_failed_test(self):
        self.assertIn("跳过", self.exercise(lambda r: r["companions"][0].update(test_ok=False)))
        self.assertFalse(self.target.exists())

    def test_no_partial_on_conflict(self):
        self.target.mkdir()
        existing = self.target / "main"
        existing.mkdir()
        (existing / "note").write_text("untouched")
        self.assertIn("跳过", self.exercise())
        self.assertEqual(list(self.target.iterdir()), [existing])
        self.assertEqual((existing / "note").read_text(), "untouched")
        self.assertEqual(self.receipts, [])

    def test_post_check_rollback(self):
        stage = self.base / "stage"
        stage.mkdir()
        local = []

        def fail(dest):
            self.assertTrue((dest / "root/SKILL.md").is_file())
            raise ValueError("synthetic")

        with self.assertRaisesRegex(ValueError, "synthetic"):
            install.transaction(
                [self.create("helper"), self.create("root")], stage, local, self.target, fail
            )
        self.assertFalse(list(self.target.iterdir()))
        self.assertFalse(local)


class Aliases(unittest.TestCase):
    def test_alias_is_not_a_second_install(self):
        text = '---\nname: grill-me\n---\nCall the Skill tool with "grilling".\n'
        names = {"a": ["skills/grill-me"], "b": ["skills/grilling"]}
        purpose.redirects(names, {"a": len(text)}, lambda k: text, ["dev"])
        self.assertEqual(names, {"b": ["skills/grilling", "skills/grill-me"]})
        r = dict(
            repo="test/skills",
            paths=["skills/grilling"],
            categories=["dev"],
            stars=3,
            week=1,
            license="MIT",
            entries={"skills/grilling": dict(blob="", aliases=names["b"])},
        )
        c, _ = radar.combine({}, dict(rows=[r]), ["dev"], [dict(name="grill-me")])
        self.assertIn("重复", c[0]["skip"])

    def test_no_cross_folder_redirect(self):
        body = '---\nname: grill-me\n---\nCall the Skill tool with "grilling".\n'
        names = {"a": ["kit/grill-me"], "b": ["other/grilling"]}
        purpose.redirects(names, {"a": len(body)}, lambda k: body, ["dev"])
        self.assertEqual(len(names), 2)
        self.assertIsNone(purpose.forward(body + "Also fetch a URL."))

    def test_bad_redirect_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            stage = Path(temp)
            name = "grill-me"
            folder = stage / name
            folder.mkdir()
            md = '---\nname: grill-me\ndescription: Ask\n---\nCall the Skill tool with "grilling".'
            (folder / "SKILL.md").write_text(md)
            (folder / "LICENSE").write_text("MIT")
            r = dict(
                name=name,
                path="skills/grill-me",
                repo="test/kit",
                commit="2" * 40,
                license="MIT",
                free=True,
                dependencies_ok=True,
                test_ok=True,
                dependencies="none",
                test="ok",
                sha256=hashlib.sha256(md.encode()).hexdigest(),
            )
            with self.assertRaisesRegex(ValueError, "转调"):
                install.reviewed(r, {}, stage, stage, None)
