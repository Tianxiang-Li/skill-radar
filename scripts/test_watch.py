"""Offline checks using synthetic notes, fake directories and mocked commands."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import collect
import inventory
import watch


class Tests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)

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


if __name__ == "__main__":
    unittest.main()
