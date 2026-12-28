"""Selected projects, independent of any social ranking."""

import plan_bundle

CATEGORIES = {
    "impeccable": ("design",),
    "hallmark": ("design",),
    "diagram-design": ("design", "office", "dev"),
    "grill-me": ("dev", "automation"),
    "humanizer": ("writing",),
    "writing-plans": ("dev",),
}

CATALOG = {
    "impeccable": (
        "pbakaus/impeccable",
        ".agents/skills/impeccable",
        "页面审查与改进",
        "Apache-2.0",
        "核验同版本平台引擎及 SHA-256，离线 detect 测试，不注册 hooks，不启用遥测",
    ),
    "hallmark": (
        "Nutlope/hallmark",
        "skills/hallmark",
        "页面视觉设计",
        "MIT",
        "Node 18+，运行 refcheck 和 sloplint。渲染用局部 puppeteer-core 和 Chrome，照片另核许可",
    ),
    "diagram-design": (
        "cathrynlavery/diagram-design",
        "skills/diagram-design",
        "架构图和流程图",
        "MIT",
        "独立 Python 环境运行 self_check 和 verify_geometry，用 Playwright Chromium 验证 PNG、PDF 导出",
    ),
    "grill-me": (
        "mattpocock/skills",
        "skills/productivity/grilling",
        "追问需求与设计决策",
        "MIT",
        "安装实际入口 grilling，grill-me 是别名。已有 grilling 时跳过。用虚构需求验证追问",
    ),
    "humanizer": (
        "blader/humanizer",
        ".",
        "英文文案润色",
        "MIT",
        "核对引用，用虚构英文段落测试，保留数字和事实",
    ),
    "writing-plans": (
        "obra/superpowers",
        "skills/writing-plans",
        "将软件需求拆成可执行的开发任务",
        "MIT",
        "核对共享脚本，用临时 Git 项目验证任务提取、测试和审查包",
    ),
}


def candidates(names, inventory):
    entries = []
    for name in dict.fromkeys(names or CATALOG):
        repo, path, use, license_id, check = CATALOG[name]
        aliases = {name, path.split("/")[-1]} - {"."}
        for item in [] if name == plan_bundle.ROOT and plan_bundle.repair(inventory) else inventory:
            src = item.get("source") or ["", ""]
            folder = src[1].removesuffix("SKILL.md").strip("/")
            if item["name"].lower() in aliases or (
                src[0].lower().removesuffix(".git") == repo.lower()
                and (folder in ("", ".", path) or folder.split("/")[-1] in aliases)
            ):
                break
        else:
            entries.append(
                dict(name=name, repo=repo, path=path, purpose=use, license=license_id, check=check)
            )
    return entries


def preview(names, entries):
    pending = {x["name"] for x in entries}
    lines = ["## 精选清单（独立推荐，不计入热度）", ""]
    for name in dict.fromkeys(names or CATALOG):
        repo, _, use, license_id, _ = CATALOG[name]
        state = "待审核" if name in pending else "检测到同名或同源，跳过"
        if name == plan_bundle.ROOT and name in pending:
            state = "待核验开发计划及配套 · " + "、".join(plan_bundle.NAMES[:-1])
        lines.append(f"- [{name}](https://github.com/{repo}) · {use} · {license_id} · {state}")
    return "\n".join(lines)
