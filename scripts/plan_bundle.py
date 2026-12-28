"""Reviewed Superpowers 7.1.0 plan workflow. No hooks or marketplace configuration."""

import base64
import hashlib
import json
import os
import subprocess as sp
import tempfile
from pathlib import Path

from companions import order
from inventory import inspect

LOCK = json.loads(Path(__file__).with_name("superpowers.json").read_text())
ROOT = "writing-plans"
REPO = LOCK["repo"]
SHA = LOCK["commit"]
EDGES = LOCK["requires"]
FILES = LOCK["files"]
NAMES = order(ROOT, EDGES)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def repair(local):
    """Permit filling missing siblings of our exact root, never replace an existing entry."""
    prefix = ".codex/skills/"
    available = {e.get("path"): e.get("sha256") for e in local}

    def exact(name):
        return available.get(prefix + name + "/SKILL.md") == FILES["skills/" + name + "/SKILL.md"]

    return exact(ROOT) and any(not exact(name) for name in NAMES)


def inventory_state(local, target):
    """Reusing a similarly named skill in another directory breaks relative script paths."""
    reused = []
    for name in NAMES:
        for entry in local:
            src = entry.get("source") or []
            if entry.get("name", "").lower() != name and not (
                len(src) == 2
                and src[0].lower().removesuffix(".git") == REPO
                and src[1].removesuffix("SKILL.md").strip("/") == "skills/" + name
            ):
                continue
            if entry.get("sha256") != FILES[f"skills/{name}/SKILL.md"]:
                raise ValueError("同名或同源版本冲突 · " + name)
            if not (target / name).is_dir():
                raise ValueError("已有外部副本，不能混用相对路径 · " + name)
        if (target / name).is_symlink():
            raise ValueError("目标含链接 · " + name)
        if (target / name).exists():
            verify(target, name, installed=True)
            reused.append(name)
    return reused


def files_for(name):
    prefix = "skills/" + name + "/"
    return {k[len(prefix) :]: k for k in FILES if k.startswith(prefix)}


def verify(parent, name, installed=False):
    folder = parent / name
    mapping = dict(files_for(name), LICENSE="LICENSE")
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("目录异常 · " + name)
    for file in folder.rglob("*"):
        rel = file.relative_to(folder).as_posix()
        if file.is_symlink() or (not file.is_dir() and not file.is_file()):
            raise ValueError("副本含链接或特殊文件")
        if file.is_file() and rel not in mapping and not (installed and rel == ".skill-radar.json"):
            raise ValueError("副本含未核验文件 · " + name)
    for rel, key in mapping.items():
        p = folder / rel
        if not p.is_file() or p.stat().st_size > 1024 * 1024 or digest(p.read_bytes()) != FILES[key]:
            raise ValueError("配套文件缺失或版本冲突 · " + name + "/" + rel)


def clean_env(base):
    return dict(
        HOME=str(base),
        TMPDIR=str(base),
        PATH="/usr/bin:/bin:/usr/sbin:/sbin",
        LANG="C",
        LC_ALL="C",
        GIT_CONFIG_NOSYSTEM="1",
        GIT_CONFIG_GLOBAL=os.devnull,
        GIT_TERMINAL_PROMPT="0",
        GIT_ALLOW_PROTOCOL="https",
        GIT_CEILING_DIRECTORIES=str(base),
    )


def anonymous(paths):
    # Fetch no working copy. Sandbox the Git configuration as well as the destination.
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp).resolve()

        def git(*args):
            return sp.run(
                ["git", *args],
                env=clean_env(base),
                stdin=sp.DEVNULL,
                cwd=base,
                capture_output=True,
                check=True,
                timeout=60,
            ).stdout

        git("init", "--bare", "--template=", "-q")
        git("fetch", "--quiet", "--no-tags", "--depth=1", "https://github.com/" + REPO + ".git", SHA)
        if git("rev-parse", "FETCH_HEAD").decode().strip() != SHA:
            raise ValueError("上游提交不符")
        return {k: git("cat-file", "blob", SHA + ":" + k) for k in paths}


def fetch(paths, request):
    if request is None:
        try:
            data = anonymous(paths)
        except (OSError, sp.SubprocessError) as exc:
            raise ValueError("匿名 Git 下载未完成，检查网络或在授权后使用 --github-cli") from exc
    else:
        data = {}
        for k in sorted(paths):
            response = request(f"/repos/{REPO}/contents/{k}?ref={SHA}")
            if not isinstance(response, dict) or response.get("encoding") != "base64":
                raise ValueError("固定版本下载不完整")
            data[k] = base64.b64decode(response["content"])
    for key in paths:
        if digest(data[key]) != FILES[key]:
            raise ValueError("固定版本文件校验失败 · " + key)
    return data


