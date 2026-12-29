# Skill Radar · 技能雷达

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**把下面这一行发给 Mac 上的 Codex，跟着对话选兴趣即可。** 不需要自己敲命令。

```text
请按仓库里的 SKILL.md 帮我安装并配置 Skill Radar。 https://github.com/Tianxiang-Li/skill-radar
```

[首次引导写在 SKILL.md 里](SKILL.md)。Codex 会安装技能雷达，检查环境，带你选方向并生成第一份中文报告。安装其他技能、使用 GitHub 登录状态和注册启动巡检都需要单独同意。小红书默认关闭。

### 第一次会看到什么

| 步骤 | 你可以这样回答 | Codex 会做什么 |
|---|---|---|
| 选兴趣 | “写作和办公，先匿名看看” | 保存你选的方向，查 GitHub 总星榜和近 7 天获星榜，结合 Skills.sh、SkillsMP、ClawHub 的公开数据和本机已有技能筛选 |
| 看推荐 | “只装第 2 个”或“先不装” | 展示最多三项的用途、来源和推荐理由。只审核你选中的仓库和目录，查重、核验免费许可、补齐必需配套并用样例测试 |
| 收报告 | “只手动运行”或“每次启动只查榜” | 给出实际新增、跳过原因、依赖和测试结果、安装位置及用法。也可明确授权今后每次启动审核并安装 |

想先体验，可以说“全部，只看一次”，不会保存偏好。再次配置默认保留已有分类和启动任务。GitHub CLI 可选，经常查榜时推荐登录，登录由你在本机完成。普通候选的模型审核会使用 Codex 额度。主功能需要付费、绑卡或付费 API 的候选会跳过。

## 1. 安装和环境检查

**给执行安装的 Codex**　先读[仓库根目录的 SKILL.md](SKILL.md)，按“首次引导”检查已有安装，安装完整项目后在本次对话直接继续配置。不要只复制入口文件，也无需用户重开对话再提一次要求。

<details>
<summary>手动安装或排查环境时展开</summary>

适用于 macOS 上的 Codex，需要 Git 和 Python 3.9+。公开榜单使用 Python 标准库。未安装时可在终端执行以下命令。

```sh
mkdir -p ~/.codex/skills
git clone --depth 1 https://github.com/Tianxiang-Li/skill-radar.git ~/.codex/skills/skill-radar
cd ~/.codex/skills/skill-radar
python3 -B scripts/watch.py setup
python3 -B scripts/watch.py setup --categories writing office
```

`setup` 不带参数时仅显示工具、分类和任务状态，不联网、不写配置。指定分类时，首次保存并生成只读报告。已有偏好或启动任务时，指定的分类只在本轮生效。`setup` 不允许安装候选或启用小红书。以后想改长期设置用 `configure`。

