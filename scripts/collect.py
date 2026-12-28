"""Read only. Never executes note content or installs anything."""

import datetime as dt
import json
import os
import pathlib
import re
import subprocess
import time
import urllib.parse

P = pathlib.Path
os.umask(0o077)

os.environ["PATH"] = (
    str(P.home() / ".local/bin") + ":" + os.environ.get("PATH", "/usr/bin:/bin")
)


def count(v):
    m = re.fullmatch(
        r"([0-9.]+)(万|千|k|w)?\+?", str(v).lower().replace(",", "").strip()
    )
    if not m:
        return None
    try:
        return int(
            float(m[1])
            * {"万": 10000, "w": 10000, "千": 1000, "k": 1000, None: 1}[m[2]]
        )
    except ValueError:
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
    text = re.sub(
        r"https?://(?:www\.)?github\.com/([\w.-]+/[\w.-]+)\S*", r"github.com/\1", text
    )
    text = re.sub(r"https?://\S+", "[链接]", text)
    text = re.sub(
        r"(?i)(?:xsec_token|authorization|cookie|password|access_token)\s*[:=].*",
        "[已隐藏]",
        text,
    )
    return " ".join(text.split())


def collect(args=()):
    result = {
        "time": dt.datetime.now().astimezone().isoformat(),
        "queries": [],
        "notes": {},
        "status": "OK",
    }
    selected = {}
    authors = {}
    for ix, q in enumerate(
        args
        or [
            "UI 设计 Skill",
            "Codex 前端设计",
            "Claude Code UI Skills",
            "免费 开源 UI 设计工具 Mac",
        ]
    ):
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
                    or u.hostname != "www.xiaohongshu.com"
                    or not re.fullmatch(
                        r"/(explore|search_result)/[a-f0-9]{24}", u.path
                    )
                ):
                    continue
                if re.search(
                    r"skill|技能|设计|前端|UI|审美|开源|工具",
                    i.get("title") or "",
                    re.IGNORECASE,
                ):
                    selected[u.path.split("/")[-1]] = i
            if ix < 3:
                continue
            d["items"] = []
            ranked = sorted(
                selected.values(),
                key=lambda x: field(x, {"likes", "likedcount", "likecount"}) or 0,
                reverse=True,
            )
            tools = [
                x for x in ranked if re.search("工具|软件|开源", x.get("title") or "")
            ][:3]
            for hit in (tools + [x for x in ranked if x not in tools])[:10]:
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
                or u.hostname
                not in ("www.xiaohongshu.com", "xiaohongshu.com", "xhslink.com")
                or "/user/" in u.path
            ):
                continue
            title = clean(i.get("title") or "").translate(str.maketrans("[]", "（）"))
            excerpt = clean(i.get("text") or "")
            text = title + " " + excerpt
            if not re.search(
                r"skill|技能|工具|软件|开源|应用", text, re.IGNORECASE
            ) or not re.search(
                r"UI|UX|界面|前端|frontend|design|审美|设计|配色|图标",
                text,
                re.IGNORECASE,
            ):
                continue
            likes = field(
                i, {"likes", "likedcount", "likecount", "diggcount", "点赞", "赞"}
            )
            saves = field(
                i, {"collects", "saves", "collectedcount", "collectcount", "收藏"}
            )
            names = sorted(
                set(
                    re.findall(
                        r"(?i)\b[a-z][a-z0-9]+(?:-[a-z0-9]+)+\b|github\.com/[\w.-]+/[\w.-]+",
                        text,
                    )
                )
            )
            key = (
                "https://" + u.hostname + u.path.replace("/search_result/", "/explore/")
            )
            result["notes"][key] = {
                "title": title[:160],
                "likes": likes,
                "saves": saves,
                "author_group": authors.setdefault(
                    str(i.get("author") or ""), len(authors) + 1
                ),
                "excerpt": excerpt[:1400],
                "mentions": names,
            }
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
