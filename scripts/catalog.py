"""Small, anonymous public samples. Keep normalized facts only, never run registry code."""

import datetime as dt
import hashlib
import html.parser
import json
import os
import re
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request

import purpose
import topics

CLAWHUB = "https://clawhub.ai/api/v1/"
TTL = 6 * 3600
LABEL = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}")
REPO = re.compile(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_-][a-zA-Z0-9_.-]{0,119}")
HOSTS = {"clawhub.ai", "skillsmp.com", "www.skills.sh", "skills.sh"}


def natural(value):
    return value if type(value) is int and 0 <= value < 10**14 else None


def identity(raw):
    """Only recognize literal github.com repository and tree paths."""
    if not isinstance(raw, str):
        return None
    match = re.fullmatch(
        r"https://github\.com/([^/]+/[^/]+)(?:/tree/[\w.-]+(?:/([^?#]+))?)?/?", raw.rstrip("/")
    )
    if not match:
        return None
    repo, path = match[1].lower().removesuffix(".git"), (match[2] or ".").removesuffix("/SKILL.md")
    if not REPO.fullmatch(repo) or len(path) > 512:
        return None
    if path != "." and any(not re.fullmatch(r"\.?[\w-][\w.-]*", x) for x in path.split("/")):
        return None
    return repo, path


def read(url):
    class SameSite(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, req, fp, code, msg, headers, newurl):
            u = urllib.parse.urlsplit(newurl)
            if u.scheme != "https" or u.netloc not in HOSTS:
                raise ValueError("external redirect")
            return super().redirect_request(req, fp, code, msg, headers, newurl)

    opener = urllib.request.build_opener(SameSite)
    req = urllib.request.Request(url, headers={"User-Agent": "skill-radar/2 (public catalog reader)"})
    with opener.open(req, timeout=12) as r:
        raw = r.read(4 * 1024 * 1024 + 1)
    if len(raw) > 4 * 1024 * 1024:
        raise ValueError("response too large")
    return raw


class Cache:
    """Per endpoint cache plus a shared host backoff on HTTP 429."""

    def __init__(self, folder):
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)
        self.records = []
        self.paused = set()

    def query(self, label, url, parser):
        host = urllib.parse.urlsplit(url).hostname
        now = int(time.time())
        path = self.folder / (hashlib.sha256(url.encode()).hexdigest() + ".json")
        pause = self.folder / (host + ".until")
        log = {"source": label, "at": now}
        self.records.append(log)
        try:
            if path.is_file():
                old = json.loads(path.read_text())
                if 0 <= now - old["at"] < old["ttl"]:
                    log.update(at=old["at"], state="缓存", count=len(old["rows"]))
                    return old["rows"]
        except (OSError, ValueError, TypeError, KeyError):
            pass
        try:
            if host in self.paused or (pause.is_file() and int(pause.read_text()) > now):
                log.update(state="限流暂停", count=0)
                return []
            rows = parser(read(url))
            if not isinstance(rows, list):
                raise ValueError("invalid list")
            log.update(state="实时" if rows else "无匹配记录", count=len(rows))
            with tempfile.NamedTemporaryFile(dir=self.folder, mode="w", delete=False) as f:
                json.dump(dict(at=now, ttl=TTL, rows=rows), f)
            os.replace(f.name, path)
            return rows
        except urllib.error.HTTPError as e:
            log.update(state=f"HTTP {e.code}", count=0)
            if e.code == 429:
                self.paused.add(host)
                retry = (e.headers or {}).get("Retry-After", "")
                seconds = int(retry) if retry.isdigit() and len(retry) < 10 else 86400
                pause.write_text(str(now + max(TTL, seconds)))
        except Exception as exc:
            # A single registry/schema failure cannot suppress the other rankings.
            log.update(state="未取得数据 " + type(exc).__name__, count=0)
        return []