已有安装须先核对仓库来源、分支并确认没有本地改动，再按需执行 `git pull --ff-only`。项目原名 `xhs-ui-skill-watch`，旧用户请看[旧版迁移](#旧版迁移)。下文命令均在技能安装目录运行。

</details>

### 经常查榜或自动巡检，推荐登录 GitHub CLI

偶尔试用可以匿名运行。一次双榜最多发出 56 个请求，核对候选的许可证、文件和配套还会消耗额度。GitHub 常规 REST API 匿名额度为每个来源 IP 每小时 60 次，个人登录后通常为每小时 5,000 次。仓库搜索单独计数，通常从每分钟 10 次提高到 30 次。实际以 [GitHub 限额说明](https://docs.github.com/en/rest/using-the-rest-api/rate-limits-for-the-rest-api)和[搜索限制](https://docs.github.com/en/rest/search/search#rate-limit)为准。

1. 安装 [GitHub CLI](https://cli.github.com/)，用 `gh auth login` 登录。已登录 github.com 可跳过。
2. 用 `gh api` 查询剩余额度。下面的命令只显示常规与搜索额度。
3. 给本次巡检加 `--github-cli`。即使已经登录，省略这个开关仍采用匿名查询。

```sh
gh auth login --hostname github.com --web
gh api --hostname github.com /rate_limit --jq '.resources | {core: .core.remaining, search: .search.remaining}'
python3 -B scripts/watch.py once --categories design --github-cli
```

这个例子只看 UI 设计方向。需要自动巡检时，先保存分类，再在**首次注册**时用 `python3 -B scripts/watch.py enable --github-cli`。允许自动审核安装时才追加 `--install`。已注册的任务不会因为登录而改变，切换前请先核对[启动设置](#6-可选的启动巡检)，避免重复注册。

技能雷达只用 `gh api` 读取公开数据，审核时也会提示优先沿用用户选择。这个选项不授权写入 GitHub，也不开启小红书。登录由本人在本机完成，不发送令牌、验证码或登录输出。登录不能修复网络超时、数据缺失或所有限流。遇到限流按 GitHub 提示等待恢复。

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

**无需小红书账号也能查榜、去重、审核和安装。** 默认的 `once` 和 `enable` 都使用四个公开来源，不调用 Agent Reach、不读取小红书缓存。GitHub 默认匿名查询。选择 `--github-cli` 只影响 GitHub 数据来源。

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
| 默认按四个公开来源筛选并查重 | `python3 -B scripts/watch.py once` |
| 明确允许本次附加小红书低频样本 | `python3 -B scripts/watch.py once --with-xhs` |
| 只读看 GitHub 双榜 | `python3 -B scripts/watch.py github` |
| 已登录 gh 时主动选用 GitHub CLI 公开查询 | `python3 -B scripts/watch.py github --github-cli` |
| 授权本轮审核第一个符合初筛条件的仓库 | `python3 -B scripts/watch.py once --install --limit 1` |
| 查看独立精选 | `python3 -B scripts/watch.py picks --categories all` |
| 只审核安装指定精选 | `python3 -B scripts/watch.py picks --categories writing --only humanizer --install` |

### 按预览选择，不重新查榜

对 Codex 说“只装刚才推荐的第 2 个”即可。它会用这次的预览编号、原分类和具体仓库目录来审核。榜单有变化也不会替换成其他项目。仍需联网核验上游源码、许可和依赖。已经装过、原入口不再符合条件、预览缺失或数据校验失败时，不会用其他候选补位。

<details>
<summary>手动指定预览中的入口</summary>

不启用小红书的只读 `setup --categories …` 或 `once` 有可审核候选时，报告目录会生成 `preview.json`。从本次报告取编号，从文件的 `offers` 选一到三个完整入口，根目录写作 `.`。将下方占位值替换为实际编号、入口和原分类。

```sh
python3 -B scripts/watch.py once --install --from-run '预览编号' --select '作者/仓库:技能目录' --categories writing office
```

安装时会重查本机清单和审核选中的入口。预览只保存数据，不保存授权。直接使用 `once --install` 会重新查榜并按最新排名审核，适用于明确授权自动挑选的场景。

</details>

**费用和授权。** 普通候选的审核使用 [Codex CLI](https://developers.openai.com/codex/cli/)，需要 `codex login`，会用到 Codex 额度。用 `codex exec --help` 确认支持 `--approve-for-me`。此模式会在工作目录运行自动审批的审核任务，先阅读[审核说明](scripts/task.md)。不想启动安装就省略 `--install`。仅推荐核心功能不需要付费、绑卡或付费 API 的技能。第三方服务、网络、模型使用可能另有成本。

### 按用途分类

先看技能要交付什么。初筛使用本地中英文规则，按子目录判断用途，在查榜预算内最多额外读取 4 个易混淆或短小的入口。正文只有一次直接转调时，核对同级目录并合并同源别名。例如 grill-me 转调 grilling 时仅审核后者，未解析的纯转调入口不安装。遇到描述缺失时使用任务名和仓库线索。普通候选在安装前由 Codex 阅读完整入口，复核实际目标、输入与交付物。不确定的项目可以只看目录与评分，无需启动安装。分类不保证覆盖所有语言或所有模板。

| 技能用途 | 分类 |
|---|---|
| writing-plans 拆解软件实施计划 | 编程开发 dev |
| copywriting 撰写营销文案 | 写作创作 writing |
| editing 剪辑视频 | 视频动效 media |
| 改写求职简历 | 求职成长 career |

### 用 writing-plans 验证配套安装

以下两条命令只处理这一套技能，不修改兴趣偏好或启动任务。先预览，确认需要整组后再运行第二条。

```sh
python3 -B scripts/watch.py picks --categories dev --only writing-plans
python3 -B scripts/watch.py picks --categories dev --only writing-plans --install
```

也可以告诉 Codex “用 $skill-radar 安装 writing-plans，复用已有配套，在临时项目里测通后告诉我新增了什么。” 重新打开 Codex 后，试着让它把一个软件需求拆成带验收步骤的计划，先只写计划。

本路径固定使用 [Superpowers 7.1.0](https://github.com/obra/superpowers/tree/522986dabe61efd8bee711a6ffe30df679cf6195/skills) 的 MIT 版本。空白目标会装 1 个主项和 8 个配套。它们使用 Git、Bash 和系统常用命令。默认通过匿名 Git 读取固定提交，不检出整个项目。网络不通且已登录 gh 时可显式加 `--github-cli`，从 GitHub 的公开文件接口逐个读取，完整包额外需要 34 次请求。无需 Codex 模型审核额度。不安装插件钩子，不注册自动任务。

| 配套用途 | 技能 |
|---|---|
| 执行计划与共享任务脚本 | executing-plans、subagent-driven-development |
| 隔离开发与收尾 | using-git-worktrees、finishing-a-development-branch |
| 测试、排错与完成检查 | test-driven-development、systematic-debugging、verification-before-completion |
| 审查模板 | requesting-code-review |

默认验证本地执行路径。即使采用单线程执行，task-start 和 task-done 也直接引用另一目录的脚本，因此仍需安装共享目录。安装不会启动子代理。工具按[校验清单](scripts/superpowers.json)逐个核对文件及许可证，在暂存目录和安装目录各跑一次临时 Git 项目。样例检查任务边界、失败不记完成、通过后写入进度和审查包，不评价模型编写计划的质量。只有这些固定版本的已核验脚本会参与此联测。

再次执行相同命令会跳过完整安装。若自己的目标目录仅缺少个别配套文件夹，保留版本一致的原目录并补齐缺项。同名版本不符、文件缺失或存在不兼容的插件路径时不会覆盖。已经由完整插件提供的主项按本地清单跳过。单独复制的技能可用短名调用，未安装整个 Superpowers 插件。

### 其他技能如何处理依赖

- 普通候选由 Codex 按[审核流程](scripts/task.md)递归准备主项和必要配套，在隔离副本中测试。程序核对入口头部 `requires-skills: [helper, shared]`、短横线列表或正文独立的 `REQUIRED SUB-SKILL: use helper`，支持同仓库前缀和 `or` 备选。仅提及、示例和可选项不会授权安装。
- 同一组只接受同一公开仓库、固定提交、相同免费许可的同级目录。程序核验包含依赖的包内文件和上游文件树是否一致。共享配套只安装一次，先配套后主项。每组连主项最多 12 个，`--limit` 限制主项数量。审核不通过、循环、付费、跨仓库、插件冲突或无法确认来源时跳过，避免安装半套。发生可捕获的写入或复测异常时撤回本轮写入且未被改动的副本。强制退出后应核查目录和回执。
- 在当次运行目录检查 `dependencies.json` 的依赖关系、新增、复用及拦截原因，`installed.json` 的 role 区分主项和配套。只有成功落盘的主项参与榜单测试加分。模型未提交的候选请查看审核意见。

### 数据来源和评分

| 信号 | 默认分值 | 核对方法 |
|---|---:|---|
| GitHub 总星 | 15 | 同一仓库只计一次，排除 fork、归档和没有技能入口的仓库 |
| GitHub 近 7 天获星 | 20 | [官方历史接口](https://docs.github.com/en/rest/activity/starring#get-repository-star-history)最近 7 个已结束的 UTC 日期，核对每周合计。代表获星数，不是净增量或增长率 |
| [Skills.sh 公开榜](https://www.skills.sh/) | 25 | 累计安装 15 分，周安装量增长 10 分。读取公开可见条目和周图标签，K、M 为近似值。跳过最右侧可能未结束的一周，比较之前两周的安装量，下降不加增长分。与平台小时热榜口径不同 |
| [ClawHub](https://docs.openclaw.ai/clawhub/api) | 15 | 下载量 10 分，24 小时趋势榜中的下载量 5 分。按发布者和技能名区分，同名不合并 |
| 维护活跃度 | 10 | 以 GitHub 的仓库最近推送时间为近似，按距今天数从 10 分线性降至 365 天时的 0 分。同仓库其他文件的更新也可能影响这个信号 |
| 本地测试 | 15 | 仅通过安装前核验且成功写入目标的项目获得。测试范围见报告，纯文本固定版本只检查入口和副本可读性，未评价模型生成质量 |
| [SkillsMP](https://skillsmp.com/developers) | 发现候选 | 匿名按每个兴趣方向取前 20 条检索结果。保留原仓库和子目录，不把转录的 GitHub 星数重复计分 |

安装前初分最高 **85**，确认安装后最高 **100**。初分用于排序和限定审核范围。数量信号按 `分值 × log(1 + 数值) / log(1 + 本轮该项最大值)` 计算。整批缺失或没有正值的数量信号不参与计算，分值按其他有效项的原始比例分摊。个别仓库缺数据不会得到其他候选没有的补分。报告列出各项实际分值上限，所以不同轮次不宜直接比分。显式启用小红书且有可核实的赞藏时，保留初分的 40% 给笔记互动，其余 60% 按公开信号分配。

### 如何避免同名误装

1. 每个来源只作有限采样。Skills.sh 读取首页公开榜单，ClawHub 读取下载榜和 24 小时趋势榜的首批结果，每榜最多 100 条。下载榜请求过滤可疑项，返回可能少于 100 条。上述榜单是全站样本，综合筛选才按兴趣、许可和本地清单过滤。榜单不代表平台背书。
2. GitHub 按分类获取候选，每组最多 6 个结果，轮流取样。另优先核查最多 4 个直接来源，包含可选笔记和目录发现的仓库。公开目录只能引入候选，自动安装仍需 GitHub 文件树、明确许可、完整七天数据以及原作者和固定版本核验。GitHub 不可用时保留目录榜单，但停止安装。
3. SkillsMP 按仓库和完整目录关联。Skills.sh 只接受同仓库内唯一匹配的入口名或已核对的别名。ClawHub 最多读取 4 个同名候选的公开版本入口，只比较 Git 文件对象标识，不执行文件。精确匹配唯一 GitHub 入口后才关联该发布者的下载和趋势。无法分辨的同名项目仍可在目录报告中查看。相同入口的镜像避免重复安装，不同子技能的热度不相加，每个仓库优先选一个得分最高的目录。
4. **查重。** 对照本机技能、插件、GitHub 仓库与子目录。识别同名、别名、相同正文和历史安装标记。一个仓库可以有多个用途不同的子技能。来源或功能不明确时保守跳过。
5. **审核后安装。** 默认最多审核 3 个仓库，`--limit` 可设 1 到 3，每个仓库最多一个主项，主项明确需要的同源配套单独列出。未识别的许可证留待人工核查。Codex 在本轮目录里检查固定版本、依赖和脚本，隔离补依赖并用合成任务试运行。无法随技能迁移的依赖、测试失败、需要额外权限等情况都会跳过。程序还会核验审核记录、入口、指纹、许可文件和安装副本，拒绝链接、额外入口和覆盖已有目录。模型审核有局限，建议先查看来源和只读报告。

**独立精选** 包括 Impeccable、Hallmark、Diagram Design、Grill Me、Humanizer 和 Writing Plans。精选不产生额外热度。Humanizer 有[固定的纯文本版本](https://github.com/blader/humanizer/tree/bff6e07d4865aec6260a0e60e04fce6c420db92a)，在命中候选时可直接核对上游入口及许可的 SHA-256，无需启动模型审核。该路径测试指令入口和安装副本可读性，未评分实际润色效果。Writing Plans 使用下文的固定版本联测，其他候选使用通用审核流程。

## 5. 阅读报告

报告说明使用的信号、暂停原因和下次可采样时间。小红书不可用时，丢弃未完成的样本，不影响已授权的公开来源审核和安装。未加 `--install` 始终只读。遇到以下任一状态时，先看报告再决定是否恢复小红书。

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

`platforms.json` 记录目录采样时间、实时或缓存、匹配目录、来源链接和实际权重。`github.json` 可核对查询、日期、逐日获星和错误。`candidates.json` 记录分项得分、初分（preview）、安装测试分（tested，未验证为 null）和本轮得分（score）。`installed.json` 只记录已落盘的技能。安装位置为 `~/.codex/skills/<技能名>`。本地报告可能包含笔记摘要和本地路径，请勿原样公开。项目不会主动给小红书发帖。Codex 审核会处理本机清单及候选资料，使用前请确认自己的数据设置。

## 6. 可选的启动巡检

保存兴趣后，**只选择一种**模式。注册时会跳过当前会话。macOS 的 LaunchAgent 每 60 秒检查一次应用进程，检测到新的 Codex 或兼容的 ChatGPT 桌面会话且 Codex CLI 已登录时才执行一轮。普通查榜和手动巡检不会注册启动任务。

```sh
# 每次启动只读
python3 -B scripts/watch.py enable
# 或授权今后每次启动审核并安装，最多 1 个仓库
python3 -B scripts/watch.py enable --install --limit 1
```

以上启动模式都不访问小红书。只有明确同意今后持续使用该渠道时才在 `enable` 命令上另加 `--with-xhs`，它与持续安装授权相互独立。升级前已注册的本版任务若没有该参数，升级后会使用四个公开来源，小红书仍然关闭。其他独立旧任务不受本版开关控制。

修改兴趣用 `configure`，下次启动生效。切换模式先运行 `python3 -B scripts/watch.py disable`。停用保留报告、配置和已装技能。`--github-cli` 可用于带分类的 setup、github、picks、once 和 enable，开启后相应任务通过本机 gh 读取公开仓库。

## 旧版迁移

仓库已从 `xhs-ui-skill-watch` 更名。新版用独立的配置、报告目录和 `local.skill-radar` 任务名。建议先在新目录安装并手动试跑。已有旧任务时新版本拒绝重复注册。确认迁移时再用旧版原目录的 `python3 -B scripts/watch.py disable` 停用其任务，旧的自建任务请按原有方式管理。确认无冲突后再启用新版。不要覆盖旧配置或直接删除旧任务。

## 故障排查

- **目录数据缺失**　公开目录按请求在本机 `public-v1/` 缓存 6 小时，限流时暂停该站请求。页面改版或网络异常会在报告中标明。Skills.sh 使用公开榜页，无需 Vercel 令牌。程序不会尝试访问受保护的 API。单独运行 `github` 只查 GitHub 双榜，不读取其他目录，也不安装。

- **小红书异常**　按报告中的状态处理，不要反复运行站内自检。无需恢复小红书即可运行 `once`。
- **GitHub 缺项**　查榜有 56 次请求上限和约 240 秒时间预算。匿名额度取决于当前网络，限流后请等待恢复，或明确选用已登录的 gh。不要把认证输出粘贴到公开问题中。
- **没有安装**　先看分类、许可、重复原因和本轮上限，再检查 CLI 登录、依赖和 `installed.json`。环境中断时不要把审核意见当作安装成功。
- **离线回归**　运行 `python3 -B -m unittest discover -s scripts`。测试使用临时目录和模拟数据，不访问真实账号，不注册系统服务。

## 许可

本工具按 [MIT](LICENSE) 开源，可商用、修改和分发，复制或分发时须保留原版权及许可声明。第三方技能和素材分别适用原项目许可证。