def smoke(parent):
    """Exercise only digest-verified helpers on synthetic data outside the user's repository."""
    parent = parent.resolve()
    for name in NAMES:
        verify(parent, name, True)
    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp).resolve()
        project = home / "fixture"
        project.mkdir()

        def run(*args, rc=0):
            result = sp.run(
                args,
                env=clean_env(home),
                cwd=project,
                stdin=sp.DEVNULL,
                capture_output=True,
                timeout=25,
            )
            if result.returncode != rc:
                raise ValueError("临时项目验收失败 · " + Path(args[1]).name)
            return result.stdout.decode().strip()

        def commit(label):
            run("git", "add", "plan.md", "answer.txt")
            run(
                "git",
                "-c",
                "user.name=Fixture",
                "-c",
                "user.email=fixture@localhost",
                "commit",
                "-qm",
                label,
            )
            return run("git", "rev-parse", "HEAD")

        run("git", "init", "--template=", "-q")
        plan = project / "plan.md"
        plan.write_text(
            "# Output Implementation Plan\n\n## Global Constraints\n\nLocal only.\n\n"
            "### Task 1: Set output\n\n- [ ] Write radar-ready to answer.txt\n\n"
            "### Task 2: Another task\n\n- [ ] Separate-action-712\n"
        )
        output = project / "answer.txt"
        output.write_text("todo\n")
        first = commit("fixture")
        executor = parent / "executing-plans/scripts"
        shared = parent / "subagent-driven-development/scripts"
        start = run("bash", executor / "task-start", plan, "1")
        brief = Path(start.splitlines()[0].removeprefix("brief: "))
        if not brief.resolve().is_relative_to(project) or not start.endswith("base: " + first):
            raise ValueError("任务起点校验失败")
        text = brief.read_text()
        if "radar-ready" not in text or "Separate-action-712" in text:
            raise ValueError("任务拆分失败")
        close = (
            "bash",
            executor / "task-done",
            plan,
            "1",
            first,
            "--",
            "grep",
            "-qx",
            "radar-ready",
            "answer.txt",
        )
        ledger = brief.parent / "progress.md"
        run(*close, rc=1)
        if ledger.exists() and "Task 1: complete" in ledger.read_text():
            raise ValueError("失败时误报完成")
        output.write_text("radar-ready\n")
        end = commit("complete")
        run(*close)
        if ledger.read_text().count("Task 1: complete") != 1:
            raise ValueError("完成记录异常")
        diff = project / "review.diff"
        run("bash", shared / "review-package", plan, first, end, diff)
        if "+radar-ready" not in diff.read_text():
            raise ValueError("审查包不含预期变更")
    return "临时 Git 项目通过任务拆分、失败拦截、成功记账及审查差异校验"


def prepare(stage, target, local, request):
    reused = inventory_state(local, target)
    missing = [name for name in NAMES if name not in reused]
    if not missing:
        return [], reused
    paths = {"LICENSE"} | {key for name in missing for key in files_for(name).values()}
    data = fetch(paths, request)
    records = []
    for name in NAMES:
        folder = stage / name
        folder.mkdir()
        for rel, key in dict(files_for(name), LICENSE="LICENSE").items():
            p = folder / rel
            p.parent.mkdir(exist_ok=True, parents=True)
            p.write_bytes((target / name / rel).read_bytes() if name in reused else data[key])
            if rel.startswith("scripts/") or rel.endswith(".sh"):
                p.chmod(0o755)
        verify(stage, name)
        if name in reused:
            continue
        entry = inspect(folder / "SKILL.md")
        if entry["name"] != name:
            raise ValueError("固定入口名称不符")
        records.append(
            dict(
                repo=REPO,
                path="skills/" + name,
                commit=SHA,
                name=name,
                license="MIT",
                free=True,
                dependencies_ok=True,
                test_ok=True,
                sha256=entry["sha256"],
                dependencies="固定版本 · " + ("、".join(EDGES[name]) or "无新增技能依赖"),
                role="root" if name == ROOT else "companion",
                requires=EDGES[name],
            )
        )
    result = smoke(stage)
    for rec in records:
        rec["test"] = "文件及许可哈希通过，整组" + result
    return records, reused
