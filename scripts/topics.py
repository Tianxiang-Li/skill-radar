"""Closed vocabulary keeps user input out of commands and search syntax."""

import re

# Display label, search terms, and evidence terms for notes and skill directories.
TOPICS = {
    "design": (
        "UI 设计",
        "UI design",
        r"(?<![a-z])ui(?![a-z])|\bux\b|design|frontend|界面|前端|审美|设计|配色|图标|impeccable|hallmark|figma",
    ),
    "dev": (
        "编程开发",
        "coding",
        r"coding|programming|code[- ]?review|debug|testing|developer|refactor|编程|开发|代码|调试|重构|单元测试|grill(ing|-me)",
    ),
    "office": (
        "办公文档",
        "pptx",
        r"office|slides?|presentation|ppt|excel|xlsx|word\b|docx|pdf|spreadsheet|办公|文档|演示|表格|幻灯片",
    ),
    "media": (
        "视频动效",
        "video",
        r"video|animation|remotion|motion[- ]|ffmpeg|视频|动效|剪辑|动画|字幕",
    ),
    "writing": (
        "写作创作",
        "writing",
        r"writ(ing|er)|copywriting|humanizer|editing|写作|文案|润色|去AI味|改稿",
    ),
    "data": (
        "数据研究",
        "research",
        r"data[- ]?(analysis|science|viz)|analytics|research|sql\b|数据|分析|调研|研究|论文|文献",
    ),
    "automation": (
        "自动化效率",
        "automation",
        r"automation|workflow|productivity|automate|自动化|工作流|提效|效率|grill(ing|-me)",
    ),
    "career": (
        "求职成长",
        "resume",
        r"career|resume|interview|job[- ]?(search|hunt)|求职|简历|面试|职场|职业|谈薪",
    ),
}
ALL = tuple(TOPICS)


def parse(values):
    if not values:
        raise ValueError("请选择分类")
    lookup = {label.lower(): key for key, (label, _, _) in TOPICS.items()}
    lookup.update(
        {
            "ui设计": "design",
            "编程": "dev",
            "研究": "data",
            "动效": "media",
            "效率": "automation",
            "简历": "career",
            "ui": "design",
            "开发": "dev",
            "办公": "office",
            "写作": "writing",
            "视频": "media",
            "数据": "data",
            "自动化": "automation",
            "求职": "career",
        }
    )
    keys = [lookup.get(k, k) for v in values for k in re.split("[,，]", v.strip().lower())]
    if keys in (["all"], ["全部"]):
        return ALL
    if any(k not in TOPICS for k in keys):
        raise ValueError("分类无效，请运行 categories 查看可用选项")
    return tuple(dict.fromkeys(keys))


def matches(text, keys):
    return [key for key in keys if re.search(TOPICS[key][2], text, re.I)]


def label(keys):
    return "、".join(TOPICS[key][0] for key in keys)


def searches(keys):
    return [TOPICS[key][0] + " AI Skills" for key in keys]


def github_queries(keys, since):
    if set(keys) == set(ALL):
        return [
            "topic:agent-skills",
            "topic:claude-skills",
            '"codex" "skills" in:name,description',
            f"topic:agent-skills created:>={since}",
        ]
    base = ['"skill" ' + TOPICS[k][1] + " in:name,description" for k in keys]
    if len(keys) <= 2:
        extra = [f"{q} created:>={since}" for q in base]
        if len(keys) == 1:
            extra.extend(
                [
                    f"topic:agent-skills {TOPICS[keys[0]][1]}",
                    f'"skills" {TOPICS[keys[0]][0][:2]} in:name,description',
                ]
            )
        return base + extra
    return base
