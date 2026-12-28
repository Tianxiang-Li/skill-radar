"""Plan bounded, same-release dependency sets. Treat every upstream declaration as data."""

import hashlib
import re
from pathlib import PurePosixPath

NAME = r"[a-z0-9][a-z0-9-]{0,63}"
MAX_PACKAGES = 12


def order(root, edges):
    """Depth-first postorder, including shared transitive dependencies just once."""
    visiting = set()
    result = []

    def visit(name):
        if not isinstance(name, str) or not re.fullmatch(NAME, name) or name not in edges:
            raise ValueError("配套技能缺失或名称不合规")
        if name in visiting:
            raise ValueError("配套技能循环依赖")
        if name in result:
            return
        if len(visiting) + len(result) >= MAX_PACKAGES:
            raise ValueError("依赖数量超出上限")
        visiting.add(name)
        for dep in edges[name]:
            visit(dep)
        visiting.remove(name)
        result.append(name)

    visit(root)
    return result


def requirements(text, namespace, available):
    """Accept explicit sibling requirements only. Examples and optional mentions cannot grant scope."""
    text = text.replace("\r\n", "\n")
    header, _, body = text.partition("\n---\n")
    groups = []
    for m in re.finditer(
        r"(?m)^[ \t]*requires-skills:[ \t]*([^\n]*)(?:\n((?:[ \t]*- +[^\n]+\n?)+))?", header
    ):
        value = m[1].strip()
        if value.startswith("[") and value.endswith("]"):
            value = value[1:-1]
        items = value.split(",") if value else [x.strip()[2:] for x in (m[2] or "").splitlines()]
        if not items:
            raise ValueError("无法解析配套声明")
        for item in items:
            groups.append([item.strip().strip("'\"")])
    fenced = False
    for line in body.splitlines():
        if re.match(r"^\s*(?:~~~|" + chr(96) * 3 + ")", line):
            fenced = not fenced
            continue
        if fenced:
            continue
        line = line.replace("**", "").replace(chr(96), "").strip()
        m = re.match(
            r"^(?:[-*>]\s*)?(?:REQUIRED SUB-SKILL|Required skill):\s*(?:(?:use|load)\s+)?(.+)",
            line,
            re.I,
        )
        if not m:
            continue
        ref = rf"(?:{NAME}:)?{NAME}"
        match = re.fullmatch(rf"({ref}(?:\s+or\s+{ref})*)[.,]?", m[1])
        if not match:
            raise ValueError("配套声明不明确，需人工核对")
        groups.append(re.split(r"\s+or\s+", match[1]))
    needed = []
    for group in groups:
        choices = []
        for item in group:
            prefix, sep, name = item.rpartition(":")
            if (sep and prefix != namespace) or not re.fullmatch(NAME, name):
                raise ValueError("禁止跨来源或路径形式的配套声明")
            choices.append(name)
        hit = next((x for x in choices if x in available), None)
        if not hit:
            raise ValueError("缺少有测试记录的配套技能")
        needed.append(hit)
    return list(dict.fromkeys(needed))


def check_origin(request, root, packages, stage):
    """The reviewer may recommend siblings, but never choose another source or modify upstream files."""
    repo = root["repo"]
    if not re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", repo):
        raise ValueError("仓库路径异常")
    commit = root["commit"]
    if not re.fullmatch(r"[0-9a-f]{40}", commit):
        raise ValueError("缺少固定提交")
    parent = request(f"/repos/{repo}/git/commits/{commit}")
    if not isinstance(parent, dict) or parent.get("sha") != commit:
        raise ValueError("无法核实上游提交")
    tree_id = parent["tree"]["sha"]
    if not re.fullmatch(r"[0-9a-f]{40}", tree_id):
        raise ValueError("文件树异常")
    tree = request(f"/repos/{repo}/git/trees/{tree_id}?recursive=1")
    if not isinstance(tree, dict) or tree.get("truncated") or tree.get("sha") != tree_id:
        raise ValueError("无法确认配套来源文件树")
    if len(tree.get("tree", [])) > 100000:
        raise ValueError("上游文件树超出校验范围")
    files = {
        x["path"]: x["sha"]
        for x in tree["tree"]
        if x.get("type") == "blob" and x.get("mode") in ("100644", "100755")
    }
    if not files.get("LICENSE"):
        raise ValueError("无法核实共同许可")
    for rec in packages:
        path = PurePosixPath(rec["path"])
        if path.is_absolute() or ".." in path.parts:
            raise ValueError("配套目录异常")
        folder = stage / rec["name"]
        for p in folder.rglob("*"):
            if p.is_dir():
                continue
            rel = p.relative_to(folder).as_posix()
            src = "LICENSE" if rel == "LICENSE" else str(path / rel)
            data = p.read_bytes()
            blob = hashlib.sha1(b"blob " + str(len(data)).encode() + b"\0" + data).hexdigest()
            if files.get(src) != blob:
                raise ValueError("配套文件与固定提交不一致")


def graph(root, stage):
    """Resolve only explicitly required, reviewed siblings in the same repository."""
    children = root.get("companions", [])
    if not isinstance(children, list) or len(children) >= MAX_PACKAGES:
        raise ValueError("配套审核记录异常")
    index = {}
    for rec in [root, *children]:
        name = rec["name"]
        if not re.fullmatch(NAME, name) or name in index:
            raise ValueError("重复或非法配套名")
        if rec is not root:
            if any(rec[k] != root[k] for k in ("repo", "commit", "license")) or rec.get("companions"):
                raise ValueError("配套技能必须与主项同一来源、提交和许可")
            expected = str(PurePosixPath(root["path"]).parent / name)
            if root["path"] == "." or rec["path"] != expected:
                raise ValueError("配套技能不在同级目录")
        index[name] = rec
    edges = {}
    for name, rec in index.items():
        file = stage / name / "SKILL.md"
        if (
            stage.is_symlink()
            or file.parent.is_symlink()
            or file.is_symlink()
            or file.stat().st_size > 1024 * 1024
        ):
            raise ValueError("无法安全读取入口")
        edges[name] = requirements(file.read_text(), root["repo"].split("/")[-1].lower(), index)
    names = order(root["name"], edges)
    if set(names) != set(index):
        raise ValueError("发现未声明的额外配套技能")
    return [index[n] for n in names], edges
