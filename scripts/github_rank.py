"""Public, unauthenticated requests. Keep aggregates only."""
import datetime as dt
import json
import re
import time
import urllib.parse
import urllib.request

API = "https://api.github.com"
UTC = dt.timezone.utc
QUERIES = ("topic:agent-skills", "topic:claude-skills UI",
           '"codex" "skills" design in:name,description')


def get(path):
    accept = "application/vnd.github.star+json" if "/stargazers?" in path else "application/vnd.github+json"
    req = urllib.request.Request(API + path, headers={"Accept": accept, "User-Agent": "xhs-ui-skill-watch"})
    with urllib.request.urlopen(req, timeout=5) as response:
        return json.loads(response.read(8_000_000)), response.headers.get("Link", "")


def weekly(repo, cutoff, request, expected=None):
    # Binary search the first in-window star on ascending timestamp pages.
    base = f"/repos/{repo}/stargazers?per_page=100&page="
    rows, link = request(base + "1")
    if not rows:
        return None if expected else 0
    match = re.search(r'[?&]page=(\d+)[^>]*>; rel="last"', link)
    if not match and 'rel="next"' in link:
        return None
    last = int(match[1]) if match else 1
    if last < 1 or (last > 1 and len(rows) != 100):
        return None
    lo, hi = 1, last
    page, count = last, None
    while lo <= hi:
        batch = request(base + str(page))[0] if page != 1 else rows
        if not batch:
            return None
        dates = [dt.datetime.fromisoformat(x["starred_at"].replace("Z", "+00:00")) for x in batch]
        if dates != sorted(dates):
            return None
        if page != last and len(batch) != 100:
            return None
        if page == last:
            count = (last - 1) * 100 + len(batch)
            if expected is not None and abs(count - expected) > max(3, expected * 0.01):
                return None  # API pagination ceiling or inconsistent sample
        if dates[0] < cutoff:
            if dates[-1] >= cutoff or page == last:
                return count - (page - 1) * 100 - sum(t < cutoff for t in dates)
            lo = page + 1
        else:
            hi = page - 1
        page = (lo + hi) // 2
    return count - (lo - 1) * 100


def scan(request=get, now=None):
    now = now or dt.datetime.now(UTC)
    deadline = time.monotonic() + 75
    calls = 0

    def fetch(path):
        nonlocal calls
        if calls >= 48 or time.monotonic() > deadline:
            raise TimeoutError()
        calls += 1
        return request(path)

    found, checked, errors = {}, [], 0
    queries = (*QUERIES, f'topic:agent-skills created:>={(now.date()-dt.timedelta(days=30)).isoformat()}')
    for q in queries:
        try:
            params = urllib.parse.urlencode(dict(q=q+" fork:false archived:false", sort="stars", order="desc", per_page=6))
            data, _ = fetch("/search/repositories?" + params)
            errors += int(bool(data.get("incomplete_results")))
            for r in data["items"]:
                name = r["full_name"]
                if re.fullmatch(r"[\w.-]+/[\w.-]+", name) and not r.get("fork") and not r.get("archived"):
                    found.setdefault(name.lower(), (name, int(r["stargazers_count"])))
        except (OSError, ValueError, KeyError, TypeError):
            errors += 1
    # Verify the skill entry before considering popularity.
    groups = list(found.values())
    for repo, stars in groups:
        try:
            tree, _ = fetch(f"/repos/{repo}/git/trees/HEAD?recursive=1")
            if not any(x["type"] == "blob" and x["path"].split("/")[-1] == "SKILL.md"
                       for x in tree["tree"]):
                errors += int(bool(tree.get("truncated")))
                continue
            checked.append(dict(repo=repo, stars=stars, week=None))
        except (OSError, ValueError, KeyError, TypeError):
            errors += 1
    # Alternate popular and smaller repositories within the anonymous budget.
    pending = sorted(checked, key=lambda x: x["stars"])
    while pending:
        row = pending.pop(-1 if (len(checked) - len(pending)) % 2 == 0 else 0)
        try:
            row["week"] = weekly(row["repo"], now - dt.timedelta(days=7), fetch, row["stars"])
        except (OSError, ValueError, KeyError, TypeError):
            errors += 1
    return dict(at=now.isoformat(), queries=queries, searched=len(found), errors=errors, rows=checked)


def render(data):
    rows = data["rows"]
    valid = [x for x in rows if x["week"] is not None]
    missing = [x["repo"] for x in rows if x["week"] is None]
    lines = ["## GitHub 技能仓库抽样", "", data["at"],
             f"候选 {data['searched']}，确认有 SKILL.md 的仓库 {len(rows)}，增速可统计 {len(valid)}。"]
    for title, key, sample in [("总星数前五", "stars", rows), ("近 7 天获星前五", "week", valid)]:
        lines.extend(["", "### " + title, ""])
        for item in sorted(sample, key=lambda x: -x[key])[:5]:
            r = item["repo"]
            lines.append(f"- [{r}](https://github.com/{r}) · {item[key]:,} ★")
        if not sample:
            lines.append("暂无可核实数据。")
    lines += ["", "按仓库统计。近 7 天只计仍在加星的用户，非净增长。翻页不完整的仓库不参加增速排名。"]
    if missing:
        lines.append("加星时间不可用或分页未核全，未计入增速榜的仓库包括 " + "、".join(missing))
    if data["errors"]:
        lines.append("部分请求失败、限流、超出预算或结果不完整，榜单仅覆盖已核验样本。")
    return "\n".join(lines)
