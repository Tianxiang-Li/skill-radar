"""Offline checks only. No account, browser, external service or launchd access."""

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
from urllib.parse import quote

import collect
import github_rank
import radar
import watch
import xhs_observe
import xhs_policy
import xhs_status


def failure(code, message=""):
    return {"ok": False, "error": {"code": code, "message": message}}


def reply(data):
    return Mock(stdout=json.dumps(data).encode())


class Fallback(unittest.TestCase):
    def setUp(self):
        offline = patch.object(watch.catalog, "scan", side_effect=lambda *_: watch.radar.empty_feeds())
        offline.start()
        self.addCleanup(offline.stop)
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.row = dict(
            repo="demo/writing",
            stars=123,
            week=4,
            categories=["writing"],
            paths=["skills/prose"],
            license="MIT",
        )
        self.ranks = dict(at="test", rows=[self.row], errors=0, searched=1)
        self.opts = ("writing", "dev")
        for key, stub in {
            "base_patch": patch.object(watch, "BASE", self.base),
            "inventory": patch.object(watch, "inventory", return_value=[]),
            "observer": patch.object(xhs_status, "observer", return_value=None),
            "cmd": patch.object(
                collect.subprocess, "run", side_effect=AssertionError("unexpected command")
            ),
            "sleep": patch.object(collect.time, "sleep"),
            "gh": patch.object(github_rank, "scan", return_value=self.ranks),
            "execute": patch.object(watch.installer, "execute", return_value="offline audit"),
        }.items():
            setattr(self, key, stub.start())
            self.addCleanup(stub.stop)

    def cli(self, *args):
        with patch.object(sys, "argv", ["watch.py", *args]):
            return watch.main()

    def test_default_never_uses_account_or_cache(self):
        (self.base / "xhs-window.json").write_text("broken")
        self.assertEqual(self.cli("once", "--categories", "writing", "--install"), 0)
        self.observer.assert_not_called()
        self.cmd.assert_not_called()
        self.execute.assert_called_once()
        self.assertIn("OFF", (self.base / "最新报告.md").read_text())

    def test_explicit_signals(self):
        for response, expected in [
            (failure("NEED_LOGIN"), "NEED_LOGIN"),
            (failure("UPSTREAM_BROKEN", "当前网络存在风险"), "NETWORK_RESTRICTED"),
            (failure("NEED_LOGIN", "?error_code=300012&secret=hide"), "NETWORK_RESTRICTED"),
            (failure("AUTH_REQUIRED"), "NEED_LOGIN"),
            (failure("RATE_LIMITED"), "RATE_LIMITED"),
            (failure("NO_RESULTS"), "NO_RESULTS"),
            (failure("UPSTREAM_BROKEN", "未找到相关笔记"), "NO_RESULTS"),
            (failure("UPSTREAM_BROKEN", "OpenCLI finished but returned no notes"), "UNKNOWN_EMPTY"),
            (failure("UPSTREAM_BROKEN"), "UPSTREAM_BROKEN"),
            ({"ok": True, "items": []}, "UNKNOWN_EMPTY"),
            ({"ok": True, "items": [{"title": "安全限制 登录过期"}]}, "OK"),
            ({"ok": False, "error": {"hint": "登录后查看搜索结果"}}, "CHANNEL_ERROR"),
            (None, "CHANNEL_ERROR"),
        ]:
            with self.subTest(expected=expected):
                self.assertEqual(xhs_status.classify(response), expected)
        self.assertEqual(xhs_status.classify(failure("NO_RESULTS"), detail=True), "CHANNEL_ERROR")

    def test_generic_failure_with_page_evidence(self):
        msg = failure("UPSTREAM_BROKEN", "OpenCLI finished but returned no notes")
        for evidence in ("NETWORK_RESTRICTED", "NEED_LOGIN", "NO_RESULTS"):
            self.assertEqual(xhs_status.classify(msg, evidence), evidence)

    def test_current_keyword_only(self):
        keyword = "UI 设计 AI Skills"
        search = "https://www.xiaohongshu.com/search_result?keyword=" + quote(keyword)
        target = dict(
            id="x", type="page", url=search, webSocketDebuggerUrl="ws://127.0.0.1:1234/devtools/page/x"
        )
        cdp = Mock(CDP_URL="http://127.0.0.1:1234")
        cdp.call.return_value = {"result": {"value": "NO_RESULTS"}}
        redirect = (
            "https://www.xiaohongshu.com/website-login/error?error_code=300012&redirectPath="
            + quote(search, safe="")
        )
        for url in (search.replace("www.", "fake."), search + "1", redirect + "1", "about:blank"):
            self.assertFalse(xhs_observe.inspect_page(dict(target, url=url), keyword, cdp))
        self.assertEqual(
            xhs_observe.inspect_page(dict(target, url=redirect), keyword, cdp), "NETWORK_RESTRICTED"
        )
        cdp.call.assert_not_called()
        self.assertEqual(xhs_observe.inspect_page(target, keyword, cdp), "NO_RESULTS")
        self.assertEqual(cdp.call.call_args.kwargs, {"target_id": "x"})

    def test_downgrade_for_each_reason(self):
        self.cmd.side_effect = None
        for code in (
            "NEED_LOGIN",
            "NO_RESULTS",
            "PLATFORM_BLOCKED",
            "RATE_LIMITED",
            "300012",
            "UPSTREAM_BROKEN",
        ):
            with self.subTest(code=code), patch.object(watch, "BASE", self.base / code):
                self.cmd.return_value = reply(failure(code, "private-message"))
                self.assertEqual(
                    self.cli("once", "--categories", "writing", "--with-xhs", "--install"), 0
                )
                self.execute.assert_called_once()
                entries = self.execute.call_args.args[1]
                self.assertEqual(entries[0]["preview"], 85)
                self.assertNotIn("heat", entries[0]["points"])
                report = (watch.BASE / "最新报告.md").read_text()
                self.assertIn("NETWORK_RESTRICTED" if code == "300012" else code, report)
                self.assertIn("GitHub 双榜", report)
                self.assertNotIn(
                    "private-message", report + (watch.BASE / "xhs-window.json").read_text()
                )
                self.execute.reset_mock()

    def test_usable_fallback_still_requires_authorization(self):
        self.cmd.side_effect = FileNotFoundError()
        self.assertEqual(self.cli("once", "--categories", "writing", "--with-xhs"), 0)
        self.assertIn("NEED_SETUP", (self.base / "最新报告.md").read_text())
        self.execute.assert_not_called()

    def test_partial_results_discarded_on_limit(self):
        items = [
            dict(title="writing skill", url="https://www.xiaohongshu.com/explore/" + n * 24)
            for n in "abc"
        ]
        self.cmd.side_effect = [
            reply(dict(ok=True, items=items)),
            reply(dict(ok=True, items=[dict(text="Humanizer", raw=dict(likes=5, collects=10))])),
            reply(failure("RATE_LIMITED")),
        ]
        self.assertEqual(self.cli("once", "--categories", "writing", "--with-xhs", "--install"), 0)
        self.assertEqual(self.cmd.call_count, 3)
        data = json.loads((self.base / "xhs-window.json").read_text())["result"]
        self.assertEqual((data["status"], data["notes"]), ("RATE_LIMITED", {}))
        self.gh.assert_called_once_with(keys=("writing",))
        self.execute.assert_called_once()

    def test_no_usable_github(self):
        self.ranks["rows"][0]["week"] = None
        self.assertEqual(self.cli("once", "--categories", "writing", "--install"), 2)
        self.ranks.update(rows=[], errors=1)
        self.assertEqual(self.cli("once", "--categories", "writing", "--install"), 2)
        self.execute.assert_not_called()

    def test_fallback_admission(self):
        rows = [
            self.row,
            dict(self.row, repo="demo/no-license", license=None),
            dict(self.row, repo="demo/missing", week=None),
            dict(self.row, repo="demo/dup", paths=["duplicate"]),
        ]
        self.ranks.update(rows=rows)
        self.inventory.return_value = [dict(name="duplicate")]
        self.cli("once", "--categories", "writing", "--install")
        self.assertEqual([r["repo"] for r in self.execute.call_args.args[1]], ["demo/writing"])

    def test_cache_categories_and_rotation(self):
        success = dict(status="OK", notes={"test": {"heat": 1}})
        fetch = Mock(return_value=success)

        def sample(keys=self.opts):
            return xhs_policy.get(self.base, keys, True, False, fetch)

        with patch.object(xhs_policy.time, "time", return_value=100000) as clock:
            self.assertEqual(sample()["source"], "sample")
            self.assertEqual(sample()["source"], "cache")
            self.assertEqual(sample(("office",))["status"], "COOLDOWN")
            self.assertEqual(fetch.call_count, 1)
            clock.return_value += xhs_policy.DAY + 1
            sample()
            self.assertEqual(fetch.call_args.kwargs["index"], 1)

    def test_limit_sticky_across_startups(self):
        fetch = Mock(return_value=dict(status="NETWORK_RESTRICTED"))

        def sample(auto):
            return xhs_policy.get(self.base, self.opts, True, auto, fetch)

        with patch.object(xhs_policy.time, "time", return_value=100000) as clock:
            sample(True)
            clock.return_value += 2 * xhs_policy.DAY
            self.assertEqual(sample(False)["source"], "paused")
            clock.return_value += 2 * xhs_policy.DAY
            self.assertEqual(sample(True)["source"], "manual")
            self.assertEqual(fetch.call_count, 1)
            self.assertEqual(sample(False)["source"], "sample")

    def test_interruption_and_corrupt_state(self):
        fetch = Mock(side_effect=KeyboardInterrupt)
        with self.assertRaises(KeyboardInterrupt):
            xhs_policy.get(self.base, self.opts, True, False, fetch)
        self.assertEqual(
            xhs_policy.get(self.base, self.opts, True, False, fetch)["status"], "INTERRUPTED"
        )
        fetch.assert_called_once()
        (self.base / "xhs-window.json").write_text("invalid")
        self.assertEqual(self.cli("once", "--categories", "writing", "--with-xhs", "--install"), 0)
        self.cmd.assert_not_called()
        self.execute.assert_called_once()
        self.assertIn("STATE_ERROR", (self.base / "最新报告.md").read_text())

    def test_no_heat_when_no_usable_signal(self):
        cs, _ = radar.combine(
            {"notes": {"n": {"excerpt": "", "likes": 7, "saves": 3}}}, self.ranks, self.opts, []
        )
        self.assertNotIn("heat", cs[0]["points"])
        self.assertGreater(cs[0]["points"]["week"], cs[0]["points"]["stars"])

    def test_combined_sample_to_real_scoring(self):
        row = dict(self.row, repo="blader/humanizer", paths=["."])
        self.ranks["rows"] = [row]
        item = dict(
            title="AI 写作 skill",
            text="使用 Humanizer",
            author="private-author",
            url="https://www.xiaohongshu.com/explore/" + "a" * 24 + "?hidden=private-query",
            raw=dict(likes=21, collects=13),
        )
        self.cmd.side_effect = [reply(dict(ok=True, items=[item, item]))]
        for _ in range(2):
            self.assertEqual(self.cli("once", "--categories", "writing", "--with-xhs", "--install"), 0)
        self.assertEqual(self.cmd.call_count, 1)
        self.assertEqual(self.execute.call_count, 2)
        entry = self.execute.call_args.args[1][0]
        self.assertEqual(entry["heat"], 34)
        self.assertGreater(entry["points"]["heat"], 0)
        self.assertEqual(entry["preview"], 85)
        self.assertIn("缓存", (self.base / "最新报告.md").read_text())
        self.assertNotIn("private-", (self.base / "xhs-window.json").read_text())

    def test_recovery_after_cooldown(self):
        self.cmd.side_effect = [reply(failure("NEED_LOGIN")), reply(failure("NO_RESULTS"))]
        with patch.object(xhs_policy.time, "time", return_value=100000) as clock:
            for _ in range(2):
                self.cli("once", "--categories", "writing", "--with-xhs")
            clock.return_value += 2 * xhs_policy.DAY
            self.cli("once", "--categories", "writing", "--with-xhs")
            self.assertEqual(self.cmd.call_count, 2)
            report = (self.base / "最新报告.md").read_text()
            self.assertIn("NO_RESULTS", report)
            self.assertIn("返回 0 条", report)
            self.assertNotIn("NEED_LOGIN", report)

    def test_schedule_flags_are_independent(self):
        import plistlib

        for enabled in [False, True]:
            folder = self.base / str(enabled)
            plist = folder / "test.plist"
            with (
                patch.object(watch, "AGENTS", folder),
                patch.object(watch, "PLIST", plist),
                patch.object(watch.sys, "platform", "darwin"),
                patch.object(watch, "session", return_value=None),
                patch.object(watch, "ready", return_value=True),
            ):
                self.cmd.side_effect = None
                watch.enable(not enabled, with_xhs=enabled)
                flags = plistlib.loads(plist.read_bytes())["ProgramArguments"]
                self.assertEqual("--with-xhs" in flags, enabled)
                self.assertEqual("--install" in flags, not enabled)
                self.cmd.assert_called_with(["launchctl", "bootstrap", watch.DOMAIN, plist], check=True)
