"""Rank public skill repositories using GitHub's aggregate star history."""

import datetime as dt
import gzip
import http.client
import io
import json
import re
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
import zlib

API = "https://api.github.com"
HEADERS = {
    "Accept": "application/vnd.github+json",
    "X-GitHub-Api-Version": "2026-03-10",
    "User-Agent": "xhs-ui-skill-watch",
}
UTC = dt.timezone.utc
QUERIES = (
    "topic:agent-skills",
    "topic:claude-skills UI",
    '"codex" "skills" design in:name,description',
)
# Four searches, then one tree and one history per repository, plus four retries.
MAX_REQUESTS = 56
TIME_BUDGET = 240
MAX_BYTES = 32 * 1024 * 1024


def get(path):
    """Anonymous GET. Do not persist headers, credentials or raw responses."""
    req = urllib.request.Request(API + path, headers={**HEADERS, "Accept-Encoding": "gzip"})
    with urllib.request.urlopen(req, timeout=12) as response:
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("response too large")
        if response.headers.get("Content-Encoding") == "gzip":
            with gzip.GzipFile(fileobj=io.BytesIO(raw)) as stream:
                raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("response too large")
    return json.loads(raw)


def get_cli(path):
    """Only used when the user explicitly chooses their GitHub CLI login."""
    args = ["gh", "api", "--hostname", "github.com", "--method", "GET"]
    for key, value in HEADERS.items():
        args.extend(["-H", f"{key}: {value}"])
    result = subprocess.run(args + [path], capture_output=True, timeout=20)
    if result.returncode:
        # Never copy CLI diagnostics, which may contain account details, to a report.
        match = re.search(rb"HTTP (\d{3})", result.stderr)
        if match:
            raise urllib.error.HTTPError(API + path, int(match[1]), "gh", {}, None)
        raise OSError("GitHub CLI request failed")
    return json.loads(result.stdout)


def window(now):
    """Use the seven date labels before the UTC run date, never today's bin."""
    today = now.astimezone(UTC).date()
    return [(today - dt.timedelta(days=i)).isoformat() for i in range(7, 0, -1)]


def daily_stars(weeks, dates):
    """Map GitHub Sunday-first weeks to date labels, regardless of response order."""
    if not isinstance(weeks, list):
        raise ValueError("invalid history")
    values = {}
    for week in weeks:
        stamp, days = week["week"], week["days"]
        if (type(stamp) is not int or not isinstance(days, list) or len(days) != 7
                or any(type(n) is not int or n < 0 for n in days)
                or type(week["total"]) is not int or sum(days) != week["total"]):
            raise ValueError("invalid week")
        # GitHub does not guarantee UTC boundaries. Anchor the first bin to
        # the Sunday labelled by this week, including offsets across midnight.
        date = dt.datetime.fromtimestamp(stamp, UTC).date()
        offset = {5: 1, 6: 0, 0: -1}.get(date.weekday())
        if offset is None:
            raise ValueError("invalid Sunday timestamp")
        for i, count in enumerate(days):
            key = (date + dt.timedelta(days=offset + i)).isoformat()
            if key in values:
                raise ValueError("duplicate date")
            values[key] = count
    if not all(day in values for day in dates):
        return None
    return [values[day] for day in dates]


