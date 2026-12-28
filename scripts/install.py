"""Validate reviewed packages, then copy without overwriting an existing skill."""

import base64
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

from inventory import inspect
from radar import FREE, canon, duplicate, folder

# Reviewed text-only releases. Never substitute HEAD for a locked version.
LOCK = {
    ("blader/humanizer", "."): (
        "humanizer",
        "bff6e07d4865aec6260a0e60e04fce6c420db92a",
        {
            "SKILL.md": "c9eeeb780531b412312b4649be974920306daa8676568e1be7ba7fddf33cb5d5",
            "LICENSE": "4ac4810254ab36d45419141aeb8e69bf50652cfafe5b2dab947d06d44e5cbf96",
        },
    )
}


def validate(root, record, allowed, local):
    name, repo, path = (record[k] for k in ("name", "repo", "path"))
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", name) or not re.fullmatch(
        r"[a-f0-9]{40}", record["commit"]
    ):
        raise ValueError("名称或版本不合规")
    if (canon(repo), path, record["license"]) not in allowed or record["license"] not in FREE:
        raise ValueError("超出候选范围或许可未确认")
    if any(record[k] is not True for k in ("free", "dependencies_ok", "test_ok")):
        raise ValueError("未通过免费、依赖或功能验证")
    if any(not isinstance(record[k], str) or not record[k].strip() for k in ("dependencies", "test")):
        raise ValueError("缺少测试详情")
    if not root.is_dir() or root.is_symlink() or root.parent.is_symlink():
        raise ValueError("暂存路径异常")
    total = 0
    for p in root.rglob("*"):
        if p.is_symlink() or (not p.is_dir() and not p.is_file()):
            raise ValueError("拒绝链接或特殊文件")
        if p.name in (".git", ".env", ".skill-radar.json", ".venv", "node_modules") or (
            p.name == "SKILL.md" and p.parent != root
        ):
            raise ValueError("发现额外入口或环境文件")
        total += p.stat().st_size
        if total > 32 * 1024 * 1024:
            raise ValueError("包体过大，转人工审核")
    md = root / "SKILL.md"
    if not (root / "LICENSE").is_file() or not (root / "LICENSE").stat().st_size:
        raise ValueError("缺少许可文件")
    text = md.read_text(encoding="utf-8")
    header, sep, body = text.replace("\r\n", "\n").partition("\n---\n")
    if not (
        header.startswith("---\n")
        and sep
        and body.strip()
        and re.search(r"(?m)^description:[ \t]*\S", header)
        and re.search(r"(?m)^name:[ \t]*" + re.escape(name) + r"[ \t]*$", header)
    ):
        raise ValueError("技能入口无效")
    item = inspect(md)
    if item["sha256"] != record["sha256"]:
        raise ValueError("文件与审查版本不符")
    reason = duplicate(repo, path, name, local, item["body"])
    if reason:
        raise ValueError(reason)
    return dict(item, source=[repo, path])


def publish(root, record, allowed, local, target):
    item = validate(root, record, allowed, local)
    dest = target / item["name"]
    target.mkdir(parents=True, exist_ok=True)
    # A hidden temporary sibling keeps partial downloads out of the skills directory.
    with tempfile.TemporaryDirectory(dir=target, prefix=".skill-radar-") as tmp:
        copy = Path(tmp) / "package"
        shutil.copytree(root, copy, symlinks=True)
        if validate(copy, record, allowed, local) != item:
            raise ValueError("安装副本校验失败")
        marker = {k: record[k] for k in ("repo", "path", "commit", "sha256")}
        (copy / ".skill-radar.json").write_text(json.dumps(marker))
        if dest.exists() or dest.is_symlink():
            raise FileExistsError("同名目录已存在")
        copy.rename(dest)
    local.append(item)