class Board(html.parser.HTMLParser):
    """Read only the public leaderboard's rendered anchors and accessible chart labels."""

    def __init__(self):
        super().__init__()
        self.rows = []
        self.current = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "a":
            self.current = None
            parts = (a.get("href") or "").split("/")
            if (
                len(parts) == 4
                and not parts[0]
                and REPO.fullmatch("/".join(parts[1:3]))
                and LABEL.fullmatch(parts[3])
            ):
                self.current = dict(
                    repo="/".join(parts[1:3]).lower(), name=parts[3].lower(), text=[], weekly=[]
                )
        if tag == "svg" and self.current:
            label = a.get("aria-label") or ""
            if re.fullmatch(r"Weekly installs: [\d, ]{1,160}", label):
                nums = [int(x.replace(",", "")) for x in label[17:].split(", ")]
                if all(natural(v) is not None for v in nums):
                    self.current["weekly"] = nums

    def handle_data(self, data):
        if self.current and data.strip():
            self.current["text"].append(data.strip())

    def handle_endtag(self, tag):
        if tag != "a" or not self.current:
            return
        row, self.current = self.current, None
        chunks = row.pop("text")
        if len(chunks) < 4 or not chunks[0].isdigit() or row["repo"] not in [s.lower() for s in chunks]:
            return
        n = re.fullmatch(r"([\d,]+(?:\.\d+)?)([KMB]?)", chunks[-1], re.I)
        if not n:
            return
        installs = int(float(n[1].replace(",", "")) * 1000 ** " KMB".index(n[2].upper() or " "))
        if natural(installs) is None:
            return
        weeks = row["weekly"]
        # The right-most bucket may still be in progress.
        change = weeks[-2] - weeks[-3] if len(weeks) >= 3 else None
        row.update(
            rank=int(chunks[0]),
            installs=installs,
            display=chunks[-1],
            change=change,
            url=f"https://www.skills.sh/{row['repo']}/{row['name']}",
        )
        self.rows.append(row)


def skills_sh(raw):
    reader = Board()
    reader.feed(raw.decode())
    reader.close()
    if not reader.rows:
        raise ValueError("missing public leaderboard")
    return reader.rows[:500]


def skillsmp(raw):
    items = json.loads(raw)["data"]["skills"]
    results = []
    for item in items[:20]:
        origin = identity(item.get("githubUrl"))
        name = item.get("name")
        if not origin or not isinstance(name, str) or not LABEL.fullmatch(name):
            continue
        repo, path = origin
        results.append(
            dict(
                name=name.lower(),
                repo=repo,
                path=path,
                url=item["githubUrl"],
                updated=natural(item.get("updatedAt")),
            )
        )
    return results


def claw(raw, trending=False):
    data = json.loads(raw)
    if trending and data.get("windowHours") != 24:
        raise ValueError("unexpected time window")
    results = []
    for i, item in enumerate(data["items"][:100], 1):
        if trending and item.get("source") != "clawhub":
            continue
        name = item.get("slug")
        owner = (item.get("publisher") or {}).get("handle") if trending else item.get("ownerHandle")
        if not all(isinstance(x, str) and LABEL.fullmatch(x) for x in (owner, name)):
            continue
        trust = item.get("trust") or {}
        if (
            trust.get("clawHubVerdict") in ("suspicious", "malicious", "blocked")
            or trust.get("visibility", "public") != "public"
        ):
            continue
        version = (item.get("latestVersion") or {}).get("version")
        count = (
            natural((item.get("metrics") or {}).get("trending24hDownloads"))
            if trending
            else natural((item.get("stats") or {}).get("downloads"))
        )
        if count is None:
            continue
        row = dict(
            name=name.lower(),
            owner=owner.lower(),
            rank=natural(item.get("rank")) or i,
            url=f"https://clawhub.ai/{owner}/skills/{name}",
            count=count,
        )
        if isinstance(version, str) and LABEL.fullmatch(version):
            row["version"] = version
        results.append(row)
    return results


