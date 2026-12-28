"""Offline checks using synthetic notes, fake directories and mocked commands."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import collect
import inventory
import watch
import github_rank as gh
import picks
import datetime as dt


scan_real = gh.scan


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for stub in (patch.object(watch, "inventory", return_value=[]),
                     patch.object(gh, "scan", return_value=dict(at="test", searched=0, errors=0, rows=[]))):
            stub.start()
            self.addCleanup(stub.stop)

    def test_redaction_and_ranking(self):
        f = self.base / "data.json"
        items = [
            {
                "title": "UI 技能 " + str(n),
                "url": "https://www.xiaohongshu.com/explore/"
                + str(n)
                + "?hidden=example",
                "text": "demo-tool https://github.com/demo/tool?hidden=example xsec_token=example",
                "raw": {"likes": n, "collects": "1.2万"},
            }
            for n in (1, 2)
        ]
        f.write_text(json.dumps({"ok": True, "items": items}))
        data = collect.collect([f])
        self.assertEqual(data["status"], "OK")
        self.assertNotIn("example", json.dumps(data))
        first = next(iter(data["notes"].values()))
        self.assertEqual((first["likes"], first["saves"]), (2, 12000))
        self.assertIn("github.com/demo/tool", first["mentions"])

    def test_live_shape_and_dedup(self):
        note = {
            "url": "https://www.xiaohongshu.com/explore/"
            + "a" * 24
            + "?hidden=example",
            "title": "UI Skill",
            "author": "example",
        }

        def reply(command, **kwargs):
            payload = (
                note
                if command[2] == "search"
                else {"text": "UI demo-tool", "raw": {"likes": 13, "collects": 32}}
            )
            return watch.sp.CompletedProcess(
                command, 0, stdout=json.dumps({"ok": True, "items": [payload]})
            )

        with (
            patch.object(collect.subprocess, "run", side_effect=reply) as calls,
            patch.object(collect.time, "sleep"),
        ):
            data = collect.collect()
            self.assertEqual(calls.call_count, 5)
            self.assertEqual(len(data["notes"]), 1)
            self.assertNotIn("example", json.dumps(data))
            self.assertEqual(next(iter(data["notes"].values()))["saves"], 32)

    def test_channel_error_stops(self):
        with patch.object(collect.subprocess, "run") as cmd:
            cmd.return_value.stdout = b'{"ok":false,"error":{"code":"RATE_LIMITED"}}'
            self.assertEqual(collect.collect()["status"], "RATE_LIMITED")
            cmd.assert_called_once()

    def test_alias(self):
        for name in ["one", "two"]:
            p = self.base / ".codex/skills" / name
            p.mkdir(parents=True)
            (p / "SKILL.md").write_text("---\nname: " + name + "\n---\nSame body")
        with patch.object(inventory, "h", self.base):
            a, b = inventory.inventory()
            self.assertEqual(a["body"], b["body"])
            self.assertNotEqual(a["sha256"], b["sha256"])

    def test_once_per_start(self):
        with (
            patch.object(watch, "BASE", self.base),
            patch.object(watch, "session", return_value="one") as app,
            patch.object(watch, "ready", return_value=True),
            patch.object(
                watch, "collect", return_value={"status": "NEED_LOGIN"}
            ) as scan,
            patch.object(watch, "audit") as audit,
            patch.object(watch.sp, "run"),
        ):
            watch.run(True, True)
            watch.run(True, True)
            self.assertEqual(scan.call_count, 1)
            self.assertIn("NEED_LOGIN", (self.base / "最新报告.md").read_text())
            app.return_value = "two"
            watch.run(True, True)
            self.assertEqual(scan.call_count, 2)
            audit.assert_not_called()

    def test_default_read_only(self):
        with (
            patch.object(watch, "BASE", self.base),
            patch.object(watch, "collect", return_value={"status": "OK", "notes": {}}),
            patch.object(watch, "audit") as audit,
        ):
            self.assertEqual(watch.run(False, False), 0)
            audit.assert_not_called()


    def test_curated(self):
        found = [{"name": "alias", "source": ["NUTLOPE/HALLMARK.git", "skills/hallmark/SKILL.md"]},
                 {"name": "grilling"}, {"name": "other", "source": ["blader/humanizer", "SKILL.md"]}]
        self.assertEqual([x["name"] for x in picks.candidates(None, found)], ["impeccable", "diagram-design"])

    def test_install_selected_only(self):
        with patch.object(watch, "BASE", self.base), patch.object(watch, "collect") as collect_notes, patch.object(watch, "audit", return_value="test") as audit:
            watch.run(False, False, "picks")
            audit.assert_not_called()
            watch.run(True, False, "picks", ["humanizer", "humanizer"])
            work, prompt = audit.call_args.args
            self.assertEqual([x["name"] for x in json.loads((work / "selected.json").read_text())], ["humanizer"])
            self.assertIn(b"selected.json", prompt)
            collect_notes.assert_not_called()

    def test_week(self):
        old = {"starred_at": "2026-01-01T00:00:00Z"}
        recent = {"starred_at": "2026-01-14T00:00:00Z"}
        cutoff = dt.datetime(2026, 1, 10, tzinfo=gh.UTC)
        def request(path):
            n = int(path.split("=")[-1])
            rows = [old]*100 if n < 3 else [old]*27+[recent]*73 if n == 3 else [recent]*(8 if n == 9 else 100)
            return rows, '<https://api.github.com/x?per_page=100&page=9>; rel="last"'
        self.assertEqual(gh.weekly("a/b", cutoff, request), 581)
        self.assertIsNone(gh.weekly("a/b", cutoff, lambda p: ([old], '<x>; rel="next"')))
        self.assertEqual(gh.weekly("a/b", cutoff, lambda p: ([old, recent], "")), 1)

    def test_truncated_stars(self):
        now = dt.datetime.now(gh.UTC)
        response = [{"starred_at": now.isoformat()}]
        self.assertIsNone(gh.weekly("a/b", now, lambda p: (response, ""), 80000))

    def test_two_rankings(self):
        rows = [dict(repo="a/large", stars=600, week=2), dict(repo="b/fast", stars=40, week=30)]
        report = gh.render(dict(rows=rows, at="UTC", searched=2, errors=0))
        total, recent = report.split("### 近 7 天")
        self.assertLess(total.index("a/large"), total.index("b/fast"))
        self.assertGreater(recent.index("a/large"), recent.index("b/fast"))

    def test_ranking(self):
        def request(path):
            if path.startswith("/search"):
                return {"items": [{"full_name": r, "stargazers_count": 2} for r in ("a/b", "A/B", "c/d")]}, ""
            if "/git/trees/" in path:
                return {"tree": [{"type":"blob", "path":"SKILL.md" if "a/b" in path else "README.md"}]}, ""
            raise TimeoutError()
        result = scan_real(request)
        self.assertEqual(result["rows"], [dict(repo="a/b", stars=2, week=None)])
        self.assertIn("暂无可核实数据", gh.render(result))


if __name__ == "__main__":
    unittest.main()
