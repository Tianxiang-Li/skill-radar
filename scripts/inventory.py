import hashlib
import json
import os
import re
from pathlib import Path

h = Path.home()


def inspect(p):
    raw = p.read_bytes()
    body = raw.decode("utf8", "replace").replace("\r\n", "\n")
    name = re.search(r"^name:\s*([^\n]+)", body[:3000], re.MULTILINE)
    name = name[1].strip().strip("\"'") if name else p.parent.name
    norm = re.sub(r"\s+", " ", re.sub(r"\A---\n.*?\n---\n", "", body, flags=re.DOTALL)).strip()
    return dict(
        name=name, sha256=hashlib.sha256(raw).hexdigest(), body=hashlib.sha256(norm.encode()).hexdigest()
    )


def inventory():
    lookup = {}
    lock = h / ".agents/.skill-lock.json"
    if lock.is_file():
        for k, v in json.loads(lock.read_text()).get("skills", {}).items():
            if v.get("sourceType") == "github":
                repo = str(v.get("source", ""))
                path = str(v.get("skillPath", ""))
                if re.fullmatch(r"[\w.-]+/[\w.-]+", repo) and not path.startswith("/"):
                    lookup[k] = [repo, path]
    items = []
    roots = [
        h / ".codex/skills",
        h / ".agents/skills",
        h / ".codex/plugins/cache",
        h / ".claude/skills",
    ]
    for root in roots:
        for cur, ds, fs in os.walk(root):
            ds[:] = [d for d in ds if d not in (".git", ".venv", "node_modules", "__pycache__")]
            for name in list(ds):
                if (Path(cur) / name).is_symlink() and (Path(cur) / name / "SKILL.md").is_file():
                    fs.append(name + "/SKILL.md")
            for f in fs:
                if Path(f).name != "SKILL.md":
                    continue
                p = Path(cur) / f
                if not p.is_file():
                    continue
                fields = inspect(p)
                name = fields["name"]
                source = lookup.get(name, []) if root in roots[:2] else []
                git = p.parent / ".git/config"
                if git.is_file():
                    m = re.search(r"github\.com[:/]([\w.-]+/[\w.-]+)", git.read_text())
                    if m:
                        source = [m[1].removesuffix(".git"), ""]
                marker = p.parent / ".skill-radar.json"
                if marker.is_file() and not marker.is_symlink() and marker.stat().st_size < 8192:
                    try:
                        record = json.loads(marker.read_text())
                        if record["sha256"] == fields["sha256"] and all(
                            isinstance(record[k], str) for k in ("repo", "path")
                        ):
                            source = [record["repo"], record["path"]]
                    except (ValueError, TypeError, KeyError):
                        pass
                items.append(
                    {
                        **fields,
                        "path": str(p.relative_to(h)),
                        "source": source,
                    }
                )
    return items
