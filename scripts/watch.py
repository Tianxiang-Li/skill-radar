"""Local macOS scheduler and single-run entry point. No shell interpolation."""

import argparse
import datetime as dt
import fcntl
import json
import os
import plistlib
import shutil
import signal
import subprocess as sp
import sys
from pathlib import Path

import catalog
import github_rank
import install as installer
import picks
import radar
import scoring
import topics
import xhs_policy
from collect import collect
from inventory import inventory

BASE = Path.home() / ".local/share/skill-radar"
HERE = Path(__file__).resolve().parent
LABEL = "local.skill-radar"
AGENTS = Path.home() / "Library/LaunchAgents"
PLIST = AGENTS / (LABEL + ".plist")
DOMAIN = f"gui/{os.getuid()}"
os.umask(0o077)


def write(path, text):
    tmp = path.with_suffix(path.suffix + ".partial")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def session():
    rows = sp.check_output(["/bin/ps", "-U", str(os.getuid()), "-o", "pid=,lstart=,comm="], text=True)
    for app in ("Codex", "ChatGPT"):
        for line in rows.splitlines():
            if line.endswith(f"/{app}.app/Contents/MacOS/{app}"):
                return " ".join(line.split()[:6])
    return None


def ready():
    cli = shutil.which("codex")
    return bool(
        cli
        and sp.run(
            [cli, "login", "status"],
            stdout=sp.DEVNULL,
            check=False,
            stderr=sp.DEVNULL,
            timeout=20,
        ).returncode
        == 0
    )


def audit(work, prompt=None):
    dest = work / "audit.md"
    if not ready():
        raise RuntimeError("需要登录 Codex CLI")
    process = sp.Popen(
        [
            "codex",
            "exec",
            "--ephemeral",
            "--skip-git-repo-check",
            "--approve-for-me",
            "--effort",
            "medium",
            "-o",
            dest,
            "-",
        ],
        cwd=work,
        stdin=sp.PIPE,
        stdout=sp.DEVNULL,
        stderr=sp.DEVNULL,
        start_new_session=True,
    )
    try:
        process.communicate(prompt or (HERE / "task.md").read_bytes(), timeout=2400)
    except sp.TimeoutExpired:
        os.killpg(process.pid, signal.SIGTERM)
        raise
    if process.returncode or not dest.is_file() or dest.is_symlink():
        raise RuntimeError("Codex did not return a report")
    return dest.read_text().strip() or "未收到报告，安装状态未知。"


def review_with_gh(work):
    # Only forward the user's explicit choice, never credentials or CLI output.
    scope = (
        "\n本轮已明确选择 --github-cli。核验时优先用本机 gh api --hostname github.com "
        "--method GET，只查询 selected.json 中已确认的公开仓库及其固定提交文件。"
        "不访问小红书或私有仓库，不运行登录或令牌命令，不输出或保存认证信息。"
        "遇到限流遵守等待时间，不换账号或切换匿名重试。"
    )
    return audit(work, (HERE / "task.md").read_bytes() + scope.encode())


def preferences():
    config = BASE / "preferences.json"
    if not config.exists():
        return None
    raw = json.loads(config.read_text())
    if not isinstance(raw, list) or not all(isinstance(k, str) for k in raw):
        raise ValueError("无效分类配置")
    return topics.parse(raw)


def get_ranks(keys, data, cli):
    options = {}
    if keys != topics.ALL:
        options["keys"] = keys
    links = list(dict.fromkeys(radar.links(data) + data.get("seeds", [])))[:4]
    if links:
        options["linked"] = links
    try:
        out = github_rank.scan(github_rank.get_cli, **options) if cli else github_rank.scan(**options)
    except (OSError, ValueError, TypeError, AttributeError, KeyError):
        out = dict(at=dt.datetime.now().isoformat(), rows=[], searched=0, errors=1)
    out["mode"] = "gh" if cli else "anonymous"
    return out


