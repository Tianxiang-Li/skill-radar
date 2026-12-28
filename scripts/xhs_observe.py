"""Optional read-only status check during one opt-in Agent Reach search.

No navigation, history, profile files, login data, page text or URLs returned.
Only inspect a page matching the current search in Reach's owned browser.
Private runtime APIs are optional. If absent, use just the CLI response.
"""

import json
import select
import sys
import time
from urllib.parse import parse_qs, unquote, urlsplit

HOSTS = {"www.xiaohongshu.com", "xiaohongshu.com"}
CHECK = r"""(() => {
  if (!['www.xiaohongshu.com', 'xiaohongshu.com'].includes(location.hostname) ||
      location.pathname !== '/search_result' ||
      new URLSearchParams(location.search).get('keyword') !== QUERY) return '';
  if (document.querySelector('section.note-item,section a[href*="/explore/"],section a[href*="/search_result/"]')) return '';
  const text = document.body?.innerText || '';
  if (/当前网络存在风险|网络环境存在风险|安全限制/.test(text)) return 'NETWORK_RESTRICTED';
  if (/安全验证|请完成验证|访问过于频繁/.test(text)) return 'PLATFORM_BLOCKED';
  if (/登录后查看搜索结果|登录已失效|请重新登录|登录后即可搜索/.test(text)) return 'NEED_LOGIN';
  if (document.readyState === 'complete' &&
      /^(暂无搜索结果|暂无相关(内容|笔记|结果)|没有搜索结果|(?:未|没有)(?:找到|搜到)相关(内容|笔记|结果))[。！! ]*$/m.test(text)) return 'NO_RESULTS';
  return '';
})()"""


def matches(url, query):
    return (
        url.path == "/search_result"
        and (not url.netloc or (url.scheme == "https" and url.hostname in HOSTS))
        and parse_qs(url.query).get("keyword") == [query]
    )


def inspect_page(target, query, cdp):
    if target.get("type") != "page" or not target.get("id"):
        return ""
    url = urlsplit(target.get("url", ""))
    if url.scheme != "https" or url.hostname not in HOSTS:
        return ""
    args = parse_qs(url.query)
    if url.path in {"/website-login/error", "/login", "/website-login/login"}:
        redirects = [
            v
            for k, values in args.items()
            if k.lower() in {"redirect", "redirectpath", "redirecturl", "returnurl"}
            for v in values
        ]
        if any(matches(urlsplit(v), query) or matches(urlsplit(unquote(v)), query) for v in redirects):
            if url.path in {"/login", "/website-login/login"}:
                return "NEED_LOGIN"
            if (
                args.get("error_code") == ["300012"]
                or args.get("errorCode") == ["300012"]
                or "当前网络存在风险" in unquote(url.query)
                or "安全限制" in target.get("title", "")
            ):
                return "NETWORK_RESTRICTED"
        return ""
    if not matches(url, query):
        return ""
    ws = urlsplit(target.get("webSocketDebuggerUrl", ""))
    if (
        ws.scheme != "ws"
        or ws.hostname not in ("localhost", "127.0.0.1")
        or ws.port != urlsplit(cdp.CDP_URL).port
    ):
        return ""
    result = cdp.call(
        "Runtime.evaluate",
        {
            "expression": CHECK.replace("QUERY", json.dumps(query)),
            "returnByValue": True,
        },
        target_id=target["id"],
    )
    value = (result or {}).get("result", {}).get("value")
    return (
        value if value in {"NETWORK_RESTRICTED", "NEED_LOGIN", "PLATFORM_BLOCKED", "NO_RESULTS"} else ""
    )


def observe(query):
    from agent_reach.runtime import browser, cdp

    deadline = time.monotonic() + 90
    # Local status samples, never individual website requests. Quit with parent.
    previous = ""
    while time.monotonic() < deadline and not select.select([sys.stdin], [], [], 0.75)[0]:
        if not browser.is_running() or not browser.watcher_running():
            continue
        browser._require_owned()
        signals = {inspect_page(t, query, cdp) for t in cdp._json("/json/list") or []}
        for value in ("NETWORK_RESTRICTED", "PLATFORM_BLOCKED", "NEED_LOGIN", "NO_RESULTS"):
            if value in signals:
                if value != "NO_RESULTS" or previous == value:
                    return value
                break
        previous = "NO_RESULTS" if "NO_RESULTS" in signals else ""
    return ""


if __name__ == "__main__":
    try:
        print(observe(sys.argv[1]))
    except Exception:
        # Never surface browser internals when the optional API is unavailable.
        pass
