# 小红书 UI 技能巡检

[![License: MIT](https://img.shields.io/badge/License-MIT-206944.svg)](LICENSE)

**想知道小红书推荐的 UI 技能里，哪些值得装、哪些电脑上已经有了？** 这个 macOS 版 Codex Skill 会读取相关推荐笔记，按点赞和收藏整理候选。你可以只看清单，也可以让 Codex 核对 GitHub 来源、排除重复项、检查依赖并安装免费项目。

[GitHub 双榜](#github-双榜) · [首次安装](#安装) · [查看报告示例](#运行一次会得到什么) · [开启自动巡检](#每次启动时运行) · [排查问题](#常见问题)

## 不登录小红书也能用

先按下方[安装步骤](#安装)克隆仓库，进入技能目录。查看精选清单或 GitHub 榜单只需要 Python 3.9+。安装模式另需已登录的 Codex CLI，会消耗 Codex 额度。

### 精选技能

在 Codex 中说「用 $xhs-ui-skill-watch 给我看精选清单，只安装我还没有的 Hallmark 和 Diagram Design，检查依赖并测试」。也可以在终端选择。

```sh
python3 -B scripts/watch.py picks
python3 -B scripts/watch.py picks --only hallmark diagram-design --install
```

| 名称 | 用处 | 免费许可与检查 |
|---|---|---|
| [impeccable](https://github.com/pbakaus/impeccable) | 审查现有页面 | Apache-2.0，核验本机引擎并离线检查，不注册钩子 |
| [hallmark](https://github.com/Nutlope/hallmark) | 设计新页面 | MIT，检查参考文件和渲染，照片另核许可 |
| [diagram-design](https://github.com/cathrynlavery/diagram-design) | 架构图和流程图 | MIT，检查布局和 PNG、PDF 导出 |
| [grill-me](https://github.com/mattpocock/skills) | 通过追问厘清需求 | MIT，检查实际入口 grilling，已有同功能插件时跳过 |
| [humanizer](https://github.com/blader/humanizer) | 润色英文文案 | MIT，用示例检查是否保留事实与数字 |

`picks --install` 会把全部五项交给 Codex 逐项审核，只有满足免费、去重、安全和依赖条件的项目才会安装。可用 `--only` 限定范围。精选属于维护者推荐，不计入小红书或 GitHub 热度。查看 `~/.local/share/xhs-ui-skill-watch/精选报告.md` 了解跳过原因。

### GitHub 双榜

只查榜时，安装 Git 和 Python 3.9+ 后即可运行。无需小红书、Agent Reach、Codex 登录或 GitHub 令牌。首次使用可以在终端执行以下命令。

```sh
mkdir -p ~/.codex/skills
git clone --depth 1 https://github.com/Tianxiang-Li/xhs-ui-skill-watch.git ~/.codex/skills/xhs-ui-skill-watch
cd ~/.codex/skills/xhs-ui-skill-watch
python3 -B scripts/watch.py github
```

已有 Git 安装且没有本地修改时，在仓库目录运行 `git pull --ff-only` 后重新查榜。单独查榜只读。终端会显示两份前五名单和当轮报告路径。最新榜单在 `~/.local/share/xhs-ui-skill-watch/GitHub榜单.md`。常规巡检、启动巡检也会把双榜附在各自的报告里。

**两个榜单怎么读**

| 榜单 | 统计方式 | 适合了解 |
|---|---|---|
| 总星榜 | 按搜索返回的仓库 Star 总数排序 | 哪些仓库长期受到关注 |
| 增速榜 | 按 [GitHub 官方星数历史](https://docs.github.com/en/rest/activity/starring#get-repository-star-history) 最近 7 个已结束日期的获星数之和排序 | 哪些仓库近期获星较多 |

脚本每个仓库只查一次 `GET /repos/{owner}/{repo}/stargazers/history?per_page=2`，取最近两个自然周。每周的 `days` 从星期日开始排列。脚本用运行时的 UTC 日期选取之前的 7 个日期，排除当天，实际日界由 GitHub 决定。比如 12 月 28 日运行，选用 12 月 21 日到 27 日。**七天获星数是逐日计数的合计**，与总星数净变化、百分比增长率和精确到小时的滚动统计均有区别。

**怎样核对结果**

1. 打开终端输出的 `report.md`，确认统计日期、候选数、已核实仓库数和可统计周榜数。
2. 同目录的 `github.json` 中，`dates` 是从早到晚的 7 个日期。每个仓库的 `daily` 与它逐项对应，合计应等于 `week`。`stars` 是搜索时的总星数。脚本只取星数汇总，不请求加星用户列表。
3. 缺少日期、周合计异常、网络错误或限流时，已验证的仓库仍可参加总榜，`week` 为 `null` 并附 `history_error`。七天全为零的仓库按零正常统计。单独查榜没有任何可统计周榜项时退出码为 2，仍会写入报告。

**样本与额度**

- 使用四组 [GitHub 搜索](https://docs.github.com/en/rest/search/search#search-repositories) 查询 Agent Skills、Claude UI、Codex 设计及近 30 天新建的 Agent Skills 仓库。每组取总星数最高的 6 个公开仓库，排除 fork 和归档，去重后核实仓库内存在 `SKILL.md`。最多 24 个仓库，样本可能包含跨领域工具或技能合集。星数代表仓库整体热度，不能直接用于判断单个技能的质量。
- 正常最多 52 次请求，包括 4 次搜索、24 次文件树检查和 24 次历史查询。连接中断等临时故障全程共享 4 次重试，约 240 秒请求预算。遇到明确的额度限制会停止请求，保留已核实的结果。
- 默认匿名查询。若同一网络频繁查榜触发限流，可等 [GitHub 额度](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api) 恢复，或在已登录 GitHub CLI 的机器上自己选择以下命令。程序只通过 `gh api` 读取公开仓库，无需粘贴令牌。不会自动改用已登录的账号。

```sh
python3 -B scripts/watch.py github --github-cli
```

`once` 和 `enable` 也接受 `--github-cli`。对 `enable` 使用此选项后，以后的启动巡检都会使用 GitHub CLI。查榜不安装候选，授权安装仍需单独选择 `--install`。

## 运行一次会得到什么

下面是虚构数据，展示如何读报告。每轮的笔记、热度和安装结果都会变化。

**只读模式**会列出按互动量排序的笔记。它不会下载候选工具。要看每篇笔记提到的技能名，可以让 Codex 读取该轮目录的 `notes.json` 并整理 `mentions` 和正文摘要。自动提取可能漏掉仅出现在图片、视频或不含连字符的名称。

| 笔记示例 | 点赞 | 收藏 |
|---|---:|---:|
| 如何给仪表盘选配色 | 680 | 920 |
| 设计师的界面自检工具 | 430 | 570 |

**授权安装模式**会进一步给出逐项判断。以下是示例摘要。

| 候选示例 | 结果 | 原因 |
|---|---|---|
| palette-demo | 已安装 | 来源和许可证明确，离线配色测试通过 |
| layout-demo | 跳过 | 名称不同，但与已有技能来自相同仓库及子目录 |
| export-demo | 暂缓 | 核心导出功能要求付费 |

终端会打印本轮报告路径。在访达按 `⌘⇧G`，输入 `~/.local/share/xhs-ui-skill-watch/`，打开 **最新报告.md**。失败时也请看报告，渠道异常时不会继续安装。

## 直接对 Codex 说

安装本技能后，在新对话中任选一句。第一次建议先用只读模式。

> 用 $xhs-ui-skill-watch 帮我配置 Agent Reach。我来登录小红书。先只读跑一轮，把技能名、来源笔记、点赞和收藏整理成表格。

> 用 $xhs-ui-skill-watch 本次审核并安装值得补充的免费 UI 技能和工具。按 GitHub 仓库和子目录去重，列出依赖检查和测试结果。

> 用 $xhs-ui-skill-watch 开启每次启动时的只读巡检，保留历史报告。


## 安装

如果只想查榜，见 [GitHub 双榜](#github-双榜)。完整的小红书巡检需要 Python 3.9+、Git、[uv](https://docs.astral.sh/uv/) 和 [Codex CLI](https://developers.openai.com/codex/cli/)。先阅读脚本，再安装到新目录。已有同名目录时请先核对版本。

```sh
mkdir -p ~/.codex/skills
git clone --depth 1 https://github.com/Tianxiang-Li/xhs-ui-skill-watch.git ~/.codex/skills/xhs-ui-skill-watch
cd ~/.codex/skills/xhs-ui-skill-watch
codex login status
python3 -B scripts/watch.py doctor
```

如果尚未登录，运行 `codex login`。如已有可用的 Agent Reach，可以跳过以下安装步骤。[官方安装指南](https://github.com/Panniantong/Agent-Reach/blob/main/docs/install.md) 指定从 GitHub Release 获取，PyPI 上的同名包属于其他项目。setup 会配置本机环境，运行前请检查官方说明。

```sh
uv tool install https://github.com/Panniantong/Agent-Reach/releases/latest/download/agent-reach.zip
export PATH="$HOME/.local/bin:$PATH"
agent-reach setup
```

添加渠道会准备浏览器依赖，可能复用现有登录。需要登录时在专用窗口内本人操作，无需将凭据交给助手。

```sh
agent-reach add xiaohongshu
agent-reach login xiaohongshu
# 在窗口完成登录后执行
agent-reach check xiaohongshu --text
python3 -B scripts/watch.py once
```

也可在 Codex 新对话中输入「用 $xhs-ui-skill-watch 只读巡检小红书 UI 技能」。安装本仓库不会自动启用后台任务。

## 选择运行方式

在仓库根目录运行 `python3 -B scripts/watch.py`，并从下表选择参数。

| 参数 | 行为 |
|---|---|
| `github` | 只读查询 GitHub 总星榜和七天获星榜 |
| `picks` | 只读预览精选技能和本机重复项 |
| `doctor` | 检查命令、Codex 登录和任务文件 |
| `once` | 只读检索一次，保存候选报告 |
| `once --install` | 检索一次，委托 Codex 审核并安装 |
| `enable` | 以后启动时只读检索 |
| `enable --install` | 以后启动时允许自动审核并安装 |
| `disable` | 注销本任务，保留安装内容和历史记录 |

启动任务使用用户级 LaunchAgent，每 60 秒检测一次桌面应用进程。优先识别独立 Codex，兼容集成 Codex 的 ChatGPT 桌面应用。启用时登记当前进程，从下次完整启动且 CLI 已登录后运行。同一进程内切换窗口、重开对话或重新登录不会重复执行。运行锁避免并发。更换模式前先 disable，再选择一个 enable 命令。移动或移除仓库前也请先停用。

## 筛选与验证

四组关键词各取最多 20 条，按笔记 ID 去重并预选最多 10 篇正文，按可见点赞和收藏排序。结果只代表检索样本。登录失效或渠道受限会停止，不自动切换账号。

安装模式需要支持 `--approve-for-me` 的 Codex CLI。审核使用现有账号额度，具体费用取决于账号方案。只选不要求付费、绑卡或试用的工具。小红书常规巡检每轮上限为 3 个技能、2 个独立工具。单独运行 picks 只审核指定的精选项。以 GitHub 仓库及子路径、名称、文件和正文摘要、安装记录及功能比对重复项。参考 [审核任务](scripts/task.md)。筛选、依赖检查和安装由模型执行，受网络与审批限制，不能保证每次都有新增项目或发现所有风险。

## 隐私和报告

- 报告在 `~/.local/share/xhs-ui-skill-watch/最新报告.md`，历史在同目录的 `runs/`。后台任务会尝试显示 macOS 通知。
- 搜索登录由 Agent Reach 管理。程序仅保留筛选后的公开链接、互动量、正文摘要和本轮作者分组。读取单篇时渠道工具会短暂使用带参数的原链接，报告中的笔记链接去除查询参数。
- 安装模式会让 Codex 读取候选摘要和本地技能清单，相关数据可能由配置的模型服务处理。不要公开运行目录、原始搜索响应、终端日志或浏览器配置。脚本不自动发布报告。
- 离线自测运行 `python3 -B scripts/test_watch.py`。测试数据为虚构样例，测试不会登录、安装工具或注册定时任务。

## 每次启动时运行

进入安装目录，按需要选择一种模式。只读巡检用以下命令。

```sh
cd ~/.codex/skills/xhs-ui-skill-watch
python3 -B scripts/watch.py enable
launchctl print "gui/$(id -u)/local.xhs-ui-skill-watch"
```

如需允许每次启动都审核并安装，将上面的 `enable` 改成 `enable --install`。已有任务时先运行 `python3 -B scripts/watch.py disable` 再切换。启用时登记当前会话，下次完全退出并重新打开应用后才会运行。任务显示 `not running` 可能只是检测完毕正在等待下一分钟，可结合 `runs` 和 `last exit code` 判断。

## 常见问题

| 现象 | 处理方式 |
|---|---|
| 总榜有数据、增速榜缺项 | 查看报告的“未计入周榜”。先确认已更新到使用 `stargazers/history` 的版本，再检查当天的 GitHub 额度和网络。 |
| GitHub CLI 请求失败 | 用 `gh auth status` 在本机检查登录状态，或省略 `--github-cli` 使用匿名模式。不要分享认证输出。 |
| doctor 显示 Agent Reach False | 在终端确认 `command -v agent-reach` 可用。修正 PATH 后重新启用任务。 |
| Codex login False | 检查 `codex login status`。启动任务依赖 CLI 登录，桌面端已打开不能证明 CLI 已登录。 |
| NEED_LOGIN 或需要验证 | 在专用浏览器中本人登录或验证，不要把密码、验证码或 Cookie 发给助手。 |
| UPSTREAM_BROKEN 或没有笔记 | 运行一次 `agent-reach check xiaohongshu --text`。如仍异常，保留报告，等服务恢复再试。限流期间不要反复请求。 |
| 端口被其他浏览器占用 | 仅在新环境用 `agent-reach configure browser-port 19292` 选择空闲端口，然后重新添加渠道。请勿关闭其他任务使用的浏览器。 |
| OpenCLI Bridge 版本冲突 | 另一个环境可能共享了桥接服务。单改浏览器端口无法解决版本冲突。优先使用兼容版本或独立系统用户，避免重启别人的服务。 |
| 已有巡检任务 | 程序会拒绝重复注册。先核实旧任务用途，不要直接删除同名配置。 |
| 没有新安装 | 查看报告中的重复、授权、依赖和来源判断。审核可能合理地跳过全部候选。 |

离线验证可运行 `python3 -B scripts/test_watch.py`。它不能证明小红书当前在线、账号有效或某个第三方项目一定可以安装。

## 开源许可

本项目采用 [MIT 许可证](LICENSE)。你可以使用、修改、分发本仓库的代码，也可以用于商业项目。复制代码或分发其重要部分时，请保留原版权声明和许可声明。

巡检发现的第三方技能、工具和素材各自适用其原有许可。商用前请核对对应项目的许可证。
