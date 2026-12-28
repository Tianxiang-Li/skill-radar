"""Read only. Never executes note content or installs anything."""

import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import time
import urllib.parse
import topics

P = pathlib.Path
os.umask(0o077)

os.environ["PATH"] = str(P.home() / ".local/bin") + ":" + os.environ.get("PATH", "/usr/bin:/bin")


def count(v):
    m = re.fullmatch(r"([0-9.]+)(万|千|k|w)?\+?", str(v).lower().replace(",", "").strip())
    if not m:
        return None
    try:
        return int(float(m[1]) * {"万": 10000, "w": 10000, "千": 1000, "k": 1000, None: 1}[m[2]])
    except (ValueError, OverflowError):
        return None


def field(x, keys):
    if isinstance(x, dict):
        for k, v in x.items():
            if k.lower().replace("_", "") in keys and count(v) != None:
                return count(v)
        for v in x.values():
            y = field(v, keys)
            if y is not None:
                return y


def clean(text):
    text = re.sub(r"https?://(?:www\.)?github\.com/([\w.-]+/[\w.-]+)\S*", r"github.com/\1", text)
    text = re.sub(r"https?://\S+", "[链接]", text)
    text = re.sub(
        r"(?i)(?:xsec_token|authorization|cookie|password|access_token)\s*[:=].*",
        "[已隐藏]",
        text,
    )
    return " ".join(text.split())


def collect(args=(), keys=topics.ALL):
    result = {
        "time": dt.datetime.now().astimezone().isoformat(),
        "queries": [],
        "notes": {},
        "status": "OK",
    }
    selected = {}
    authors = {}
    queries = args or topics.searches(keys)
    for ix, q in enumerate(queries):
        if args:
            d = json.loads(P(q).read_text())
        else:
            if ix:
                time.sleep(12)
            try:
                d = json.loads(
                    subprocess.run(
                        [
                            "agent-reach",
                            "xiaohongshu",
                            "search",
                            q,
                            "--limit",
                            "20",
                            "--backend",
                            "opencli",
                        ],
                        capture_output=True,
                        check=False,
                        timeout=160,
                    ).stdout
                )
            except (ValueError, OSError, subprocess.TimeoutExpired):
                result["status"] = "CHANNEL_ERROR"
                break
        result["queries"].append([P(q).name, len(d.get("items", []))])
        if not d.get("ok"):
            result["status"] = (d.get("error") or {}).get("code", "ERROR")
            break
        if not args:
            for i in d["items"]:
                u = urllib.parse.urlsplit(i.get("url") or "")
                if (
                    u.scheme != "https"
                    or u.netloc != "www.xiaohongshu.com"
                    or not re.fullmatch(r"/(explore|search_result)/[a-f0-9]{24}", u.path)
                ):
                    continue
                title = i.get("title") or ""
                if topics.matches(title, keys) or re.search("skill|技能|开源", title, re.I):
                    selected[u.path.split("/")[-1]] = i
            if ix + 1 < len(queries):
                continue
            d["items"] = []
            ranked = sorted(
                selected.values(),
                key=lambda x: (
                    (field(x, {"likes", "likedcount", "likecount"}) or 0)
                    + (field(x, {"collects", "saves", "collectedcount", "collectcount"}) or 0)
                ),
                reverse=True,
            )
            for hit in ranked[:10]:
                time.sleep(2)
                try:
                    detail = json.loads(
                        subprocess.run(
                            [
                                "agent-reach",
                                "xiaohongshu",
                                "read",
                                hit["url"],
                                "--backend",
                                "opencli",
                            ],
                            capture_output=True,
                            check=False,
                            timeout=100,
                        ).stdout
                    )
                except (ValueError, OSError, subprocess.TimeoutExpired):
                    result["status"] = "CHANNEL_ERROR"
                    break
                if not detail.get("ok"):
                    result["status"] = (detail.get("error") or {}).get("code", "ERROR")
                    break
                if detail.get("items"):
                    note = detail["items"][0]
                    d["items"].append(
                        dict(
                            hit,
                            text=note.get("text") or "",
                            raw=note.get("raw") or hit.get("raw"),
                        )
                    )
        for i in d["items"]:
            u = urllib.parse.urlsplit(i.get("url") or "")
            if (
                u.scheme != "https"
                or u.hostname not in ("www.xiaohongshu.com", "xiaohongshu.com", "xhslink.com")
                or not re.fullmatch(r"/(explore|search_result)/[a-f0-9]{1,24}", u.path)
                or (not args and len(u.path.split("/")[-1]) != 24)
            ):
                continue
            title = clean(i.get("title") or "").translate(str.maketrans("[]", "（）"))
            excerpt = clean(i.get("text") or "")
            text = title + " " + excerpt
            categories = topics.matches(text, keys)
            if not categories or not re.search("skill|技能|开源|github.com", text, re.I):
                continue
            likes = field(i, {"likes", "likedcount", "likecount", "diggcount", "点赞", "赞"})
            saves = field(i, {"collects", "saves", "collectedcount", "collectcount", "收藏"})
            names = sorted(
                set(
                    re.findall(
                        r"(?i)\b[a-z][a-z0-9]+(?:-[a-z0-9]+)+\b|github\.com/[\w.-]+/[\w.-]+",
                        text,
                    )
                )
            )
            names.extend(
                re.findall(
                    r"(?i)(?<![a-z0-9-])(?:humanizer|hallmark|impeccable|grilling)(?![a-z0-9-])", text
                )
            )
            key = "https://" + u.hostname + u.path.replace("/search_result/", "/explore/")
            result["notes"][key] = {
                "title": title[:160],
                "likes": likes,
                "saves": saves,
                "author_group": authors.setdefault(str(i.get("author") or ""), len(authors) + 1),
                "excerpt": excerpt[:1400],
                "mentions": sorted({n.lower() for n in names})[:60],
                "categories": categories,
            }
    if not re.fullmatch(r"[A-Z][A-Z0-9_]{0,40}", str(result["status"])):
        result["status"] = "CHANNEL_ERROR"
    result["notes"] = dict(
        sorted(
            result["notes"].items(),
            key=lambda p: sum(v or 0 for v in (p[1]["likes"], p[1]["saves"])),
            reverse=True,
        )
    )
    if not result["notes"] and result["status"] == "OK":
        result["status"] = "NO_EVIDENCE"
    return result
