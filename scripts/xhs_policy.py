"""One shared opt-in sampling window per HOME, under watch.py's process lock."""

import datetime as dt
import json
import os
import tempfile
import time

from xhs_status import REASONS

DAY = 24 * 3600
LIMITS = {"NETWORK_RESTRICTED", "RATE_LIMITED", "PLATFORM_BLOCKED"}
MANUAL = LIMITS | {"NEED_LOGIN", "UNKNOWN_EMPTY", "UPSTREAM_BROKEN", "NEED_SETUP"}


def save(path, state):
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as file:
        json.dump(state, file, ensure_ascii=False)
    os.replace(file.name, path)


def stamp(epoch):
    return dt.datetime.fromtimestamp(epoch, dt.timezone.utc).astimezone().isoformat(timespec="seconds")


def get(base, keys, enabled, scheduled, fetch):
    if not enabled:
        return dict(status="OFF", notes={}, source="off")
    path = base / "xhs-window.json"
    now = time.time()
    cursor = 0
    if path.exists():
        state = json.loads(path.read_text())
        last = state["result"]
        code = last["status"]
        if (
            code not in REASONS
            or type(state["cursor"]) is not int
            or type(state["until"]) not in (int, float)
            or not 0 < state["until"] < 2**40
        ):
            raise ValueError("invalid sampling record")
        same = list(keys) == state["categories"]
        cursor = state["cursor"] if same else 0
        until = state["until"]
        if now < until:
            if not same and code not in MANUAL:
                return dict(status="COOLDOWN", notes={}, source="paused", until=stamp(until))
            return dict(last, source="cache" if code == "OK" else "paused", until=stamp(until))
        if scheduled and code in MANUAL:
            return dict(last, source="manual")
    # Reserve before starting Agent Reach. A crash cannot trigger repeated searches.
    state = dict(
        categories=list(keys),
        cursor=cursor,
        until=now + DAY,
        result=dict(status="INTERRUPTED", notes={}, time=stamp(now)),
    )
    save(path, state)
    try:
        data = fetch(keys=keys, index=cursor)
        code = data["status"]
        if code not in REASONS or not isinstance(data.get("notes", {}), dict):
            raise ValueError("invalid channel response")
    except (ValueError, OSError, KeyError, TypeError, AttributeError):
        data = dict(status="CHANNEL_ERROR", time=stamp(now))
        code = data["status"]
    if code != "OK":
        data = dict(data, notes={})
    if code in {"OK", "NO_RESULTS", "NO_EVIDENCE"}:
        state["cursor"] = (cursor + 1) % len(keys)
    until = max(now, time.time()) + (3 * DAY if code in LIMITS else DAY)
    state.update(until=until, result=data)
    save(path, state)
    return dict(data, source="sample", until=stamp(until))


def describe(data):
    code, source = data["status"], data["source"]
    lines = ["## 小红书", f"{REASONS[code]}（{code}）。"]
    if source in {"cache", "paused", "manual"}:
        lines.append(
            "本轮未请求小红书。" + ("复用同一组分类的缓存。" if source == "cache" else "采集已暂停。")
        )
    if data.get("time"):
        lines.append("采集记录时间 " + data["time"])
    if data.get("queries"):
        term, count = data["queries"][0]
        summary = f"返回 {count} 条" if count is not None else "未取得有效列表"
        lines.append(f"采样词「{term}」· {summary} · 详情调用 {data.get('details', 0)} 次。")
    if data.get("until"):
        lines.append("最早可再次采样时间 " + data["until"])
    if code in MANUAL:
        lines.append("启动巡检不会自动重试。确认渠道恢复且间隔已过后，可手动执行 once --with-xhs。")
    if code != "OK":
        lines.append("继续结合公开目录和 GitHub 双榜筛选。安装仍取决于授权、查重和审核结果。")
    else:
        for url, note in data["notes"].items():
            title = note["title"].replace("<", "＜").replace(">", "＞")
            lines.append(f"- [{title}]({url}) · 赞 {note['likes']} · 收藏 {note['saves']}")
    return "\n".join(lines)