def run(
    install,
    scheduled,
    action="once",
    names=None,
    github_cli=False,
    keys=topics.ALL,
    limit=3,
    with_xhs=False,
):
    if scheduled:
        token = session()
        record = BASE / "session"
        if not token or (record.exists() and record.read_text() == token) or not ready():
            return 0
        write(record, token)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")
    work = BASE / "runs" / stamp
    work.mkdir(parents=True)
    status = 0
    parts = ["# 技能雷达 · " + stamp, "兴趣分类 · " + topics.label(keys)]
    request = github_rank.get_cli if github_cli else github_rank.get
    entries = []
    published = []
    try:
        if action == "picks":
            local = inventory()
            names = names or [n for n, cats in picks.CATEGORIES.items() if set(keys).intersection(cats)]
            entries = picks.candidates(names, local) if names else []
            parts.append(picks.preview(names, entries) if names else "所选分类暂无精选项目。")
            for e in entries:
                e.update(paths=[e["path"]], categories=list(picks.CATEGORIES[e["name"]]))
        else:
            data = {}
            if action != "github":
                try:
                    data = xhs_policy.get(BASE, keys, with_xhs, scheduled, collect)
                    description = xhs_policy.describe(data)
                except (
                    OSError,
                    ValueError,
                    OverflowError,
                    TypeError,
                    KeyError,
                    IndexError,
                    AttributeError,
                    sp.SubprocessError,
                ):
                    data = dict(status="STATE_ERROR", source="paused", notes={})
                    description = xhs_policy.describe(data)
                write(work / "notes.json", json.dumps(data, ensure_ascii=False, indent=2))
                parts.append(description)
                try:
                    feeds = catalog.scan(BASE, keys)
                except (OSError, ValueError, TypeError, KeyError):
                    feeds = radar.empty_feeds()
                    parts.append("公开目录不可用，继续使用 GitHub 数据。")
                data["seeds"] = feeds["linked"]
            ranks = get_ranks(keys, data, github_cli)
            write(work / "github.json", json.dumps(ranks, ensure_ascii=False))
            ranking = github_rank.render(ranks)
            if action == "github":
                status = 0 if any(r.get("week") is not None for r in ranks["rows"]) else 2
            else:
                local = inventory()
                try:
                    catalog.fingerprints(BASE, feeds, ranks)
                except (OSError, ValueError, KeyError, TypeError):
                    parts.append("部分 ClawHub 入口无法核实，未关联的记录不计分。")
                candidates, pending = radar.combine(data, ranks, keys, local, feeds)
                write(work / "platforms.json", json.dumps(feeds, ensure_ascii=False, indent=2))
                write(work / "candidates.json", json.dumps(candidates, ensure_ascii=False, indent=2))
                parts.append(scoring.render(candidates, feeds))
                if pending:
                    parts.append("来源待核实 · " + "、".join(pending))
                parts.append(catalog.render(feeds))
                parts.append("GitHub 双榜核查 · 缺少完整七天数据的仓库只展示，不自动安装。")
                mirrors = sum(row.get("mirror_count", 0) for row in ranks["rows"])
                if mirrors:
                    parts.append(f"按 GitHub 文件标识合并了 {mirrors} 个同仓库重复入口。")
                entries = [c for c in candidates if not c["skip"]]
                if not ranks["rows"] and (ranks["errors"] or install):
                    status = 2
                    parts.append("缺少可核实的 GitHub 仓库，本轮未安装。")
                elif ranks["rows"] and not any(r.get("week") is not None for r in ranks["rows"]):
                    status = 2
                    parts.append("缺少可核实的七天获星数据，本轮未安装。")
            parts.append(ranking)
        if not install:
            parts.append("只读模式，未安装。")
        elif not status and entries:
            parts.append("本轮最多审核前 " + str(limit) + " 项。")
            parts.append(
                installer.execute(
                    work,
                    entries,
                    local,
                    review_with_gh if github_cli else audit,
                    request,
                    limit,
                    published=published,
                )
            )
        elif not status:
            parts.append("没有需要安装的候选。")
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, sp.SubprocessError) as exc:
        status = 2
        reason = str(exc) if type(exc) == RuntimeError else type(exc).__name__
        parts.append(f"任务中断 · {reason}。请核查本轮 installed.json 和暂存目录。")
    if install and action in ("once", "tick") and (work / "candidates.json").is_file():
        parts.append(scoring.receipts(candidates, published))
        write(work / "candidates.json", json.dumps(candidates, ensure_ascii=False, indent=2))
    report = "\n\n".join(parts) + "\n"
    write(work / "report.md", report)
    write(BASE / {"github": "GitHub榜单.md", "picks": "精选报告.md"}.get(action, "最新报告.md"), report)
    if action in ("github", "picks"):
        print(report)
    print(work / "report.md")
    if scheduled:
        sp.run(
            [
                "/usr/bin/osascript",
                "-e",
                'display notification "本轮结束，请查看最新报告。" with title "技能雷达"',
            ],
            check=False,
            timeout=15,
        )
    return status


