"""Classify each entry by intended result, not by the first substring in a repo."""

import re

import topics

# Strong output/context phrases beat general activities such as writing, design and editing.
INTENT = {
    "career": r"résumé|\bresume\b|cover letter|job (?:application|search)|求职|简历|面试准备",
    "media": r"video (?:editing|production|animation)|edit (?:a )?video|motion graphics|视频剪辑|视频动效",
    "dev": r"before touching code|implement(?:ation)? plans?|writing (?:plans|skills|tests|code)|"
    r"software (?:design|implementation|development)|code review|test driven development|"
    r"executing plans|git worktrees?|debugging|create (?:new )?(?:agent )?skills|"
    r"开发计划|编写测试|实施代码|软件设计|代码实现|代码审查",
    "design": r"ui design|user interface|design system|figma|界面设计|设计系统",
    "office": r"slide deck|powerpoint|excel workbook|演示文稿|电子表格",
    "data": r"data analysis|research papers?|sql quer(?:y|ies)|数据分析|文献检索",
    "automation": r"workflow automation|automate workflows?|工作流自动化|批量处理",
    "writing": r"copywriting|marketing copy|humanizer|article writing|write (?:a |an )?(?:blog|article|novel)|"
    r"(?:rewrite|edit) prose|文案润色|撰写文章|小说创作",
}


def intent(name, description=""):
    for field, text in (("用途", description), ("任务", name)):
        text = re.sub(r"[-_/.\s]+", " ", text.lower())
        for key, pattern in INTENT.items():
            match = re.search(pattern, text)
            if match:
                return [key], field + " · " + match[0]
    return topics.matches(name + " " + description, topics.ALL), "关键词"


def description(text):
    # Read inert scalar frontmatter only. Never construct YAML objects.
    heading = text[:8192].replace("\r\n", "\n").split("\n---\n", 1)[0]
    if not heading.startswith("---\n"):
        return ""
    m = re.search(r"(?m)^description:[ \t]*([^\n]*(?:\n[ \t]+[^\n]*)*)", heading)
    return " ".join(m[1].split())[:650] if m else ""


def entry(name, text):
    return intent(name, description(text))


def classify(repo, desc, groups, keys, lookup):
    """Scope an umbrella repository to relevant entry paths before attaching popularity."""
    chosen = {}
    by_repo = topics.matches(repo + " " + desc, keys)
    all_topics = set(keys) == set(topics.ALL)
    for blob, aliases in groups.items():
        path = aliases[0]
        name = path.split("/")[-1] if path != "." else repo.split("/")[-1]
        detail = ""
        if re.search(r"(?i)writ(?:ing|er)|editing|design|plans?|开发计划", name):
            detail = description(lookup(blob))
        tags, why = intent(name, detail)
        if not tags:
            tags = topics.matches(" ".join(aliases), topics.ALL)
        if not tags and (len(groups) == 1 or all_topics):
            tags = by_repo
            why = "仓库说明"
        if all_topics or set(keys).intersection(tags):
            chosen[path] = dict(tags=tags, basis=why)
    return chosen


def forward(text):
    """Recognize a pure tool redirect, never an arbitrary instruction or a URL."""
    body = text.replace("\r\n", "\n").partition("\n---\n")[2].strip()
    hit = re.fullmatch(r"""Call the Skill tool with (["'])([a-z0-9][a-z0-9-]{0,63})\1\.?""", body)
    return hit[2] if hit else None


def redirects(grouped, sizes, lookup, keys):
    """Fold direct sibling forwards into their destination before attaching metrics."""
    by_path = {a: k for k, aliases in grouped.items() for a in aliases}
    redirects = {}
    for blob, aliases in grouped.items():
        path = aliases[0]
        if path == "." or len(aliases) != 1:
            continue
        prefix, _, name = path.rpartition("/")
        if sizes.get(blob, 0) not in range(1, 421):
            continue
        if not topics.matches(name, keys) and set(keys) != set(topics.ALL):
            continue
        dest = forward(lookup(blob))
        if not dest:
            continue
        target = by_path.get((prefix + "/" if prefix else "") + dest)
        if target and target != blob:
            redirects[blob] = target
    for source, target in redirects.items():
        if target not in redirects and target in grouped:
            grouped[target].extend(grouped.pop(source))