def scan(request=get, now=None):
    now = (now or dt.datetime.now(UTC)).astimezone(UTC)
    dates = window(now)
    deadline = time.monotonic() + TIME_BUDGET
    calls = retries = 0
    failures = {}
    stopped = None

    def failed(reason):
        failures[reason] = failures.get(reason, 0) + 1

    def fetch(path):
        nonlocal calls, retries, stopped
        while True:
            if stopped:
                return None, stopped
            if calls >= MAX_REQUESTS or time.monotonic() >= deadline:
                stopped = "请求或时间预算已用完"
                return None, stopped
            calls += 1
            try:
                return request(path), None
            except urllib.error.HTTPError as exc:
                headers = exc.headers or {}
                if exc.code in (401, 429) or (exc.code == 403 and (
                    headers.get("X-RateLimit-Remaining") == "0"
                    or headers.get("Retry-After") or request is get_cli
                )):
                    stopped = f"GitHub HTTP {exc.code}，请检查授权或限流"
                    return None, stopped
                if exc.code < 500:
                    return None, f"GitHub HTTP {exc.code}"
            except FileNotFoundError:
                stopped = "找不到 GitHub CLI"
                return None, stopped
            except (OSError, EOFError, http.client.HTTPException, subprocess.TimeoutExpired,
                    zlib.error, ValueError):
                pass
            if retries >= 4:
                return None, "请求失败或响应不完整"
            retries += 1
            time.sleep(0.5)

    queries = (*QUERIES, f"topic:agent-skills created:>={now.date() - dt.timedelta(days=30)}")
    found, checked = {}, []
    for query in queries:
        params = urllib.parse.urlencode(dict(
            q=query + " is:public fork:false archived:false", sort="stars", order="desc", per_page=6
        ))
        data, error = fetch("/search/repositories?" + params)
        if error or not isinstance(data, dict) or not isinstance(data.get("items"), list):
            failed(error or "搜索响应不完整")
            continue
        if data.get("incomplete_results"):
            failed("GitHub 搜索未完成")
        for item in data["items"][:6]:
            name = item.get("full_name") if isinstance(item, dict) else None
            if not isinstance(name, str) or not re.fullmatch(r"[\w.-]+/[\w.-]+", name):
                continue
            if any(part in (".", "..") for part in name.split("/")):
                continue
            if item.get("private") or item.get("archived") or item.get("fork"):
                continue
            stars = item.get("stargazers_count")
            if type(stars) is int and stars >= 0:
                found.setdefault(name.lower(), (name, stars))

    for repo, stars in found.values():
        tree, error = fetch(f"/repos/{repo}/git/trees/HEAD?recursive=1")
        if error or not isinstance(tree, dict) or not isinstance(tree.get("tree"), list):
            failed(error or "仓库文件树不可用")
            continue
        if not any(isinstance(x, dict) and x.get("type") == "blob"
                   and str(x.get("path")).split("/")[-1] == "SKILL.md" for x in tree["tree"]):
            if tree.get("truncated"):
                failed("仓库文件树被截断")
            continue
        row = dict(repo=repo, stars=stars, week=None)
        checked.append(row)
        # At most two calendar weeks intersect the seven requested labels.
        history, error = fetch(f"/repos/{repo}/stargazers/history?per_page=2")
        if not error:
            try:
                counts = daily_stars(history, dates)
                if counts is None:
                    error = "未覆盖全部七天"
                else:
                    row.update(daily=counts, week=sum(counts))
            except (KeyError, TypeError, ValueError, OSError, OverflowError):
                error = "历史数据格式或周合计异常"
        if error:
            row["history_error"] = error
            failed(error)

    return dict(at=now.isoformat(), dates=dates, queries=queries, searched=len(found),
                requests=calls, retries=retries, errors=sum(failures.values()),
                failures=failures, rows=checked)


def render(data):
    rows = data["rows"]
    valid = [x for x in rows if x["week"] is not None]
    lines = [
        "## GitHub 技能仓库抽样", "", data["at"],
        f"候选 {data['searched']}，确认有 SKILL.md 的仓库 {len(rows)}，增速可统计 {len(valid)}。",
    ]
    dates = data.get("dates")
    if dates:
        lines += [f"统计日期为 {dates[0]} 至 {dates[-1]}，不含运行当天。"]
    for title, key, sample in [("总星数前五", "stars", rows), ("近 7 天获星前五", "week", valid)]:
        lines.extend(["", "### " + title, ""])
        for item in sorted(sample, key=lambda x: (-x[key], x["repo"].lower()))[:5]:
            repo = item["repo"]
            lines.append(f"- [{repo}](https://github.com/{repo}) · {item[key]:,} ★")
        if not sample:
            lines.append("暂无可核实数据。")
    lines += ["", "周榜按 GitHub 官方历史接口的逐日获星数求和。日期按 UTC 选取，"
              "日界以 GitHub 为准。获星数不等于净增长。"]
    missing = [x for x in rows if x["week"] is None]
    if missing:
        lines.extend(["", "### 未计入周榜", ""])
        for item in missing:
            lines.append(f"- {item['repo']} · {item.get('history_error', '缺少完整历史')}")
    if data["errors"]:
        lines.extend(["", "部分数据缺失，榜单仅覆盖已核验样本。"])
        for reason, count in data.get("failures", {}).items():
            lines.append(f"- {reason}（{count} 项）")
    return "\n".join(lines)
