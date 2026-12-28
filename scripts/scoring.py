"""Match registry observations to verified GitHub entries, then score one path per repo."""

import math
import re
from collections import defaultdict

WEIGHTS = {
    "stars": 15,
    "week": 20,
    "installs": 15,
    "growth": 10,
    "downloads": 10,
    "trend": 5,
    "maintenance": 10,
}
LABELS = dict(
    stars="总星",
    week="七天获星",
    installs="累计安装",
    growth="安装增长",
    downloads="下载",
    trend="24h 趋势",
    maintenance="维护",
    heat="小红书",
)


def link(feeds, rows):
    """Strict path/unique basename within a repository. Unrelated publishers never merge by name."""
    by_name = defaultdict(set)
    by_path = {}
    by_blob = defaultdict(set)
    for row in rows:
        repo = row["repo"].lower()
        for path, entry in row.get("entries", {}).items():
            key = (repo, path)
            if re.fullmatch(r"[0-9a-f]{40}", entry["blob"]):
                by_blob[entry["blob"]].add(key)
            for alias in entry["aliases"]:
                by_path[repo, alias] = key
                name = (repo if alias == "." else alias).rsplit("/", 1)[-1].lower()
                by_name[repo, name].add(key)
    evidence = defaultdict(dict)

    def add(key, source, row):
        row.update(match=list(key))
        evidence[key].setdefault(source, row)

    for row in feeds["mp"]:
        key = by_path.get((row["repo"], row["path"]))
        if key:
            add(key, "mp", row)
            by_name[row["repo"], row["name"]].add(key)
    for row in feeds["sh"]:
        targets = by_name[row["repo"], row["name"]]
        if len(targets) == 1:
            add(next(iter(targets)), "sh", row)
    verified = {}
    for row in feeds["downloads"]:
        matches = by_blob.get(row.get("blob"), set())
        if len(matches) == 1:
            key = next(iter(matches))
            add(key, "claw", row)
            verified[row["owner"], row["name"]] = key
    for row in feeds["trending"]:
        key = verified.get((row["owner"], row["name"]))
        if key:
            add(key, "trending", row)
    feeds["matched_entries"] = len(evidence)
    feeds["cross_listed"] = sum(len(set(v) - {"trending"}) >= 2 for v in evidence.values())
    return evidence


def metrics(matched):
    sh = matched.get("sh", {})
    growth = sh.get("change")
    return dict(
        installs=sh.get("installs"),
        growth=max(0, growth) if growth is not None else None,
        downloads=matched.get("claw", {}).get("count"),
        trend=matched.get("trending", {}).get("count"),
    )


