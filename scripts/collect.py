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
import xhs_status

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


def request(action, value):
    search = action == "search"
    command = ["agent-reach", "xiaohongshu", action, value]
    if search:
        command.extend(["--limit", "6"])
    helper = xhs_status.observer(value) if search else None
    try:
        response = subprocess.run(
            command + ["--backend", "opencli"],
            capture_output=True,
            check=False,
            timeout=160 if search else 100,
        )
        reply = json.loads(response.stdout)
    except FileNotFoundError:
        return "NEED_SETUP", []
    except (ValueError, OSError, subprocess.TimeoutExpired):
        reply = {}
    finally:
        observed = xhs_status.finish(helper)
    status = xhs_status.classify(reply, observed, detail=not search)
    return status, reply["items"] if status == "OK" else []


def sample(result, keys, index):
    query = topics.searches(keys)[index % len(keys)]
    status, items = request("search", query)
    result["queries"].append([query, len(items) if status in {"OK", "NO_RESULTS"} else None])
    result["status"] = status
    if status != "OK":
        return []
    selected = {}
    for item in items[:6]:
        url = urllib.parse.urlsplit(item.get("url") or "")
        if (
            url.scheme != "https"
            or url.netloc != "www.xiaohongshu.com"
            or not re.fullmatch(r"/(explore|search_result)/[a-f0-9]{24}", url.path)
        ):
            continue
        title = item.get("title") or ""
        if topics.matches(title, keys) or re.search("skill|技能|开源", title, re.I):
            selected.setdefault(url.path.split("/")[-1], item)
    ranked = sorted(
        selected.values(),
        key=lambda x: (
            (field(x, {"likes", "likedcount", "likecount"}) or 0)
            + (field(x, {"collects", "saves", "collectedcount", "collectcount"}) or 0)
        ),
        reverse=True,
    )
    notes = []
    for hit in ranked[:2]:
        if (
            hit.get("text")
            and field(hit, {"collects", "saves", "collectedcount", "collectcount"}) is not None
        ):
            notes.append(hit)
            continue
        time.sleep(2)
        result["details"] += 1
        status, detail = request("read", hit["url"])
        if status != "OK":
            result["status"] = status
            return []  # incomplete batch must not affect GitHub-only ranking
        note = detail[0]
        notes.append(dict(hit, text=note.get("text") or "", raw=note.get("raw") or hit.get("raw")))
    return notes


def collect(args=(), keys=topics.ALL, index=0):
    result = {
        "time": dt.datetime.now().astimezone().isoformat(),
        "queries": [],
        "details": 0,
        "notes": {},
        "status": "OK",
    }
    authors = {}
    for path in args or [None]:
        if args:
            d = json.loads(P(path).read_text())
            result["status"] = xhs_status.classify(d)
            if result["status"] != "OK":
                result["notes"].clear()
                break
            items = d["items"]
            result["queries"].append([P(path).name, len(items)])
        else:
            items = sample(result, keys, index)
        for i in items:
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
