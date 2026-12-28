"""Combine independent evidence. Ranking only shortlists candidates for review."""

import re
from collections import defaultdict

import picks
import plan_bundle
import scoring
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


def combine(data, ranks, keys, local, feeds=None):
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
        if set(keys) != set(topics.ALL):
            paths = [
                p
                for p in paths
                if set(keys).intersection(row.get("entries", {}).get(p, {}).get("tags", tags))
            ]
            if not paths:
                continue
        eligible, blocked = [], []
        for path in paths:
            base = slug.split("/")[-1] if path == "." else path.split("/")[-1].lower()
            reason = duplicate(slug, path, base, local)
            for other in row.get("entries", {}).get(path, {}).get("aliases", []):
                if other != path:
                    alias = slug.split("/")[-1] if other == "." else other.rsplit("/", 1)[-1]
                    reason = reason or duplicate(slug, other, alias, local)
            if reason and not (
                slug == plan_bundle.REPO
                and path == "skills/writing-plans"
                and plan_bundle.repair(local)
            ):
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
    scoring.rank(candidates, rows, feeds if feeds is not None else empty_feeds())
    lookup_rows = {r["repo"]: r for r in rows}
    for c in candidates:
        detail = lookup_rows[c["repo"]].get("entries", {}).get(c["focus"], {})
        if detail.get("tags"):
            c.update(
                categories=[k for k in keys if k in detail["tags"]],
                category_basis=detail.get("basis", ""),
            )
    return candidates, sorted(unresolved)[:20]


def empty_feeds():
    return dict(requests=[], downloads=[], trending=[], sh=[], mp=[], linked=[])
