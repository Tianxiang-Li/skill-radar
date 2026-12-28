"""Registry, scoring and publication invariants. All transports are synthetic."""

import hashlib
import json
import tempfile
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import patch

import catalog
import github_rank
import radar
import scoring


class CatalogTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.feeds = radar.empty_feeds()
        self.entry = b"---\nname: write\n---\nReview an example."
        self.sha = hashlib.sha1(
            b"blob " + str(len(self.entry)).encode() + b"\0" + self.entry
        ).hexdigest()
        self.row = dict(
            repo="Test/Book",
            stars=120,
            week=8,
            age=0,
            paths=["skills/write"],
            categories=["writing"],
            license="MIT",
            entries={"skills/write": dict(blob=self.sha, aliases=["skills/write", ".agents/write"])},
        )
        self.sh = dict(
            repo="test/book",
            name="write",
            installs=200,
            change=14,
            url="https://www.skills.sh/test/book/write",
        )
        self.mp = dict(
            repo="test/book",
            name="write",
            path=".agents/write",
            url="https://github.com/test/book/tree/main/.agents/write",
        )
        self.ch = dict(
            name="write",
            owner="example",
            count=600,
            version="1.0",
            url="https://clawhub.ai/example/skills/write",
        )

    def rank(self, *rows, local=()):
        return radar.combine({}, dict(rows=list(rows) or [self.row]), ["writing"], local, self.feeds)[0]

    def test_public_anchor(self):
        html = b'<a href="/test/book/write"><b>4</b><h3>write</h3><p>Test/Book</p><svg aria-label="Weekly installs: 1,000, 1,010, 8"></svg><span>1.4K</span></a>'
        row = catalog.skills_sh(html)[0]
        self.assertEqual((row["rank"], row["installs"], row["change"]), (4, 1400, 10))
        with self.assertRaises(ValueError):
            catalog.skills_sh(b"<p>maintenance</p>")

    def test_reject_foreign_links(self):
        for url in [
            "https://github.com.evil.invalid/me/code",
            "http://github.com/me/code",
            "https://github.com/n/r/tree/main/../extra",
            "https://github.com/foo/bar?ref=example",
            "https://github.com/a/b/tree/main/%2e%2e",
        ]:
            self.assertIsNone(catalog.identity(url))
        self.assertEqual(catalog.identity("https://github.com/Me/Book.git/tree/main"), ("me/book", "."))

    def test_clawhub_trust_and_window(self):
        item = dict(
            source="clawhub",
            slug="write",
            publisher=dict(handle="example"),
            metrics=dict(trending24hDownloads=55),
        )
        data = dict(
            windowHours=24,
            items=[
                item,
                dict(item, trust=dict(visibility="hidden")),
                dict(item, trust=dict(clawHubVerdict="malicious")),
                dict(item, source="other"),
            ],
        )
        rows = catalog.claw(json.dumps(data), True)
        self.assertEqual([x["count"] for x in rows], [55])
        with self.assertRaises(ValueError):
            catalog.claw(json.dumps(dict(data, windowHours=48)), True)

    def test_only_verified_identity_contributes(self):
        self.feeds.update(downloads=[self.ch], trending=[self.ch], sh=[self.sh], mp=[self.mp, self.mp])
        c = self.rank()[0]
        self.assertEqual(set(c["sources"]), {"mp", "sh"})
        self.assertIsNone(c["downloads"])
        self.assertEqual(self.feeds["cross_listed"], 1)
        self.assertEqual(self.feeds["weights"]["downloads"], 0)
        self.assertNotIn("mp", c["points"])
        self.assertAlmostEqual(sum(self.feeds["weights"].values()), 85, 3)

    def test_each_dimension_once(self):
        self.feeds.update(
            downloads=[self.ch], trending=[dict(self.ch, count=8)], sh=[self.sh, self.sh], mp=[self.mp]
        )
        with patch.object(catalog, "read", return_value=self.entry):
            catalog.fingerprints(self.base, self.feeds, dict(rows=[self.row]))
        c = self.rank()[0]
        self.assertEqual(c["points"], scoring.WEIGHTS)
        self.assertEqual(c["score"], 85)
        self.assertIsNone(c["tested"])
        self.assertEqual(c["paths"], ["skills/write"])
        scoring.receipts([c], [])
        self.assertIsNone(c["tested"])
        receipt = dict(repo=c["repo"], path="skills/write", name="write", test="offline smoke")
        (self.base / "installed.json").write_text(json.dumps([receipt]))
        scoring.receipts([c], [receipt])
        self.assertEqual((c["tested"], c["score"]), (15, 100))

    def test_cross_repo_duplicate(self):
        cs = self.rank(self.row, dict(self.row, repo="other/copy", stars=10))
        self.assertFalse(cs[0]["skip"])
        self.assertIn("跨仓库", cs[1]["skip"])

    def test_no_transfer_to_sibling(self):
        first = self.row["entries"]["skills/write"]
        self.row.update(
            paths=["skills/write", "other"],
            entries={"skills/write": first, "other": dict(blob="e" * 40, aliases=["other"])},
        )
        self.feeds["sh"] = [self.sh]
        c = self.rank(local=[dict(name="write")])[0]
        self.assertEqual(c["paths"], ["other"])
        self.assertEqual(c["sources"], {})

    def test_same_name_ambiguous(self):
        self.row["paths"].append("else/write")
        self.row["entries"]["else/write"] = dict(blob="e" * 40, aliases=["else/write"])
        self.feeds.update(sh=[self.sh])
        self.assertEqual(self.rank()[0]["sources"], {})

    def test_multi_issuer(self):
        self.feeds.update(
            downloads=[dict(self.ch, blob=self.sha)], trending=[dict(self.ch, owner="someone")]
        )
        c = self.rank()[0]
        self.assertEqual(c["downloads"], 600)
        self.assertIsNone(c["trend"])

    def test_fallback_and_missing_week(self):
        self.assertIn("七天", self.rank(dict(self.row, week=None))[0]["skip"])
        with patch.object(catalog, "read", side_effect=TimeoutError):
            feeds = catalog.scan(self.base, ["writing"])
        self.assertEqual(len(feeds["requests"]), 4)
        self.assertFalse(feeds["linked"])

    def test_cache_and_429(self):
        url = "https://www.skills.sh/"
        cache = catalog.Cache(self.base)
        with patch.object(catalog, "read", return_value=b"secret") as wire:
            for _ in range(2):
                self.assertEqual(cache.query("example", url, lambda _: ["public"]), ["public"])
            wire.assert_called_once()
        self.assertNotIn("secret", next(self.base.glob("*.json")).read_text())
        err = urllib.error.HTTPError(url, 429, "busy", {"Retry-After": "72000"}, None)
        with patch.object(catalog, "read", side_effect=err) as wire:
            for i in range(2):
                self.assertFalse(catalog.Cache(self.base).query("example", url + str(i), lambda _: []))
            wire.assert_called_once()

    def test_github_metadata(self):
        def mock(path):
            if path.startswith("/search/"):
                return dict(
                    items=[
                        dict(
                            full_name="test/book", stargazers_count=34, pushed_at="2026-01-01T12:00:00Z"
                        )
                    ]
                )
            if "trees" in path:
                return dict(tree=[dict(type="blob", path="writing/SKILL.md", sha=self.sha)])
            return []

        import datetime as dt

        row = github_rank.scan(
            mock, now=dt.datetime(2026, 1, 4, 12, tzinfo=dt.timezone.utc), keys=("writing",)
        )["rows"][0]
        self.assertEqual(row["age"], 3)
        self.assertEqual(row["entries"]["writing"]["blob"], self.sha)

    def test_catalog_does_not_override_github(self):
        self.feeds["mp"] = [dict(self.mp, stars=999999, license="MIT")]
        c = self.rank(dict(self.row, license=None))[0]
        self.assertIn("许可", c["skip"])
        self.assertEqual(c["stars"], 120)
