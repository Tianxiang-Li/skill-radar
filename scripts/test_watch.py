"""Offline checks using synthetic notes, fake directories and mocked commands."""

import datetime as dt
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import collect
import github_rank as gh
import inventory
import picks
import watch

scan_real = gh.scan


class Tests(unittest.TestCase):
    def setUp(self):
        offline = patch.object(watch.catalog, "scan", side_effect=lambda *_: watch.radar.empty_feeds())
        offline.start()
        self.addCleanup(offline.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        for stub in (
            patch.object(watch, "inventory", return_value=[]),
            patch.object(collect.xhs_status, "observer", return_value=None),
            patch.object(gh, "scan", return_value=dict(at="test", searched=0, errors=0, rows=[])),
        ):
            stub.start()
            self.addCleanup(stub.stop)

    def test_redaction_and_ranking(self):
        f = self.base / "data.json"
        items = [
            {
                "title": "UI 技能 " + str(n),
                "url": "https://www.xiaohongshu.com/explore/" + str(n) + "?hidden=example",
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
            "url": "https://www.xiaohongshu.com/explore/" + "a" * 24 + "?hidden=example",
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
            self.assertEqual(calls.call_count, 2)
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
            patch.object(watch, "collect", return_value={"status": "NEED_LOGIN"}) as scan,
            patch.object(watch, "audit") as audit,
            patch.object(watch.sp, "run"),
        ):
            watch.run(True, True, with_xhs=True)
            watch.run(True, True, with_xhs=True)
            self.assertEqual(scan.call_count, 1)
            self.assertIn("NEED_LOGIN", (self.base / "最新报告.md").read_text())
            app.return_value = "two"
            watch.run(True, True, with_xhs=True)
            self.assertEqual(scan.call_count, 1)
            self.assertIn("暂停", (self.base / "最新报告.md").read_text())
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
        found = [
            {"name": "alias", "source": ["NUTLOPE/HALLMARK.git", "skills/hallmark/SKILL.md"]},
            {"name": "grilling"},
            {"name": "other", "source": ["blader/humanizer", "SKILL.md"]},
        ]
        self.assertEqual(
            [x["name"] for x in picks.candidates(None, found)],
            ["impeccable", "diagram-design", "writing-plans"],
        )

    def test_install_selected_only(self):
        with (
            patch.object(watch, "BASE", self.base),
            patch.object(watch, "collect") as collect_notes,
            patch.object(watch, "audit", return_value="test") as audit,
        ):
            watch.run(False, False, "picks")
            audit.assert_not_called()

            def review(work):
                (work / "review.json").write_text("[]")
                return "test"

            audit.side_effect = review
            watch.run(True, False, "picks", ["hallmark", "hallmark"])
            work = audit.call_args.args[0]
            self.assertEqual(
                [x["name"] for x in json.loads((work / "selected.json").read_text())], ["hallmark"]
            )
            collect_notes.assert_not_called()

    @staticmethod
    def week(sunday, counts):
        start = dt.datetime.fromisoformat(sunday).replace(tzinfo=gh.UTC)
        return dict(week=int(start.timestamp()), days=counts, total=sum(counts))

    def test_week_crosses_year_and_skips_today(self):
        instant = dt.datetime.fromisoformat("2027-01-04T02:00:00+08:00")
        dates = gh.window(instant)
        self.assertEqual((dates[0], dates[-1]), ("2026-12-27", "2027-01-02"))
        weeks = [
            self.week("2027-01-03", [400] + [0] * 6),
            self.week("2026-12-27", [1, 2, 3, 4, 5, 6, 7]),
        ]
        self.assertEqual(gh.daily_stars(weeks, dates), [1, 2, 3, 4, 5, 6, 7])

    def test_daily_aggregation(self):
        dates = gh.window(dt.datetime(2026, 12, 28, tzinfo=gh.UTC))
        previous = self.week("2026-12-20", [999, 0, 10, 20, 30, 40, 50])
        current = self.week("2026-12-27", [60, 999, 0, 0, 0, 0, 0])
        previous["week"] -= 3600  # UTC Saturday, local Sunday.
        self.assertEqual(gh.daily_stars([previous, current], dates), [0, 10, 20, 30, 40, 50, 60])
        self.assertIsNone(gh.daily_stars([current], dates))
        with self.assertRaises(ValueError):
            gh.daily_stars([current, current], dates)

    def test_history_format(self):
        dates = gh.window(dt.datetime(2026, 12, 27, tzinfo=gh.UTC))
        zero = self.week("2026-12-20", [0] * 7)
        self.assertEqual(gh.daily_stars([zero], dates), [0] * 7)
        for broken in [
            dict(zero, total=42),
            dict(zero, days=[0] * 6),
            dict(zero, days=[-1, 1] + [0] * 5),
            dict(zero, days=[False] * 7),
            dict(zero, week="not a timestamp"),
        ]:
            with self.assertRaises(ValueError):
                gh.daily_stars([broken], dates)

    def test_two_rankings(self):
        rows = [dict(repo="a/large", stars=600, week=2), dict(repo="b/fast", stars=40, week=30)]
        report = gh.render(dict(rows=rows, at="UTC", searched=2, errors=0))
        total, recent = report.split("### 近 7 天")
        self.assertLess(total.index("a/large"), total.index("b/fast"))
        self.assertGreater(recent.index("a/large"), recent.index("b/fast"))

    def test_ranking(self):
        paths = []

        def request(path):
            paths.append(path)
            if path.startswith("/search"):
                self.assertIn("is%3Apublic", path)
                return {
                    "items": [
                        {"full_name": r, "stargazers_count": 4242} for r in ("a/b", "A/B", "c/d", "e/f")
                    ]
                    + [dict(full_name="secret/repo", private=True, stargazers_count=99)]
                }
            if "/git/trees/" in path:
                return {
                    "tree": [{"type": "blob", "path": "README.md" if "c/d" in path else "x/SKILL.md"}]
                }
            self.assertTrue(path.endswith("/stargazers/history?per_page=2"))
            if "e/f" in path:
                return []
            return [
                self.week("2026-12-27", [7, 999, 0, 0, 0, 0, 0]),
                self.week("2026-12-20", [888, 1, 2, 3, 4, 5, 6]),
            ]

        result = scan_real(request, dt.datetime(2026, 12, 28, tzinfo=gh.UTC))
        self.assertEqual(result["searched"], 3)
        self.assertEqual(len(paths), 9)
        self.assertEqual(result["rows"][0]["week"], 28)
        self.assertEqual(result["rows"][0]["daily"], list(range(1, 8)))
        self.assertIsNone(result["rows"][1]["week"])
        self.assertIn("未覆盖全部七天", gh.render(result))
        self.assertNotIn("secret", str(result))

    def test_network_retry(self):
        calls = []

        def request(path):
            calls.append(path)
            if len(calls) == 1:
                raise gh.http.client.IncompleteRead(b"")
            return {"items": []}

        with patch.object(gh.time, "sleep"):
            result = scan_real(request)
        self.assertEqual(result["errors"], 0)
        self.assertEqual(result["retries"], 1)
        self.assertEqual(calls[0], calls[1])

    def test_rate_limit_stops_requests(self):
        def limited(path):
            raise gh.urllib.error.HTTPError(path, 403, "", {"X-RateLimit-Remaining": "0"}, None)

        result = scan_real(limited)
        self.assertEqual(result["requests"], 1)
        self.assertIn("403", gh.render(result))

    def test_anonymous_gzip(self):
        import io

        response = io.BytesIO(gh.gzip.compress(b'{"items":[]}'))
        response.headers = {"Content-Encoding": "gzip"}
        with patch.object(gh.urllib.request, "urlopen", return_value=response) as send:
            self.assertEqual(gh.get("/search/repositories?q=demo"), {"items": []})
            headers = {k.lower(): v for k, v in send.call_args.args[0].header_items()}
            self.assertNotIn("authorization", headers)
            self.assertEqual(headers["x-github-api-version"], "2026-03-10")

    def test_anonymous_report_recommends_gh_without_running_it(self):
        with patch.object(watch, "BASE", self.base), patch.object(gh.subprocess, "run") as run:
            self.assertEqual(watch.run(False, False, "github"), 2)
            report = (self.base / "GitHub榜单.md").read_text()
            self.assertIn("匿名", report)
            self.assertIn("gh auth login", report)
            self.assertIn("--github-cli", report)
            gh.scan.assert_called_once_with()
            run.assert_not_called()

    def test_authenticated_report_does_not_suggest_another_login(self):
        report = gh.render(dict(at="test", mode="gh", rows=[], searched=0, errors=0))
        self.assertIn("gh api", report)
        self.assertNotIn("gh auth login", report)

    def test_review_respects_explicit_github_choice(self):
        entry = dict(repo="blader/humanizer", name="humanizer", path=".", skip="")
        for flag in (False, True):
            with self.subTest(github_cli=flag), patch.object(watch, "BASE", self.base):
                with patch.object(picks, "candidates", return_value=[entry]), patch.object(
                    picks, "preview", return_value="test"
                ), patch.object(watch.installer, "execute", return_value="ok") as execute:
                    watch.run(True, False, "picks", ["humanizer"], github_cli=flag)
                    self.assertIs(execute.call_args.args[3], watch.review_with_gh if flag else watch.audit)
                    self.assertIs(execute.call_args.args[4], gh.get_cli if flag else gh.get)

    def test_login_recommendation_is_scoped_to_github(self):
        with patch.object(watch, "BASE", self.base), patch.object(watch, "collect") as notes:
            with patch.object(watch, "audit", return_value="ok") as audit:
                watch.review_with_gh(self.base)
                prompt = audit.call_args.args[1].decode()
                self.assertIn("gh api", prompt)
                self.assertIn("GET", prompt)
                self.assertIn("公开仓库", prompt)
                self.assertIn("不访问小红书", prompt)
                notes.assert_not_called()

    def test_opt_in_cli(self):
        with patch.object(gh.subprocess, "run") as command:
            command.return_value = watch.sp.CompletedProcess([], 0, stdout=b"[]")
            self.assertEqual(gh.get_cli("/repos/a/b/stargazers/history?per_page=2"), [])
            args = command.call_args.args[0]
            self.assertEqual(args[:6], ["gh", "api", "--hostname", "github.com", "--method", "GET"])
            self.assertNotIn("--paginate", args)

    def test_github_only_fails_without_history(self):
        result = dict(at="test", searched=1, errors=1, rows=[dict(repo="a/b", week=None, stars=50)])
        with patch.object(watch, "BASE", self.base), patch.object(watch, "collect") as notes:
            gh.scan.return_value = result
            self.assertEqual(watch.run(False, False, "github", github_cli=True), 2)
            gh.scan.assert_called_once_with(gh.get_cli)
            notes.assert_not_called()
            self.assertIn("a/b", (self.base / "GitHub榜单.md").read_text())

    def test_read_only_week_appears_even_if_channel_needs_login(self):
        result = dict(
            at="test",
            searched=1,
            errors=0,
            dates=["2026-12-21", "2026-12-27"],
            rows=[dict(repo="demo/skill", week=1234, stars=7777)],
        )
        with patch.object(watch, "BASE", self.base), patch.object(watch, "audit") as audit:
            gh.scan.return_value = result
            with patch.object(watch, "collect", return_value={"status": "NEED_LOGIN"}):
                self.assertEqual(watch.run(False, False, with_xhs=True), 0)
            report = (self.base / "最新报告.md").read_text()
            for value in ("NEED_LOGIN", "1,234", "7,777", "2026-12-21", "2026-12-27"):
                self.assertIn(value, report)
            audit.assert_not_called()

    def test_history_outage_preserves_total(self):
        def request(path):
            if "/search/" in path:
                return {"items": [dict(full_name="demo/skill", stargazers_count=123)]}
            if "/git/trees/" in path:
                return {"tree": [dict(type="blob", path="SKILL.md")]}
            raise gh.urllib.error.HTTPError(path, 422, "", {}, None)

        result = scan_real(request)
        self.assertEqual(result["rows"][0]["stars"], 123)
        self.assertIsNone(result["rows"][0]["week"])
        self.assertIn("422", result["rows"][0]["history_error"])
        self.assertNotIn("0 ★", gh.render(result))

    def test_full_sample_budget(self):
        groups = iter(range(4))

        def request(path):
            if path.startswith("/search"):
                group = next(groups)
                return {
                    "items": [
                        dict(full_name=f"test/{group}-{i}", stargazers_count=10) for i in range(6)
                    ]
                }
            if "/git/trees/" in path:
                return {"tree": [dict(type="blob", path="SKILL.md")]}
            return [self.week("2026-12-20", [0] * 7)]

        result = scan_real(request, dt.datetime(2026, 12, 27, tzinfo=gh.UTC))
        self.assertEqual(result["requests"], 52)
        self.assertEqual(len(result["rows"]), 24)
        self.assertTrue(all(x["week"] == 0 for x in result["rows"]))


if __name__ == "__main__":
    unittest.main()
