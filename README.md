# 小红书 UI 技能巡检

从小红书寻找值得安装的 UI 技能和免费设计工具。可以先看候选报告，也可以授权 Codex 逐项审核、安装、检查依赖。适用于 macOS。

## 安装

需要 Python 3.9+、Git、[uv](https://docs.astral.sh/uv/) 和 [Codex CLI](https://developers.openai.com/codex/cli/)。先阅读脚本，再安装到新目录。已有同名目录时请先核对版本。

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
| `doctor` | 检查命令、Codex 登录和任务文件 |
| `once` | 只读检索一次，保存候选报告 |
| `once --install` | 检索一次，委托 Codex 审核并安装 |
| `enable` | 以后启动时只读检索 |
| `enable --install` | 以后启动时允许自动审核并安装 |
| `disable` | 注销本任务，保留安装内容和历史记录 |

启动任务使用用户级 LaunchAgent，每 60 秒检测一次桌面应用进程。优先识别独立 Codex，兼容集成 Codex 的 ChatGPT 桌面应用。启用时登记当前进程，从下次完整启动且 CLI 已登录后运行。同一进程内切换窗口、重开对话或重新登录不会重复执行。运行锁避免并发。更换模式前先 disable，再选择一个 enable 命令。移动或移除仓库前也请先停用。

## 筛选与验证

四组关键词各取最多 20 条，按笔记 ID 去重并预选最多 10 篇正文，按可见点赞和收藏排序。结果只代表检索样本。登录失效或渠道受限会停止，不自动切换账号。

安装模式需要支持 `--approve-for-me` 的 Codex CLI。审核使用现有账号额度，具体费用取决于账号方案。只选不要求付费、绑卡或试用的工具。每轮上限为 3 个技能、2 个独立工具。以 GitHub 仓库及子路径、名称、文件和正文摘要、安装记录及功能比对重复项。参考 [审核任务](scripts/task.md)。筛选、依赖检查和安装由模型执行，受网络与审批限制，不能保证每次都有新增项目或发现所有风险。

## 隐私和报告

- 报告在 `~/.local/share/xhs-ui-skill-watch/最新报告.md`，历史在同目录的 `runs/`。后台任务会尝试显示 macOS 通知。
- 搜索登录由 Agent Reach 管理。程序仅保留筛选后的公开链接、互动量、正文摘要和本轮作者分组。读取单篇时渠道工具会短暂使用带参数的原链接，报告中的笔记链接去除查询参数。
- 安装模式会让 Codex 读取候选摘要和本地技能清单，相关数据可能由配置的模型服务处理。不要公开运行目录、原始搜索响应、终端日志或浏览器配置。脚本不自动发布报告。
- 离线自测运行 `python3 -B scripts/test_watch.py`。测试数据为虚构样例，测试不会登录、安装工具或注册定时任务。
