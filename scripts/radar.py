"""Combine independent evidence. Ranking only shortlists candidates for review."""

import math
import re
from collections import defaultdict

import picks
import topics

FREE = {
    "MIT",
    "Apache-2.0",
    "BSD-2-Clause",
    "BSD-3-Clause",
    "ISC",
    "Unlicense",
    "CC0-1.0",
    "GPL-2.0",
    "GPL-3.0",
    "LGPL-2.1",
    "LGPL-3.0",
    "MPL-2.0",
    "AGPL-3.0",
    "0BSD",
}
PINNED_NAMES = {name: entry[0].lower() for name, entry in picks.CATALOG.items()}
PINNED_NAMES["grilling"] = PINNED_NAMES["grill-me"]


def canon(repo):
    return repo.lower().strip("/").removesuffix(".git")


def folder(path):
    return path.removesuffix("SKILL.md").strip("/").removeprefix("./").lower() or "."


def mentions(note):
    for name in note.get("mentions", []):
        key = name.lower()
        if key.startswith("github.com/"):
            repo = canon(key[11:])
            if re.fullmatch(r"[a-z0-9-]+/[a-z0-9_.-]+", repo) and repo.split("/")[1] not in (".", ".."):
                yield repo
        elif key in PINNED_NAMES:
            yield PINNED_NAMES[key]


def heat(note):
    if not all(type(note.get(k)) is int and note[k] >= 0 for k in ("likes", "saves")):
        return 0
    return note["likes"] + note["saves"]


def links(data):
    ranked = sorted(data.get("notes", {}).values(), key=heat, reverse=True)
    return list(
        dict.fromkeys(repo for n in ranked if heat(n) and n.get("excerpt") for repo in mentions(n))
    )[:4]


def duplicate(repo, path, name, local, body=None):
    for item in local:
        if body and item.get("body") == body:
            return "正文相同"
        if name and item.get("name", "").lower() == name.lower():
            return "同名或别名"
        src = item.get("source") or []
        if len(src) == 2 and canon(src[0]) == canon(repo) and folder(src[1]) == folder(path):
            return "仓库和子目录相同"
    return ""


def combine(data, ranks, keys, local):
    rows = ranks.get("rows", [])
    # Match a short name only when it resolves to one unambiguous project.
    lookup = defaultdict(set)
    for row in rows:
        slug = canon(row["repo"])
        lookup[slug.split("/")[-1]].add(slug)
        for p in row.get("paths", []):
            if p != ".":
                lookup[p.split("/")[-1].lower()].add(slug)
    signal = defaultdict(dict)
    unresolved = set()
    for note in data.get("notes", {}).values():
        if not note.get("excerpt") or not heat(note):
            continue
        direct = set(mentions(note))
        names = {n.lower() for n in note.get("mentions", []) if "/" not in n}
        for name in names - PINNED_NAMES.keys():
            hits = lookup.get(name, set())
            if len(hits) == 1:
                direct.update(hits)
            elif re.fullmatch(r"[a-z][a-z0-9-]{2,60}", name):
                unresolved.add(name)
        for repo in direct:
            group = note.get("author_group", 0)
            signal[repo][group] = max(signal[repo].get(group, 0), heat(note))
    unresolved.update(set(signal) - {canon(r["repo"]) for r in rows})
    candidates = []
    for row in rows:
        slug = canon(row["repo"])
        votes = signal.get(slug, {})
        paths = row.get("paths") or ["."]
        tags = row.get("categories") or []
        if set(keys) != set(topics.ALL) and not set(tags).intersection(keys):
            continue
        eligible, blocked = [], []
        for path in paths:
            base = slug.split("/")[-1] if path == "." else path.split("/")[-1].lower()
            reason = duplicate(slug, path, base, local)
            if reason:
                blocked.append(reason)
            else:
                eligible.append(path)
        license_id = row.get("license")
        reason = ""
        if not eligible:
            reason = "重复或冲突 · " + blocked[0]
        elif license_id not in FREE:
            reason = "许可需人工确认"
        elif slug == "tianxiang-li/skill-radar":
            reason = "巡检工具自身"
        elif not row.get("stars") and not row.get("week") and not votes:
            reason = "没有热度证据"
        candidates.append(
            dict(
                repo=row["repo"],
                categories=tags,
                paths=eligible,
                excluded=len(blocked),
                license=license_id,
                stars=row["stars"],
                week=row.get("week"),
                heat=sum(votes.values()),
                authors=len(votes),
                skip=reason,
            )
        )
    github_only = not any(c["heat"] for c in candidates)
    weights = (
        (("heat", 0), ("stars", 50), ("week", 50))
        if github_only
        else (("heat", 40), ("stars", 30), ("week", 30))
    )
    for c in candidates:
        if github_only and c["week"] is None and not c["skip"]:
            c["skip"] = "缺少七天获星数据"
        points = {}
        for k, weight in weights:
            peak = max([r[k] or 0 for r in candidates] + [1])
            points[k] = round(weight * math.log1p(c[k] or 0) / math.log1p(peak), 2)
        c.update(points=points, score=round(sum(points.values()), 2))
    candidates.sort(key=lambda c: (-c["score"], -c["heat"], c["repo"].lower()))
    return candidates, sorted(unresolved)[:20]


def render(candidates, unresolved):
    lines = [
        "## 综合候选",
        "",
        (
            "分数只用于安排审核顺序。小红书互动 40 分、总星数 30 分、七天获星 30 分。未匹配到笔记的仓库不计互动分。"
            if any(c["heat"] for c in candidates)
            else "GitHub 双榜各占 50 分。分数只用于安排审核顺序。"
        ),
        "",
        "| 仓库 | 分类 | 赞藏合计 | 总星 | 七天获星 | 分数 | 初筛 |",
        "|---|---|---:|---:|---:|---:|---|",
    ]
    for c in candidates:
        state = c["skip"] or "待审核"
        if c["excluded"]:
            state += f"（已排除 {c['excluded']} 个目录）"
        w = c["week"] if c["week"] is not None else "缺失"
        lines.append(
            f"| {c['repo']} | {topics.label(c['categories']) or '综合'} | "
            f"{c['heat'] or '—'} | {c['stars']} | {w} | {c['score']} | {state} |"
        )
    if not candidates:
        lines.append("\n暂无符合条件的仓库。")
    if unresolved:
        lines.append("\n来源未核实，暂缓安装：" + "、".join(unresolved))
    return "\n".join(lines)