def locked(entry, stage, request):
    repo = canon(entry["repo"])
    if len(entry["paths"]) != 1 or entry["license"] != "MIT":
        return None
    path = entry["paths"][0]
    key = (repo, folder(path))
    if key not in LOCK:
        return None
    name, commit, hashes = LOCK[key]
    root = stage / name
    root.mkdir(parents=True)
    for f, digest in hashes.items():
        data = request(f"/repos/{repo}/contents/{f}?ref={commit}")
        raw = base64.b64decode(data["content"])
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError("固定版本校验失败")
        (root / f).write_bytes(raw)
    text = (root / "SKILL.md").read_text()
    if (
        "license: MIT" not in text
        or "# Humanizer" not in text
        or "MIT License" not in (root / "LICENSE").read_text()
    ):
        raise ValueError("入口检查失败")
    return dict(
        repo=entry["repo"],
        path=path,
        name=name,
        license="MIT",
        free=True,
        commit=commit,
        sha256=hashes["SKILL.md"],
        dependencies_ok=True,
        dependencies="纯文本，无外部运行依赖",
        test_ok=True,
        test="固定版本双文件校验、指令入口与安装副本读取通过，不含模型输出质量测试",
    )


def execute(work, entries, local, review, request, limit, target=None, published=None):
    target = target or Path.home() / ".codex/skills"
    allowed = {(canon(e["repo"]), p, e["license"]) for e in entries[:limit] for p in e["paths"]}
    stage = work / "stage"
    stage.mkdir()
    report, installed, queue = [], [], []
    accepted = set()

    def accept(record):
        try:
            if len(installed) >= limit:
                return
            name = record["name"]
            if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,63}", name):
                raise ValueError("非法名称")
            slug = canon(record["repo"])
            if slug in accepted:
                raise ValueError("本轮已从该仓库安装过技能")
            publish(stage / name, record, allowed, local, target)
            accepted.add(slug)
            keep = {
                k: record[k]
                for k in ("name", "repo", "path", "commit", "license", "dependencies", "test", "sha256")
            }
            installed.append(keep)
            if published is not None:
                published.append(keep)
            (work / "installed.json").write_text(json.dumps(installed, ensure_ascii=False))
            report.append(
                f"- 已安装 {name} · {keep['repo']} @ {keep['commit'][:9]} · "
                f"{keep['license']} · {keep['dependencies']} · {keep['test']}"
            )
        except (KeyError, TypeError, AttributeError, ValueError, OSError) as exc:
            reason = str(exc) if type(exc) == ValueError else type(exc).__name__
            report.append(f"- 跳过，安装校验未通过 · {reason}")

    (work / "installed.json").write_text("[]")
    for e in entries[:limit]:
        try:
            record = locked(e, stage, request)
        except (OSError, TypeError, KeyError, ValueError, RuntimeError, subprocess.SubprocessError):
            report.append(f"- {e['repo']} 固定版本下载或校验失败，未安装")
            continue
        if record:
            accept(record)
        else:
            queue.append(e)
    if queue:
        (work / "selected.json").write_text(json.dumps(queue, ensure_ascii=False))
        (work / "inventory.json").write_text(json.dumps(local, ensure_ascii=False))
        try:
            details = review(work)
        except (RuntimeError, OSError, subprocess.SubprocessError):
            if not installed:
                raise
            details = "未完成其他候选的 Codex 审核。请检查 CLI 登录与运行环境。"
            return "\n".join([f"## 安装核验 · 新增 {len(installed)} 项", *report, details])
        result = work / "review.json"
        if not result.is_file() or result.is_symlink() or result.stat().st_size > 60000:
            raise RuntimeError("缺少审核结果")
        records = json.loads(result.read_text())
        if not isinstance(records, list):
            raise ValueError("审核结果格式异常")
        report.append("### Codex 审核意见\n\n" + details)
        allowed = {(canon(e["repo"]), p, e["license"]) for e in queue for p in e["paths"]}
        for record in records[: len(queue)]:
            accept(record)
    if installed:
        report.append("安装目录位于 ~/.codex/skills/ 下的同名子目录。")
    return "\n".join([f"## 安装核验 · 新增 {len(installed)} 项", *report])