def rank(candidates, rows, feeds):
    evidence = link(feeds, rows)
    lookup = {row["repo"].lower(): row for row in rows}
    pairs = []
    for c in candidates:
        repo = c["repo"].lower()
        row = lookup[repo]
        age = row.get("age")
        c.update(age=age, maintenance=round(max(0, 1 - age / 365), 5) if age is not None else None)
        if c["week"] is None and not c["skip"]:
            c["skip"] = "缺少七天获星数据"
        for path in c["paths"] or [None]:
            matched = evidence.get((repo, path), {})
            pairs.append((c, path, matched, metrics(matched)))
    weights = dict(WEIGHTS)
    if any(c["heat"] for c in candidates):
        weights["heat"] = 34
    peaks = {k: max((m.get(k, c.get(k)) or 0 for c, _, _, m in pairs), default=0) for k in weights}
    # Reassign a missing dimension across the sample, never per candidate.
    present = {
        k
        for k in weights
        if peaks[k] or k == "maintenance" and any(c["age"] is not None for c in candidates)
    }
    heat = 34 if "heat" in present else 0
    active = sum(w for k, w in weights.items() if k in present and k != "heat")
    factors = {
        k: round((85 - heat) * w / active, 5) if active and k in present else 0
        for k, w in weights.items()
    }
    if heat:
        factors["heat"] = heat
    feeds["weights"] = factors
    choices = defaultdict(list)
    for c, path, matched, m in pairs:
        points = {}
        for k, weight in factors.items():
            value = m.get(k, c.get(k)) or 0
            points[k] = weight * (
                value if k == "maintenance" else math.log1p(value) / math.log1p(peaks[k] or 1)
            )
        score = min(85, round(sum(points.values()), 2))
        choices[c["repo"]].append(
            dict(
                preview=score,
                focus=path,
                points={k: round(x, 2) for k, x in points.items()},
                sources={k: r["url"] for k, r in matched.items()},
                **m,
            )
        )
    for c in candidates:
        chosen = max(choices[c["repo"]], key=lambda x: (x["preview"], len(x["sources"])))
        c.update(chosen, score=chosen["preview"], tested=None)
        # Do not transfer a subskill's install/download score to another directory.
        if c["sources"] and c["focus"] is not None:
            c["paths"] = [c["focus"]]
    candidates.sort(key=lambda c: (-c["score"], -c["stars"], c["repo"].lower()))
    # Suppress exact SKILL.md mirrors across repos. Never suppress a distinct sibling skill.
    seen = set()
    for c in candidates:
        if c["skip"]:
            continue
        entries = lookup[c["repo"].lower()].get("entries", {})
        paths = []
        for path in c["paths"]:
            sha = entries.get(path, {}).get("blob", "")
            if re.fullmatch(r"[0-9a-f]{40}", sha):
                if sha in seen:
                    c["excluded"] += 1
                    continue
                seen.add(sha)
            paths.append(path)
        c["paths"] = paths
        if not paths:
            c["skip"] = "跨仓库入口文件相同"
        elif c["focus"] not in paths:
            c["focus"] = paths[0]


def receipts(candidates, records):
    """Only verified, published receipts can earn test points."""
    awarded = []
    for row in candidates:
        hit = next(
            (
                x
                for x in records
                if x["repo"].lower() == row["repo"].lower() and x["path"] in row["paths"]
            ),
            None,
        )
        if not hit:
            continue
        row["tested"] = 15
        row["installed_path"] = hit["path"]
        row["score"] = round(row["preview"] + 15, 2)
        awarded.append(
            f"- {hit['repo']} / {hit['name']} · {row['preview']} + 15 = {row['score']} 分 · {hit['test']}"
        )
    return "## 安装后评分\n\n" + "\n".join(awarded or ["没有可核验的新增安装，未加测试分。"])


def render(candidates, feeds):
    active = "、".join(f"{LABELS[k]} {v:.2f}" for k, v in feeds["weights"].items() if v)
    lines = [
        "## 综合候选（安装前满分 85）",
        "",
        "本轮分值上限 · " + (active or "无数据"),
        f"外部目录对应 {feeds['matched_entries']} 个 GitHub 入口，其中 {feeds['cross_listed']} 个同时出现在多个外部目录。未匹配信号不计分，测试预留 15 分。",
        "",
        "| 仓库 / 优先目录 | 已关联平台 | 总星 | 七天获星 | 距推送天数 | 初分 | 初筛 |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for c in candidates:
        url = "https://github.com/" + c["repo"]
        path = (
            (c.get("focus") or "—")
            .replace("|", "/")
            .replace("<", "＜")
            .replace(">", "＞")
            .replace(chr(96), "")
        )
        names = [
            "Skills.sh" if s == "sh" else "SkillsMP" if s == "mp" else "ClawHub"
            for s in c["sources"]
            if s != "trending"
        ]
        age = c["age"] if c["age"] is not None else "—"
        week = c["week"] if c["week"] is not None else "缺失"
        state = c["skip"] or "待审核"
        if c.get("category_basis"):
            state += " · " + "/".join(c["categories"]) + "（" + c["category_basis"] + "）"
        lines.append(
            f"| [{c['repo']}]({url}) · {path} | {', '.join(names) or '—'} | {c['stars']} | {week} | {age} | {c['preview']} | {state} |"
        )
    return "\n".join(lines)
