# Skill Radar · 技能雷达

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**选好你感兴趣的方向，让 Codex 帮你找技能、查重复、补依赖、做测试。** 技能雷达从小红书笔记发现真实使用场景，再对照 GitHub 仓库的总星数和近 7 天获星数。你可以先看报告，确认后只装符合条件的免费技能。

适用于 macOS 上的 Codex。项目原名 `xhs-ui-skill-watch`。已有用户请先看[旧版迁移](#旧版迁移)。

## 1. 安装并试跑

需要 Git 和 Python 3.9+。在终端执行以下命令。第一次可以只查 GitHub，默认匿名读取公开数据，不需要登录小红书。

```sh
mkdir -p ~/.codex/skills
git clone --depth 1 https://github.com/Tianxiang-Li/skill-radar.git ~/.codex/skills/skill-radar
cd ~/.codex/skills/skill-radar
python3 -B scripts/watch.py categories
python3 -B scripts/watch.py github --categories writing dev
```

安装后在 Codex 新对话里试试这句话。

> 用 $skill-radar 给我看分类。我对写作、编程和数据研究感兴趣，帮我保存。先看 GitHub 双榜，不安装。

已经安装过时，在该目录确认没有本地改动后运行 `git pull --ff-only`。下文命令均在此目录运行。

## 2. 选择兴趣

| 代码 | 方向 | 常见需求 |
|---|---|---|
| design | UI 设计 | 页面布局、交互、视觉审查 |
| dev | 编程开发 | 调试、测试、代码审查 |
| office | 办公文档 | 幻灯片、表格、PDF |
| media | 视频动效 | 剪辑、动画、字幕 |
| writing | 写作创作 | 写作、编辑、文案润色 |
| data | 数据研究 | 数据分析、调研、文献 |
| automation | 自动化效率 | 工作流、批处理、效率工具 |
| career | 求职成长 | 简历、面试、职业发展 |

```sh
python3 -B scripts/watch.py configure --categories writing dev
python3 -B scripts/watch.py doctor
python3 -B scripts/watch.py github --categories 求职成长
```

第一条长期保存，最后一条只改变这一次。支持空格分隔、多选、表内中文全名及 `all`。没选时只读预览覆盖全部。自动安装和启动巡检要先明确选择范围。

## 3. 接入小红书

只查 GitHub 或使用精选清单可跳过本节。完整巡检需要 [Agent Reach](https://github.com/Panniantong/Agent-Reach) 的小红书渠道。若已配置，直接做最后一步自检。新用户先安装 [uv](https://docs.astral.sh/uv/)，阅读[上游安装说明](https://github.com/Panniantong/Agent-Reach/blob/main/docs/install.md)后再安装和配置。渠道可能会准备浏览器依赖或使用本机已有的登录状态。

```sh
uv tool install https://github.com/Panniantong/Agent-Reach/releases/latest/download/agent-reach.zip
export PATH="$HOME/.local/bin:$PATH"
agent-reach setup
agent-reach add xiaohongshu
agent-reach login xiaohongshu
agent-reach check xiaohongshu --text
```

请本人在专用窗口登录。不要把密码、验证码、令牌或 Cookie 发给助手。仅在允许的范围使用渠道。遇到验证、限流、空结果或渠道故障，本轮不自动安装，已获得的 GitHub 数据会保留。

## 4. 从发现到安装

| 想做什么 | 命令 |
|---|---|
| 按已保存的兴趣查看综合报告 | `python3 -B scripts/watch.py once` |
| 只读看 GitHub 双榜 | `python3 -B scripts/watch.py github` |
| 已登录 gh 时主动选用 GitHub CLI 公开查询 | `python3 -B scripts/watch.py github --github-cli` |
| 授权本轮审核第一个符合初筛条件的仓库 | `python3 -B scripts/watch.py once --install --limit 1` |
| 查看独立精选 | `python3 -B scripts/watch.py picks --categories all` |
| 只审核安装指定精选 | `python3 -B scripts/watch.py picks --categories writing --only humanizer --install` |

配置好小红书后，可以在 Codex 中分两步操作。

> 用 $skill-radar 只看我选过的方向，合并小红书热度和 GitHub 两个榜。列出值得补充的技能、哪些与本机重复，先别装。

> 用 $skill-radar 这次最多审核两个免费技能。来源或许可不确定就跳过，检查依赖并试用后再装，最后给我报告。

**费用和授权。** 普通候选的审核使用 [Codex CLI](https://developers.openai.com/codex/cli/)，需要 `codex login`，会用到 Codex 额度。用 `codex exec --help` 确认支持 `--approve-for-me`。此模式会在工作目录运行自动审批的审核任务，先阅读[审核说明](scripts/task.md)。不想启动安装就省略 `--install`。仅推荐核心功能不需要付费、绑卡或付费 API 的技能。第三方服务、网络、模型使用可能另有成本。

### 筛选方法

1. **找候选。** 每个所选方向查询一次小红书，合并重复笔记后最多读 10 条详情。按赞和收藏之和统计，同个仓库同一作者只计最高的一篇，缺正文或缺任一互动数不计分。笔记里的原仓库链接、已知别名与唯一匹配的名称可用于关联，最多优先核查 4 个直接来源。仅在图片里出现的名字可能漏掉。
2. **看两份榜。** GitHub 按分类查询公开仓库，排除 fork 和归档，确认存在 `SKILL.md`。每组最多 6 个结果，轮流取样。总星榜用查询时的星数，增速榜用 [GitHub 官方历史接口](https://docs.github.com/en/rest/activity/starring#get-repository-star-history) 最近 7 个已结束日期的获星数之和。按 UTC 选取日期，实际日界以 GitHub 为准。它不代表净增量或增长百分比。缺日期、周合计异常时保留总榜、缺席周榜。榜单只覆盖抽样仓库，星数属于整个仓库。
3. **排审核顺序。** 小红书赞藏占 40 分、总星数和七天获星各 30 分。每项按 `权重 × log(1 + 数值) / log(1 + 本轮该项最大值)` 计分。全零或缺失时该项不得分。分数用于排队，不能证明质量、安全性或免费资格。
4. **查重。** 对照本机技能、插件、GitHub 仓库与子目录。识别同名、别名、相同正文和历史安装标记。一个仓库可以有多个用途不同的子技能。来源或功能不明确时保守跳过。
5. **审核后安装。** 默认最多审核 3 个仓库，`--limit` 可设 1 到 3，每个仓库最多一个技能。未识别的许可证留待人工核查。Codex 在本轮目录里检查固定版本、依赖和脚本，隔离补依赖并用合成任务试运行。无法随技能迁移的依赖、测试失败、需要额外权限等情况都会跳过。程序还会核验审核记录、入口、指纹、许可文件和安装副本，拒绝链接、额外入口和覆盖已有目录。模型审核有局限，建议先查看来源和只读报告。

**独立精选** 包括 Impeccable、Hallmark、Diagram Design、Grill Me 和 Humanizer。精选不产生额外热度。Humanizer 有[固定的纯文本版本](https://github.com/blader/humanizer/tree/bff6e07d4865aec6260a0e60e04fce6c420db92a)，在命中候选时可直接核对上游入口及许可的 SHA-256，无需启动模型审核。该路径测试指令入口和安装副本可读性，未评分实际润色效果。其他候选使用通用审核流程。

## 5. 阅读报告

在访达按 `⌘⇧G`，输入 `~/.local/share/skill-radar/`。综合报告是 `最新报告.md`，独立查榜和精选分别写入 `GitHub榜单.md`、`精选报告.md`。每轮目录在 `runs/`。运行成功也可能没有任何新增。下表示例使用虚构项目。

| 候选 | 结果 | 依据 |
|---|---|---|
| prose-demo | 已安装 | 许可明确、依赖已确认、合成样例通过 |
| outline-demo | 跳过 | 仓库和子目录与已装项相同 |
| sketch-demo | 暂缓 | 无法核实免费条件 |

`github.json` 可核对查询、日期、逐日获星和错误。`candidates.json` 记录具体得分。`installed.json` 只记录已落盘的技能。安装位置为 `~/.codex/skills/<技能名>`。本地报告可能包含笔记摘要和本地路径，请勿原样公开。项目不会主动给小红书发帖。Codex 审核会处理本机清单及候选资料，使用前请确认自己的数据设置。

## 6. 可选的启动巡检

保存兴趣后，**只选择一种**模式。注册时会跳过当前会话。macOS 的 LaunchAgent 每 60 秒检查一次应用进程，检测到新的 Codex 或兼容的 ChatGPT 桌面会话且 Codex CLI 已登录时才执行一轮。普通查榜和手动巡检不会注册启动任务。

```sh
# 每次启动只读
python3 -B scripts/watch.py enable
# 或授权今后每次启动审核并安装，最多 1 个仓库
python3 -B scripts/watch.py enable --install --limit 1
```

修改兴趣用 `configure`，下次启动生效。切换模式先运行 `python3 -B scripts/watch.py disable`。停用保留报告、配置和已装技能。`--github-cli` 可用于 github、picks、once 和 enable，开启后相应任务通过本机 gh 读取公开仓库。

## 旧版迁移

仓库已从 `xhs-ui-skill-watch` 更名。新版用独立的配置、报告目录和 `local.skill-radar` 任务名。建议先在新目录安装并手动试跑。已有旧任务时新版本拒绝重复注册。确认迁移时再用旧版原目录的 `python3 -B scripts/watch.py disable` 停用其任务，旧的自建任务请按原有方式管理。确认无冲突后再启用新版。不要覆盖旧配置或直接删除旧任务。

## 故障排查

- **小红书异常**　运行 `agent-reach check xiaohongshu --text`，按返回状态处理。遇到 `UPSTREAM_BROKEN` 可单独查 GitHub 或查看精选，等待渠道恢复。
- **GitHub 缺项**　查榜有 56 次请求上限和约 240 秒时间预算。匿名额度取决于当前网络，限流后请等待恢复，或明确选用已登录的 gh。不要把认证输出粘贴到公开问题中。
- **没有安装**　先看分类、许可、重复原因和本轮上限，再检查 CLI 登录、依赖和 `installed.json`。环境中断时不要把审核意见当作安装成功。
- **离线回归**　运行 `python3 -B -m unittest discover -s scripts`。测试使用临时目录和模拟数据，不访问真实账号，不注册系统服务。

## 许可

本工具按 [MIT](LICENSE) 开源，可商用、修改和分发，复制或分发时须保留原版权及许可声明。第三方技能和素材分别适用原项目许可证。
