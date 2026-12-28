---
name: xhs-ui-skill-watch
description: 在 macOS 上配置 Agent Reach 小红书渠道，检索 GitHub 总星榜、近 7 天获星榜、精选技能及小红书热门 UI 技能与免费设计工具，按 GitHub 来源及内容去重，检查依赖并生成报告。支持一次性只读检索、经授权的自动安装与 Codex 启动巡检。
---

# 小红书 UI 技能巡检

从本技能所在目录运行命令。只在用户要求发现、安装或巡检工具时使用。需要设计页面本身时使用相应设计技能。

## 按请求选择入口

- 只查 GitHub 总星数或增速时运行 `python3 -B scripts/watch.py github`。说明样本、统计日期和缺失情况。增速取 GitHub 官方历史的七个逐日计数之和，按 UTC 日期排除当天。不要推断缺失的星数。默认匿名。用户明确允许使用本机 GitHub CLI 时才加 `--github-cli`，不要获取或输出凭据。
- 只看精选时运行 `python3 -B scripts/watch.py picks`。精选包含 impeccable、hallmark、diagram-design、grill-me 和 humanizer。用户要求安装哪些就使用 `picks --only 名称 ... --install`。只有明确要求整套时使用 `picks --install`。读取精选报告，区分可用、重复、失败和跳过。用户未授权时只预览。
- 以上两个入口无需配置小红书。常规巡检报告自动附带双榜与精选，精选不自动批量安装。

## 首次配置

1. 运行 `python3 -B scripts/watch.py doctor`。需要 macOS、Python 3.9+、已登录的 Codex CLI 和 Agent Reach。检查 `codex exec --help` 是否支持 `--approve-for-me`。缺少依赖时参考 [安装说明](README.md)，已有可用安装应复用。
2. 用户授权接入小红书后运行 `agent-reach add xiaohongshu`。渠道可能复用浏览器的已有登录。用 `agent-reach check xiaohongshu --text` 检查，若需登录则执行 `agent-reach login xiaohongshu`，等待用户本人完成登录后再验证。不要索取密码、验证码、Cookie 或令牌。登录失效、验证、限流或服务异常时停止本轮。
3. 默认运行 `python3 -B scripts/watch.py once`。读取命令输出的报告。热度仅代表本轮可见的样本。没有正文、互动量或可核实来源时，不据此推荐安装。

## 模式和边界

- 用户明确要求这次安装时，运行 `python3 -B scripts/watch.py once --install`。它调用独立的 Codex CLI 任务，按 [审核规则](scripts/task.md) 核实来源、免费条件、仓库与文件指纹，检查依赖，完成离线验证和中文报告。若当前用户另有更窄限制，用只读模式并手工执行已授权的子集。
- 用户要求每次启动巡检时，运行 `python3 -B scripts/watch.py enable`。只有用户同时授权以后自动安装，才在 enable 后加 `--install`。告知用户任务会持久运行、授权安装模式会消耗 Codex 额度。用 `launchctl print "gui/$(id -u)/local.xhs-ui-skill-watch"` 验证注册。
- 用 `python3 -B scripts/watch.py disable` 停用此任务，保留报告和已装工具。不得修改同机的其他巡检任务。
- 用户查看结果时，读取 `~/.local/share/xhs-ui-skill-watch/最新报告.md`，区分已验证、跳过和无法确认的项。报告和运行目录属于用户私有数据，不得上传。