def scan(base, keys):
    cache = Cache(base / "public-v1")
    downloads = cache.query(
        "ClawHub 下载", CLAWHUB + "skills?sort=downloads&limit=100&nonSuspiciousOnly=true", claw
    )
    trending = cache.query(
        "ClawHub 24h", CLAWHUB + "trending?kind=skills&limit=100", lambda raw: claw(raw, True)
    )
    board = cache.query("Skills.sh", "https://www.skills.sh/", skills_sh)
    mp = []
    for key in keys:
        q = urllib.parse.urlencode(dict(q=topics.TOPICS[key][1], limit=20))
        mp.extend(
            cache.query("SkillsMP " + key, "https://skillsmp.com/api/v1/skills/search?" + q, skillsmp)
        )

    # Preserve all raw ranks for audit, but only put on-topic names into the discovery queue.
    def relevant(row):
        tags, _ = purpose.intent(row["name"])
        return set(keys) == set(topics.ALL) or set(keys).intersection(
            tags or topics.matches(row["repo"].split("/")[-1], keys)
        )

    seeds = []
    for batch in (board, mp):
        for row in batch:
            if relevant(row) and row["repo"] not in seeds:
                seeds.append(row["repo"])
                break
    for row in mp + board:
        if relevant(row) and row["repo"] not in seeds:
            seeds.append(row["repo"])
            if len(seeds) >= 4:
                break
    return dict(
        requests=cache.records, downloads=downloads, trending=trending, sh=board, mp=mp, linked=seeds
    )


def fingerprints(base, feeds, ranks):
    """Check up to four public entry files only when the short name also exists on GitHub."""
    cache = Cache(base / "public-v1")
    names = {
        path.split("/")[-1].lower() if path != "." else row["repo"].split("/")[-1].lower()
        for row in ranks["rows"]
        for path in row["paths"]
    }
    verified = {x["repo"].lower() for x in ranks["rows"]}
    names.update(r["name"] for r in feeds["sh"] + feeds["mp"] if r["repo"] in verified)

    def blob(raw):
        if len(raw) > 512 * 1024 or not raw.startswith(b"---"):
            return []
        return [hashlib.sha1(b"blob " + str(len(raw)).encode() + b"\0" + raw).hexdigest()]

    for item in feeds["downloads"]:
        if item["name"] not in names or not item.get("version"):
            continue
        query = urllib.parse.urlencode(
            dict(owner=item["owner"], path="SKILL.md", version=item["version"])
        )
        hashes = cache.query(
            "ClawHub 入口 " + item["name"], CLAWHUB + "skills/" + item["name"] + "/file?" + query, blob
        )
        if hashes:
            item["blob"] = hashes[0]
        if len(cache.records) >= 4:
            break
    feeds["requests"].extend(cache.records)


def render(feeds):
    lines = ["## 公开目录采样", ""]
    for log in feeds["requests"]:
        when = dt.datetime.fromtimestamp(log["at"], dt.timezone.utc).strftime("%m-%d %H:%M UTC")
        lines.append(f"- {log['source']} · {log['state']} · {log['count']} 项 · {when}")
    for k, label in (
        ("downloads", "ClawHub 下载量"),
        ("trending", "ClawHub 过去 24 小时趋势"),
        ("sh", "Skills.sh 累计安装量"),
        ("mp", "SkillsMP 关键词命中"),
    ):
        lines += ["", f"### {label}", ""]
        for item in feeds[k][:5]:
            title = (item.get("owner") or item["repo"]) + "/" + item["name"]
            extra = item.get("display") or item.get("path") or f"{item.get('count', 0):,} 次下载"
            if k == "sh" and item["change"] is not None:
                extra += f" · 周安装量变化 {item['change']:+,}"
            lines.append(f"- [{title}]({item['url']}) · {extra}")
        if not feeds[k]:
            lines.append("未取得可用记录。")
    lines += ["", "各平台独立采样，未匹配的条目只供发现。SkillsMP 不重复计星。"]
    return "\n".join(lines)
