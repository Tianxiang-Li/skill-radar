"""Validate reviewed packages, then copy without overwriting an existing skill."""

import base64
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import companions
import github_rank
import plan_bundle
import purpose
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


RECEIPT = (
    "name",
    "repo",
    "path",
    "commit",
    "license",
    "dependencies",
    "test",
    "sha256",
    "role",
    "requires",
)
FAILURES = (
    KeyError,
    TypeError,
    AttributeError,
    ValueError,
    OSError,
    RuntimeError,
    subprocess.SubprocessError,
)


def contents(folder):
    result = {}
    for path in folder.rglob("*"):
        if path.is_symlink() or not (path.is_file() or path.is_dir()):
            raise ValueError("副本包含链接或特殊文件")
        if path.is_file():
            result[path.relative_to(folder).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def transaction(records, stage, local, target, after=None):
    """Stage every sibling before activation. Roll back only our unchanged copies on errors."""
    allowed = {(canon(r["repo"]), r["path"], r["license"]) for r in records}
    target.mkdir(parents=True, exist_ok=True)
    known = list(local)
    completed = []
    with tempfile.TemporaryDirectory(dir=target, prefix=".skill-radar-set-") as tmp:
        prepared = Path(tmp)
        for rec in records:
            publish(stage / rec["name"], rec, allowed, known, prepared)
        try:
            for rec in records:
                name = rec["name"]
                dest = target / name
                if dest.exists() or dest.is_symlink():
                    raise ValueError("安装目标已存在 · " + name)
                before = contents(prepared / name)
                (prepared / name).rename(dest)
                completed.append((dest, before))
                if contents(dest) != before:
                    raise ValueError("安装副本异常")
            if after:
                after(target)
        except BaseException:
            for dest, before in reversed(completed):
                if dest.is_dir() and not dest.is_symlink() and contents(dest) == before:
                    dest.rename(prepared / dest.name)
            raise
    local[:] = known


def reviewed(record, entry, stage, target, request):
    packages, edges = companions.graph(record, stage)
    for rec in packages:
        validate(stage / rec["name"], rec, {(canon(rec["repo"]), rec["path"], rec["license"])}, [])
    text = (stage / record["name"] / "SKILL.md").read_text()
    if any(purpose.forward((stage / r["name"] / "SKILL.md").read_text()) for r in packages):
        raise ValueError("纯转调入口尚未解析，不单独安装")
    tags, basis = purpose.entry(record["name"], text)
    if (
        basis != "关键词"
        and entry.get("categories")
        and not set(tags).intersection(entry["categories"])
    ):
        raise ValueError("入口实际用途与兴趣不符")
    if canon(record["repo"]) == plan_bundle.REPO and record["path"] == "skills/writing-plans":
        raise ValueError(
            "实施计划需走固定版本配套测试，请指定 picks --categories dev --only writing-plans"
        )
    if len(packages) > 1:
        companions.check_origin(request, record, packages, stage)
    pending, reused = [], []
    for rec in packages:
        name = rec["name"]
        rec.update(requires=edges[name], role="root" if rec is record else "companion")
        dest = target / name
        if rec is not record and dest.is_dir() and not dest.is_symlink():
            existing = contents(dest)
            existing.pop(".skill-radar.json", None)
            if existing != contents(stage / name):
                raise ValueError("配套技能副本冲突 · " + name)
            reused.append(name)
        else:
            pending.append(rec)
    return pending, reused, edges


def execute(work, entries, local, review, request, limit, target=None, published=None):
    target = target or Path.home() / ".codex/skills"
    stage = work / "stage"
    stage.mkdir()
    report, installed, queue, plans = [], [], [], []
    accepted = set()

    def save():
        for name, rows in (("installed", installed), ("dependencies", plans)):
            pending = work / (name + ".partial")
            with pending.open("x", encoding="utf-8") as out:
                json.dump(rows, out, ensure_ascii=False, indent=2)
            pending.replace(work / (name + ".json"))

    def reject(entry, exc):
        reason = str(exc) if type(exc) == ValueError else type(exc).__name__
        report.append(f"- 跳过 {entry['repo']} · {reason}")
        plans.append(dict(repo=entry["repo"], status="blocked", reason=reason))

    def apply(entry, root, records, reused, edges, after=None):
        slug = canon(entry["repo"])
        if slug in accepted or len(accepted) >= limit:
            raise ValueError("主项重复或超出本轮上限")
        keep = [{k: r[k] for k in RECEIPT} for r in records]
        if records:
            transaction(records, stage, local, target, after)
        accepted.add(slug)
        installed.extend(keep)
        plans.append(
            dict(
                repo=entry["repo"],
                root=root,
                status="installed" if records else "existing",
                requires=edges,
                reused=reused,
                added=[r["name"] for r in keep],
            )
        )
        if published is not None:
            published.extend(r for r in keep if r["role"] == "root")
        if reused:
            report.append("- 核验后复用 · " + "、".join(reused))
        for r in keep:
            role = "配套" if r["role"] == "companion" else "主项"
            detail = r["test"] if role == "主项" else "整组核验通过"
            report.append(
                f"- 已安装 {r['name']}（{role}） · {r['repo']} @ {r['commit'][:9]} · {r['license']} · {r['dependencies']} · {detail}"
            )
        if after and records:
            report.append("- 安装后已用目标目录副本第二次通过临时 Git 项目联测。")

    save()
    for e in entries[:limit]:
        try:
            if (
                canon(e["repo"]) == plan_bundle.REPO
                and "skills/writing-plans" in e["paths"]
                and (e.get("focus") in (None, "skills/writing-plans") and "dev" in e["categories"])
            ):
                if e["license"] != "MIT":
                    raise ValueError("许可与固定版本不一致")
                get = None if request is github_rank.get else request
                records, reused = plan_bundle.prepare(stage, target, local, get)
                apply(e, plan_bundle.ROOT, records, reused, plan_bundle.EDGES, plan_bundle.smoke)
            else:
                record = locked(e, stage, request)
                if record:
                    record.update(role="root", requires=[])
                    apply(e, record["name"], [record], [], {record["name"]: []})
                else:
                    queue.append(e)
        except FAILURES as exc:
            reject(e, exc)
        save()
    if queue:
        (work / "selected.json").write_text(json.dumps(queue, ensure_ascii=False))
        (work / "inventory.json").write_text(json.dumps(local, ensure_ascii=False))
        try:
            details = review(work)
            result = work / "review.json"
            if not result.is_file() or result.is_symlink() or result.stat().st_size > 160000:
                raise RuntimeError("缺少审核结果")
            records = json.loads(result.read_text())
            if not isinstance(records, list):
                raise RuntimeError("审核结果格式异常")
            report.append("### Codex 审核意见\n\n" + details)
        except FAILURES:
            if not installed:
                raise RuntimeError("未完成 Codex 审核，请检查登录和运行环境")
            report.append("未完成其他候选的 Codex 审核。")
            records = []
        for record in records[: len(queue)]:
            e = None
            try:
                e = next(
                    (
                        candidate
                        for candidate in queue
                        if canon(candidate["repo"]) == canon(record["repo"])
                        and record["path"] in candidate["paths"]
                        and record["license"] == candidate["license"]
                    ),
                    None,
                )
                if e is None:
                    raise ValueError("未授权的仓库、目录或许可")
                pending, reused, edges = reviewed(record, e, stage, target, request)
                apply(e, record["name"], pending, reused, edges)
            except FAILURES as exc:
                reject(e or {"repo": "非候选"}, exc)
            save()
    save()
    if installed:
        report.append("安装目录位于 ~/.codex/skills/ 下的同名子目录。")
    return "\n".join([f"## 安装核验 · 新增 {len(installed)} 项", *report])
