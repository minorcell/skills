# skills

我的 AI Agent Skills 合集，兼容 [npx skills](https://github.com/vercel-labs/skills)（Vercel Labs 的开源 Agent Skills 生态）。

每个 skill 是 `skills/` 目录下的一个独立文件夹，内含一份带 YAML frontmatter 的 `SKILL.md`。内容不绑定特定 Agent，具体发现和加载方式取决于所用工具。

## 安装

无需克隆本仓库，在任意项目目录下运行：

```bash
# 安装本仓库的全部 skills
npx skills add minorcell/skills

# 只安装其中一个 skill
npx skills add minorcell/skills --skill writing-proposals

# 全局安装（写入 ~/.agents/skills/）
npx skills add minorcell/skills --skill writing-proposals --global

# 全局安装腾讯会议文字稿导出技能
npx skills add minorcell/skills --skill tencent-meeting-transcript --global

# 全局安装 GitHub 组织日报整理技能
npx skills add minorcell/skills --skill github-daily-report --global
```

`-y` 可跳过确认提示；`--agent` 可指定要安装的 Agent 工具（如 `claude-code`、`cursor`），不指定则自动检测已安装的工具。

## Skills 列表

| Skill | 说明 |
|---|---|
| [writing-proposals](./skills/writing-proposals) | 起草、改写、评审和提交到 GitHub Issue 的技术提案、RFC、API、语言、工具、协议设计及实施计划。从真实用户场景出发，以小步推进、减法设计和明确边界形成可评审、可实现、可验证的方案，同时规范协作状态与平台元信息（Issue Type、Labels、Priority/Effort/Proposal 等 Issue Fields 及 PR 追踪）。 |
| [writing-product-design](./skills/writing-product-design) | 起草、改写和评审产品设计文档、PRD 与功能规格。提炼自 XBuilder 的 20 个产品设计主题，以业务概念、规则和用户场景明确状态、数据归属、权限、异常恢复与验收条件。 |
| [tencent-meeting-transcript](./skills/tencent-meeting-transcript) | 从腾讯会议录制分享链接导出完整文字稿，优先直调转写 API（支持本地持久化 Cookie 缓存与主动分页拉取），必要时回退浏览器补登或 DOM 兜底，合并分页、去重并检查缺段，保留发言人、时间戳和原文。 |
| [github-daily-report](./skills/github-daily-report) | 基于 `gh` CLI 拉取并汇总指定时间窗口内的 GitHub 组织活动，自动过滤个人仓库、核实 PR 的 Draft/Open/Merged/Closed 状态及 Issue 类型，生成简洁凝练、可直接复制发群的纯文本日报。 |

## 使用示例

安装 `writing-proposals` 后，可在支持 skill 的 Agent 中提出以下请求；显式调用方式以所用工具为准：

```text
使用 writing-proposals，把以下 API 改造想法整理成中文技术提案：……
使用 writing-proposals，评审这份 RFC，指出边界、兼容性和错误处理中的缺项。
使用 writing-proposals，为这个协议变更编写提案，说明消息格式、版本协商和重试行为。
```

`writing-proposals` 提供中文写作指导，输出语言和格式遵循用户要求及项目规范。不需要额外脚本、运行时或专用工具。

安装产品设计文档技能：

```bash
npx skills add minorcell/skills --skill writing-product-design
```

安装后可以提出：

```text
使用 writing-product-design，把这个功能想法整理成产品设计文档，先定义概念与规则，再写用户场景：……
使用 writing-product-design，评审这份 PRD 的状态变化、数据归属和失败恢复，指出会影响实现的歧义。
使用 writing-product-design，为 AI 编辑功能补充草稿、采用、放弃和重新打开后的行为。
```

`writing-product-design` 关注产品行为与用户体验，`writing-proposals` 关注需要决策的技术变更。产品设计技能附带按场景选读的参考、评审方法和固定版本的来源索引，使用时无需访问 Builder 仓库，也不需要额外脚本或运行时。

安装 `tencent-meeting-transcript` 后，可以提出：

```text
使用 tencent-meeting-transcript，把这个腾讯会议分享链接的完整文字稿导出到会议记录目录：……
使用 tencent-meeting-transcript，通过已登录浏览器的转写接口导出原文，保留发言人和时间戳。
```

导出技能优先读取 `~/.cache/tencent-meeting-transcript/auth.json` 本地持久化 Cookie 直调转写 API（`fetch-transcript.mjs`），仅在无缓存或认证失效时通过浏览器补登；本地脚本仅依赖 Node.js。Cookie 等本地鉴权缓存只保存在用户目录，不写入业务仓库。

安装 `github-daily-report` 后，可以提出：

```text
使用 github-daily-report，帮我总结今天在 GitHub 组织下的活动，我要提交日报。
使用 github-daily-report，汇总 12 月 8 号至今我在组织仓库的 PR 和 Issue 进展。
```

日报技能通过本机已登录的 `gh` CLI 拉取并交叉核实组织仓库活动，自动区分 PR 的 `Draft` / `Open` / `Merged` / `Closed` 状态与类型，并以纯文本代码块输出，方便直接复制到群聊。

## 目录规范

```
skills/
├── README.md
├── LICENSE
└── skills/
    ├── writing-proposals/
    │   ├── SKILL.md         # 中文指导、工作流程、模板和评审检查项
    │   └── LICENSE
    ├── writing-product-design/
    │   ├── SKILL.md         # 产品设计流程、概念与规则、文档骨架
    │   ├── references/      # 场景模式、评审验收、来源与版本边界
    │   └── LICENSE
    ├── tencent-meeting-transcript/
    │   ├── SKILL.md         # 读取方式、完整性要求和导出流程
    │   ├── references/      # 浏览器接口捕获方法
    │   ├── scripts/         # 无第三方依赖的 TXT 转换脚本
    │   ├── tests/           # 分页、原文和文件写入测试
    │   └── LICENSE
    └── github-daily-report/
        ├── SKILL.md         # 时间窗口筛选、gh 拉取核实与群聊日报模板
        └── LICENSE
```

## 许可证

本仓库使用 [MIT 许可证](./LICENSE)。各 skill 在 frontmatter 中声明 `license: MIT`，并附带许可证副本，便于单独安装和分发。

更多 skill 会持续加入，欢迎 Star ⭐