def enable(install, github_cli=False, limit=3, with_xhs=False):
    if sys.platform != "darwin":
        raise SystemExit("启动任务仅支持 macOS")
    if any(
        (AGENTS / label).exists()
        for label in (
            PLIST.name,
            "local.codex.ui-skills-on-start.plist",
            "local.xhs-ui-skill-watch.plist",
        )
    ):
        raise SystemExit("已存在巡检任务，未重复注册。")
    if not ready():
        raise SystemExit("请先检查 Codex 登录")
    AGENTS.mkdir(parents=True, exist_ok=True)
    args = [sys.executable, "-B", str(HERE / "watch.py"), "tick", "--limit", str(limit)]
    if install:
        args.append("--install")
    if github_cli:
        args.append("--github-cli")
    if with_xhs:
        args.append("--with-xhs")
    env = {"PATH": os.environ["PATH"], "LANG": "en_US.UTF-8"}
    config = {
        "Label": LABEL,
        "ProgramArguments": args,
        "RunAtLoad": True,
        "StartInterval": 60,
        "WorkingDirectory": str(BASE),
        "EnvironmentVariables": env,
        "StandardErrorPath": str(BASE / "errors.log"),
    }
    token = session()
    if token:
        write(BASE / "session", token)
    with PLIST.open("xb") as file:
        plistlib.dump(config, file)
    try:
        sp.run(["launchctl", "bootstrap", DOMAIN, PLIST], check=True)
    except Exception:
        PLIST.unlink()
        raise
    print("已登记，下一次启动后运行。")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action",
        choices=[
            "categories",
            "configure",
            "doctor",
            "once",
            "enable",
            "disable",
            "tick",
            "picks",
            "github",
        ],
    )
    parser.add_argument("--install", action="store_true", help="授权 Codex 审核并安装免费项目")
    parser.add_argument("--only", nargs="+", choices=list(picks.CATALOG))
    parser.add_argument(
        "--github-cli",
        action="store_true",
        help="频繁查榜推荐先用 gh auth login 登录，再显式选择此项，只读查询公开仓库",
    )
    parser.add_argument("--categories", nargs="+", help="分类代码或中文名，all 为全部")
    parser.add_argument("--limit", type=int, choices=[1, 2, 3], default=3, help="每轮最多审核的仓库数")
    parser.add_argument(
        "--with-xhs", action="store_true", help="明确允许通过 Agent Reach 低频使用小红书渠道"
    )
    args = parser.parse_args()
    if args.with_xhs and args.action not in ("once", "enable", "tick"):
        parser.error("--with-xhs 仅适用于 once、enable 和 tick")
    if args.github_cli and args.action not in ("github", "once", "enable", "tick", "picks"):
        parser.error("--github-cli 仅适用于 github、once、enable、tick 和 picks")
    if args.only and args.action != "picks":
        parser.error("--only 仅适用于 picks")
    if args.install and args.action not in ("picks", "once", "enable", "tick"):
        parser.error("此操作不允许安装")
    if args.categories and args.action not in ("once", "github", "picks", "configure"):
        parser.error("常驻分类用 configure 保存，单次可用 once、picks 或 github 覆盖")
    if args.action == "categories":
        for key in topics.ALL:
            print(key, topics.TOPICS[key][0])
        print("all 全部")
        return 0
    BASE.mkdir(parents=True, exist_ok=True)
    try:
        if args.action == "configure":
            selected = topics.parse(args.categories)
            write(BASE / "preferences.json", json.dumps(selected))
            print("已保存 · " + topics.label(selected))
            return 0
        selected = (
            topics.parse(args.categories)
            if args.categories
            else (None if args.action == "disable" else preferences())
        )
    except (ValueError, OSError):
        parser.error("无法读取分类，请用 configure --categories 重新选择")
    if (
        not selected
        and args.action in ("enable", "tick", "once")
        and (args.install or args.action == "enable")
    ):
        parser.error("请先 configure --categories 选择兴趣，或本次 once --categories 指定")
    if (
        args.only
        and selected
        and any(not set(picks.CATEGORIES[k]).intersection(selected) for k in args.only)
    ):
        parser.error("指定精选不属于当前分类，可用 --categories 覆盖本轮范围")
    if args.install and args.action == "picks" and not (selected or args.only):
        parser.error("请指定 --only 或选择分类")
    selected = selected or topics.ALL
    if args.action == "doctor":
        print(
            "Agent Reach",
            bool(shutil.which("agent-reach")),
            "Codex login",
            ready(),
            "LaunchAgent",
            PLIST.exists(),
        )
        print("Reports", BASE)
        print("分类", topics.label(selected))
    elif args.action == "enable":
        enable(args.install, args.github_cli, args.limit, args.with_xhs)
    elif args.action == "disable":
        if PLIST.exists():
            if plistlib.loads(PLIST.read_bytes()).get("Label") != LABEL:
                raise SystemExit("任务标识不匹配")
            if (
                sp.run(
                    ["launchctl", "print", DOMAIN + "/" + LABEL],
                    stdout=sp.DEVNULL,
                    check=False,
                    stderr=sp.DEVNULL,
                ).returncode
                == 0
            ):
                sp.run(["launchctl", "bootout", DOMAIN + "/" + LABEL], check=True)
            PLIST.unlink()
    else:
        with (BASE / "running.lock").open("a") as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                return 0
            return run(
                args.install,
                args.action == "tick",
                args.action,
                args.only,
                args.github_cli,
                selected,
                args.limit,
                args.with_xhs,
            )


if __name__ == "__main__":
    sys.exit(main())
