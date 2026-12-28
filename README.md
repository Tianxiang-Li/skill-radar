# Skill Radar · 技能雷达

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**选好你感兴趣的方向，让 Codex 帮你找技能、查重复、补依赖、做测试。** 默认只读 GitHub 总星榜和近 7 天获星榜。小红书是可选的补充来源，遇到限制、需要登录或没有结果时，程序会记录原因并继续用 GitHub 双榜筛选。你可以先看报告，确认后只装符合条件的免费技能。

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

## 3. 可选的小红书采样

**无需小红书账号也能查榜、去重、审核和安装。** 默认的 `once` 和 `enable` 都只用 GitHub，不调用 Agent Reach、不读取小红书缓存。GitHub 默认匿名查询。选择 `--github-cli` 只影响 GitHub 数据来源。

想把小红书笔记作为补充信号时，请先确认允许使用账号和站内数据。[Agent Reach 渠道说明](https://github.com/Panniantong/Agent-Reach)将站内搜索列为需要登录的功能，渠道可能复用本机已有登录状态。公开网页的标题和摘要无法可靠提供赞藏数，程序不会把它们当作站内热度。若已有渠道，可跳过安装和登录。新用户先安装 [uv](https://docs.astral.sh/uv/)，阅读[上游安装说明](https://github.com/Panniantong/Agent-Reach/blob/main/docs/install.md)。

```sh
uv tool install https://github.com/Panniantong/Agent-Reach/releases/latest/download/agent-reach.zip
export PATH="$HOME/.local/bin:$PATH"
agent-reach setup
agent-reach add xiaohongshu
agent-reach login xiaohongshu
```

在专用窗口本人登录，不向助手发送密码、验证码、令牌或 Cookie。明确同意后用 `python3 -B scripts/watch.py once --categories writing dev --with-xhs` 试跑。此开关不授权安装。

### 访问频率与暂停规则

- 同一用户的手动和启动巡检共用一个滚动 24 小时窗口。一次只搜一个分类，最多取 6 条摘要，优先选取两篇，已有完整数据时跳过详情。最多调用 1 次搜索和 2 次详情。计数按渠道命令，网页自身可能加载多个资源。
- 在发出请求前就预留额度。成功时相同分类和顺序复用样本，换分类也不会提前发起新搜索。窗口到期后按顺序轮换采样分类，GitHub 每轮仍覆盖全部所选方向。报告注明采样词和时间，不能把单一分类样本当成全站排名。
- 遇到网络限制、验证或限流时，至少暂停 72 小时。登录异常、原因未明的空列表、上游故障或未配置时，至少暂停 24 小时。上述情况均停止自动重试。由用户确认渠道恢复，并在间隔结束后手动运行 `once --with-xhs`。明确没有结果、无匹配技能、普通超时则留待下一个 24 小时窗口。间隔是工具的保守默认值，不能保证平台届时解除限制。
- 仅在显式启用并实际检索时，若本机 Agent Reach 的独立 Python 环境支持，状态助手会通过其本地接口检查专用浏览器中与该关键词匹配的页面提示。它不另开页面、不读取浏览历史或登录凭据，只返回状态。接口不可用时只依据渠道响应。该功能无法推断平台内部风控规则。

## 4. 从发现到安装

| 想做什么 | 命令 |
|---|---|
| 默认只用 GitHub 筛选并查重 | `python3 -B scripts/watch.py once` |
| 明确允许本次附加小红书低频样本 | `python3 -B scripts/watch.py once --with-xhs` |
| 只读看 GitHub 双榜 | `python3 -B scripts/watch.py github` |
| 已登录 gh 时主动选用 GitHub CLI 公开查询 | `python3 -B scripts/watch.py github --github-cli` |
| 授权本轮审核第一个符合初筛条件的仓库 | `python3 -B scripts/watch.py once --install --limit 1` |
| 查看独立精选 | `python3 -B scripts/watch.py picks --categories all` |
| 只审核安装指定精选 | `python3 -B scripts/watch.py picks --categories writing --only humanizer --install` |

可以在 Codex 中分两步操作。

> 用 $skill-radar 只看我选过的方向，只使用 GitHub 双榜，不访问小红书。列出值得补充的技能、哪些与本机重复，先别装。

> 用 $skill-radar 这次最多审核两个免费技能。来源或许可不确定就跳过，检查依赖并试用后再装，最后给我报告。

**费用和授权。** 普通候选的审核使用 [Codex CLI](https://developers.openai.com/codex/cli/)，需要 `codex login`，会用到 Codex 额度。用 `codex exec --help` 确认支持 `--approve-for-me`。此模式会在工作目录运行自动审批的审核任务，先阅读[审核说明](scripts/task.md)。不想启动安装就省略 `--install`。仅推荐核心功能不需要付费、绑卡或付费 API 的技能。第三方服务、网络、模型使用可能另有成本。

### 筛选方法

1. **找候选。** 仅在选择小红书采样时使用上述频率和缓存。按赞和收藏之和统计，同个仓库同一作者只计最高的一篇，缺正文或缺任一互动数不计分。笔记里的原仓库链接、已知别名与唯一匹配的名称可用于关联，最多优先核查 4 个直接来源。仅在图片里出现的名字可能漏掉。
2. **看两份榜。** GitHub 按分类查询公开仓库，排除 fork 和归档，确认存在 `SKILL.md`。每组最多 6 个结果，轮流取样。总星榜用查询时的星数，增速榜用 [GitHub 官方历史接口](https://docs.github.com/en/rest/activity/starring#get-repository-star-history) 最近 7 个已结束日期的获星数之和。按 UTC 选取日期，实际日界以 GitHub 为准。它不代表净增量或增长百分比。缺日期、周合计异常时保留总榜、缺席周榜。榜单只覆盖抽样仓库，星数属于整个仓库。
3. **排审核顺序。** 有可核实且能对应仓库的互动时，小红书赞藏占 40 分、总星数和七天获星各 30 分。否则按 GitHub 总星数和七天获星各 50 分排序，缺少完整周数据的仓库仍展示但不自动安装。若两榜都无法核实或周榜完全缺失，双榜模式停止安装。每项按 `权重 × log(1 + 数值) / log(1 + 本轮该项最大值)` 计分。全零或缺失时该项不得分。分数用于排队，不能证明质量、安全性或免费资格。
4. **查重。** 对照本机技能、插件、GitHub 仓库与子目录。识别同名、别名、相同正文和历史安装标记。一个仓库可以有多个用途不同的子技能。来源或功能不明确时保守跳过。
5. **审核后安装。** 默认最多审核 3 个仓库，`--limit` 可设 1 到 3，每个仓库最多一个技能。未识别的许可证留待人工核查。Codex 在本轮目录里检查固定版本、依赖和脚本，隔离补依赖并用合成任务试运行。无法随技能迁移的依赖、测试失败、需要额外权限等情况都会跳过。程序还会核验审核记录、入口、指纹、许可文件和安装副本，拒绝链接、额外入口和覆盖已有目录。模型审核有局限，建议先查看来源和只读报告。

**独立精选** 包括 Impeccable、Hallmark、Diagram Design、Grill Me 和 Humanizer。精选不产生额外热度。Humanizer 有[固定的纯文本版本](https://github.com/blader/humanizer/tree/bff6e07d4865aec6260a0e60e04fce6c420db92a)，在命中候选时可直接核对上游入口及许可的 SHA-256，无需启动模型审核。该路径测试指令入口和安装副本可读性，未评分实际润色效果。其他候选使用通用审核流程。

## 5. 阅读报告

报告说明使用的信号、暂停原因和下次可采样时间。小红书不可用时，丢弃未完成的样本，不影响已授权的 GitHub 双榜审核和安装。未加 `--install` 始终只读。遇到以下任一状态时，先看报告再决定是否恢复小红书。

| 状态 | 判断依据 |
|---|---|
| `OFF` | 未开启站内采样，本轮不使用账号 |
| `NETWORK_RESTRICTED` | 例如站点明确提示网络风险或错误码 300012，不能据此断言登录失效 |
| `NEED_LOGIN` | 提示未登录、会话失效或要求重新登录 |
| `NO_RESULTS` | 站点或渠道明确提示该次搜索没有匹配结果 |
| `UNKNOWN_EMPTY` | 只有空列表或通用的未返回笔记提示，证据不足 |
| `NO_EVIDENCE` | 采到了内容，过滤后没有匹配的技能笔记 |
| `RATE_LIMITED` / `PLATFORM_BLOCKED` | 访问过于频繁或需要验证 |
| `CHANNEL_ERROR` / `UPSTREAM_BROKEN` / `NEED_SETUP` | 超时、读取失败、上游异常或尚未配置 |
| `COOLDOWN` / `INTERRUPTED` / `STATE_ERROR` | 共享额度已使用、采集中断或无法核验本地记录 |

`notes.json` 记录本轮状态、样本来源与有效笔记，错误原文和带参数的链接不写入诊断。低频记录保存在本机 `xhs-window.json`。仅凭空列表无法确认是否有结果，渠道版本或页面展示变化也可能使具体原因不可见。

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

以上启动模式都不访问小红书。只有明确同意今后持续使用该渠道时才在 `enable` 命令上另加 `--with-xhs`，它与持续安装授权相互独立。升级前已注册的本版任务若没有该参数，升级后仅使用 GitHub。其他独立旧任务不受本版开关控制。

修改兴趣用 `configure`，下次启动生效。切换模式先运行 `python3 -B scripts/watch.py disable`。停用保留报告、配置和已装技能。`--github-cli` 可用于 github、picks、once 和 enable，开启后相应任务通过本机 gh 读取公开仓库。

## 旧版迁移

仓库已从 `xhs-ui-skill-watch` 更名。新版用独立的配置、报告目录和 `local.skill-radar` 任务名。建议先在新目录安装并手动试跑。已有旧任务时新版本拒绝重复注册。确认迁移时再用旧版原目录的 `python3 -B scripts/watch.py disable` 停用其任务，旧的自建任务请按原有方式管理。确认无冲突后再启用新版。不要覆盖旧配置或直接删除旧任务。

## 故障排查

- **小红书异常**　按报告中的状态处理，不要反复运行站内自检。无需恢复小红书即可运行 `once`。
- **GitHub 缺项**　查榜有 56 次请求上限和约 240 秒时间预算。匿名额度取决于当前网络，限流后请等待恢复，或明确选用已登录的 gh。不要把认证输出粘贴到公开问题中。
- **没有安装**　先看分类、许可、重复原因和本轮上限，再检查 CLI 登录、依赖和 `installed.json`。环境中断时不要把审核意见当作安装成功。
- **离线回归**　运行 `python3 -B -m unittest discover -s scripts`。测试使用临时目录和模拟数据，不访问真实账号，不注册系统服务。

## 许可

本工具按 [MIT](LICENSE) 开源，可商用、修改和分发，复制或分发时须保留原版权及许可声明。第三方技能和素材分别适用原项目许可证。
