"""Translate only explicit signals. Never persist upstream messages or query strings."""

import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import unquote_plus

REASONS = {
    "OFF": "未启用小红书，本轮不访问账号",
    "NETWORK_RESTRICTED": "小红书提示网络风险或安全访问限制",
    "NEED_LOGIN": "渠道要求登录，可能尚未登录或登录已失效",
    "NO_RESULTS": "站内明确提示该次检索无匹配结果",
    "NO_EVIDENCE": "搜到内容，但样本中没有所选分类的有效技能笔记",
    "UNKNOWN_EMPTY": "未返回笔记，也没有明确的无结果、登录或限制提示，原因未明",
    "RATE_LIMITED": "平台要求降低访问频率",
    "PLATFORM_BLOCKED": "平台要求验证或暂时限制访问",
    "NEED_SETUP": "未安装 Agent Reach 或渠道尚未配置",
    "CHANNEL_ERROR": "渠道超时、响应无效或详情读取失败",
    "UPSTREAM_BROKEN": "上游检索工具异常，未能核实结果",
    "COOLDOWN": "其他分类已用完本期小红书额度",
    "INTERRUPTED": "上次采集未完成，保留访问间隔",
    "STATE_ERROR": "无法核验本机访问记录，已暂停小红书",
    "OK": "已取得笔记样本",
}


def classify(reply, observed="", *, detail=False):
    if not isinstance(reply, dict):
        return "CHANNEL_ERROR"
    error = reply.get("error") or {}
    if not isinstance(error, dict):
        return "CHANNEL_ERROR"
    code = str(error.get("code", "")).upper()
    text = unquote_plus(str(error.get("message", ""))[:2048]).lower()
    # Inspect error fields only. User-generated titles, note text and login help
    # are not evidence of the platform's state.
    if (
        code in {"300012", "NETWORK_RESTRICTED"}
        or observed == "NETWORK_RESTRICTED"
        or re.search(r"\b300012\b|当前网络存在风险|网络环境存在风险|安全限制", text)
    ):
        return "NETWORK_RESTRICTED"
    if code in {"RATE_LIMITED", "RATE_LIMIT", "429"} or re.search(
        r"http 429|too many requests|访问过于频繁|操作频繁", text
    ):
        return "RATE_LIMITED"
    if (
        code in {"PLATFORM_BLOCKED", "CAPTCHA_REQUIRED", "ACCOUNT_RISK"}
        or observed == "PLATFORM_BLOCKED"
        or re.search(r"captcha|安全验证|请完成验证", text)
    ):
        return "PLATFORM_BLOCKED"
    if (
        code
        in {"NEED_LOGIN", "LOGIN_REQUIRED", "AUTH_REQUIRED", "AUTH_EXPIRED", "SESSION_EXPIRED", "401"}
        or observed == "NEED_LOGIN"
        or re.search(
            r"登录(?:状态)?已?过期|登录(?:状态)?已?失效|请重新登录|登录后查看搜索结果|login wall|not logged in|session expired|http 401\b",
            text,
        )
    ):
        return "NEED_LOGIN"
    if code in {"NEED_SETUP", "NOT_INSTALLED"}:
        return "NEED_SETUP"
    items = reply.get("items")
    if reply.get("ok") is True and isinstance(items, list) and items:
        return "OK" if all(isinstance(x, dict) for x in items) else "CHANNEL_ERROR"
    if detail:
        return "CHANNEL_ERROR"
    if (
        observed == "NO_RESULTS"
        or code in {"NO_RESULTS", "NO_MATCHES"}
        or re.search(
            r"暂无相关(?:结果|笔记|内容)|暂无搜索结果|没有搜索结果|(?:未|没有)(?:找到|搜到)相关(?:内容|笔记|结果)|^no (matching )?(search )?results( found)?[.! ]*$",
            text,
        )
    ):
        return "NO_RESULTS"
    if (reply.get("ok") is True and items == []) or "returned no notes" in text:
        return "UNKNOWN_EMPTY"
    return "UPSTREAM_BROKEN" if code == "UPSTREAM_BROKEN" else "CHANNEL_ERROR"


def observer(query):
    """Optional status-only helper, using the dedicated Agent Reach environment."""
    binary = shutil.which("agent-reach")
    if not binary:
        return None
    folder = Path(binary).resolve().parent
    if not (folder.parent / "pyvenv.cfg").is_file() or not (folder / "python").is_file():
        return None
    try:
        return subprocess.Popen(
            [folder / "python", "-I", "-B", Path(__file__).with_name("xhs_observe.py"), query],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        return None


def finish(helper):
    if helper is None:
        return ""
    try:
        out, _ = helper.communicate(input=b"stop", timeout=2)
    except subprocess.TimeoutExpired:
        helper.kill()
        helper.communicate()
        return ""
    return out.decode("ascii", "ignore").strip()[:32]
