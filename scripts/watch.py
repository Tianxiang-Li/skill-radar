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

from collect import collect
from inventory import inventory

BASE = Path.home() / ".local/share/xhs-ui-skill-watch"
HERE = Path(__file__).resolve().parent
LABEL = "local.xhs-ui-skill-watch"
AGENTS = Path.home() / "Library/LaunchAgents"
PLIST = AGENTS / (LABEL + ".plist")
DOMAIN = f"gui/{os.getuid()}"
os.umask(0o077)


def write(path, text):
    tmp = path.with_suffix(path.suffix + ".partial")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)


def session():
    rows = sp.check_output(
        ["/bin/ps", "-U", str(os.getuid()), "-o", "pid=,lstart=,comm="], text=True
    )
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


def audit(work):
    dest = work / "report.md"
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
        process.communicate((HERE / "task.md").read_bytes(), timeout=2400)
    except sp.TimeoutExpired:
        os.killpg(process.pid, signal.SIGTERM)
        raise
    if process.returncode or not dest.is_file() or dest.is_symlink():
        raise RuntimeError("Codex did not return a report")
    return dest.read_text().strip() or "未收到报告，安装状态未知。"


def run(install, scheduled):
    if scheduled:
        token = session()
        record = BASE / "session"
        if (
            not token
            or (record.exists() and record.read_text() == token)
            or not ready()
        ):
            return 0
        write(record, token)
    stamp = dt.datetime.now().strftime("%Y-%m-%d_%H-%M-%S-%f")
    work = BASE / "runs" / stamp
    work.mkdir(parents=True)
    status = 2
    try:
        data = collect()
        write(work / "notes.json", json.dumps(data, ensure_ascii=False, indent=2))
        if data["status"] != "OK":
            report = (
                "本次未安装。检索状态为 "
                + data["status"]
                + "。请检查渠道、限流或登录情况。"
            )
        elif not install:
            rows = [
                f"- [{n['title']}]({url}) · 赞 {n['likes']} · 收藏 {n['saves']}"
                for url, n in data["notes"].items()
            ]
            report = "只读采集，未安装。以下为样本内排序。\n\n" + "\n".join(rows)
            status = 0
        else:
            write(work / "inventory.json", json.dumps(inventory(), ensure_ascii=False))
            prior = []
            for path in sorted((BASE / "runs").glob("*/installed.json")):
                if path.is_symlink() or path.stat().st_size > 50000:
                    continue
                try:
                    rows = json.loads(path.read_text())
                    if isinstance(rows, list):
                        prior.extend(rows)
                except ValueError:
                    continue
            write(work / "prior.json", json.dumps(prior, ensure_ascii=False))
            report = audit(work)
            status = 0
    except (
        OSError,
        ValueError,
        TypeError,
        KeyError,
        RuntimeError,
        sp.SubprocessError,
    ) as exc:
        report = f"任务中断，无法确认安装结果。错误类型为 {type(exc).__name__}。"
    full = "# UI 巡检 " + stamp + "\n\n" + report + "\n"
    write(work / "report.md", full)
    write(BASE / "最新报告.md", full)
    print(work / "report.md")
    if scheduled:
        sp.run(
            [
                "/usr/bin/osascript",
                "-e",
                'display notification "本轮结束，请查看最新报告。" with title "UI 技能巡检"',
            ],
            check=False,
            timeout=15,
        )
    return status


def enable(install):
    if sys.platform != "darwin":
        raise SystemExit("启动任务仅支持 macOS")
    if PLIST.exists() or (AGENTS / "local.codex.ui-skills-on-start.plist").exists():
        raise SystemExit("已存在巡检任务，未重复注册。")
    if not ready() or not shutil.which("agent-reach"):
        raise SystemExit("请先检查 Codex 登录和 Agent Reach 安装")
    AGENTS.mkdir(parents=True, exist_ok=True)
    args = [sys.executable, "-B", str(HERE / "watch.py"), "tick"]
    if install:
        args.append("--install")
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
        "action", choices=["doctor", "once", "enable", "disable", "tick"]
    )
    parser.add_argument(
        "--install", action="store_true", help="授权 Codex 审核并安装免费项目"
    )
    args = parser.parse_args()
    BASE.mkdir(parents=True, exist_ok=True)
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
    elif args.action == "enable":
        enable(args.install)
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
            return run(args.install, args.action == "tick")


if __name__ == "__main__":
    sys.exit(main())
