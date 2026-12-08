---
name: github-daily-report
description: 基于 GitHub CLI (gh) 拉取并汇总用户在指定时间窗口内（默认当日或指定起始时间至今）的 GitHub 组织活动，生成适合直接发送到群聊的简洁日报。自动过滤个人仓库、核实 PR 的 Draft/Open/Merged/Closed 状态及 Issue 类型，并以纯文本代码块输出以保留换行和缩进。适用于每日/阶段性 GitHub 工作日报整理，不用于撰写周报长文或项目复盘文档。
license: MIT
---

# GitHub 组织日报整理

## 概述

通过本地已登录的 `gh` CLI 拉取用户在 GitHub 组织仓库下的真实活动（PR、Issue、Review、Comment、Commit），按项目归并去重后，整理为**简洁、凝练、准确、可直接复制发群**的纯文本日报，并清晰标注每条 Issue/PR 的类型与实时状态。

## 使用约定

- **只依赖事实**：所有条目必须来自 `gh` 实际查到的记录，不凭记忆补全，不编造未核实的 PR/Issue 状态或结论。
- **默认聚焦组织仓库**：默认排除当前登录用户个人命名空间（`<login>/*`）下的测试或个人仓库，仅统计所属组织下的仓库活动；若用户明确要求包含个人仓库或限定特定组织，则按用户要求筛选。
- **严格遵守时间窗口**：按用户本地时区将起止日期精确换算为 UTC 时间戳过滤，**绝不混入时间窗口之前的历史活动**。
- **适合群聊阅读**：描述简洁凝练，一两句话说清“做了什么 + 结果/影响”；状态与类型统一放在链接前缀，避免在正文中反复赘述。
- **保留换行格式**：最终日报必须放在 ` ```text ... ``` ` 纯文本代码块中输出，避免 Markdown 渲染器折叠单换行，并方便用户一键复制粘贴到群聊。

## 执行流程

### 1. 确定账号、组织与时间窗口

1. 获取当前 GitHub 登录名与所属组织：
   ```bash
   gh api user --jq '.login'
   gh api user/orgs --jq '.[].login'
   ```
2. 确定时间下限（精确到 UTC 时间戳 `START_UTC`）：
   - 用户指定日期/范围（如“12 月 8 号至今”“昨天至今”“本周”）：按本地时区 00:00:00 换算为 UTC（例如 `UTC+8` 的 `2026-06-10 00:00:00` = `2026-06-09T16:00:00Z`）。
   - 用户说“从上次日报至今”：先查找上一次日报的时间点作为 `START_UTC`；若无法确定，简短向用户确认起始日期。
   - 未指定时间且当前处于工作时段：默认取当日 00:00 至今；若处于凌晨（00:00–06:00），默认覆盖前一日 00:00 至今并在回复中说明所取时间范围。

### 2. 三路拉取组织活动

并行执行以下查询，避免单一接口漏掉 Review、Comment、Close/Reopen 或新提交（将 `<login>` 与 `<start_date>` 替换为实际值，`start_date` 取 `START_UTC` 所在日期 `YYYY-MM-DD`）：

```bash
# 1) 参与或更新的组织 PR
gh search prs --involves <login> --updated ">=<start_date>" --limit 100 \
  --json repository,number,title,url,state,author,createdAt,updatedAt,closedAt \
  --jq '.[] | select(.repository.nameWithOwner | startswith("<login>/") | not) | [.repository.nameWithOwner, .number, .state, .author.login, .createdAt, .updatedAt, .closedAt, .title, .url] | @tsv'

# 2) 参与或更新的组织 Issue
gh search issues --involves <login> --updated ">=<start_date>" --limit 100 \
  --json repository,number,title,url,state,author,createdAt,updatedAt,closedAt \
  --jq '.[] | select(.repository.nameWithOwner | startswith("<login>/") | not) | [.repository.nameWithOwner, .number, .state, .author.login, .createdAt, .updatedAt, .closedAt, .title, .url] | @tsv'

# 3) 精确时间线的用户事件（补齐 Review、Comment、Close/Reopen 等）
gh api --paginate "users/<login>/events?per_page=100" \
  --jq '.[] | select(.created_at >= "<START_UTC>") | select(.repo.name | startswith("<login>/") | not) | [.created_at, .type, .repo.name, (.payload.action // ""), (.payload.issue.number // .payload.pull_request.number // .payload.number // ""), (.payload.issue.title // .payload.pull_request.title // "")] | @tsv'
```

### 3. 核实边界与精确状态

在整理成文前，必须完成三项核实：

1. **严格剔除窗口外条目**：`gh search` 的 `--updated` 按日期粒度匹配，可能带入 `START_UTC` 之前的记录；务必对照 `events` 时间戳、`createdAt`/`closedAt` 剔除窗口外的旧活动。
2. **核实 `OPEN` PR 是否为 `Draft`**：`gh search prs` 返回的 `state` 仅显示 `open`，不区分草稿。对所有状态为 `open` 的 PR 执行：
   ```bash
   gh pr view <number> -R <owner/repo> --json state,isDraft
   ```
   若 `isDraft: true`，状态必须标为 `[Draft]` 而非 `[Open]`。
3. **核实旧 PR 的窗口内新提交与关键评论**：
   - 若 PR 创建于窗口之前但 `updatedAt` 在窗口内，用 `gh pr view <number> -R <owner/repo> --json commits` 检查窗口内是否确有新提交或实质评论，防止把无关自动更新写进日报。
   - 若仅靠标题无法判断核心结论（如排查类 Issue 评论），用 `gh issue view` / `gh pr view` 读取最新评论或摘要后再提炼。

### 4. 归并、标注与撰写

1. **按项目/仓库分组**：每组以简明项目名作标题（如 `API 网关（api-gateway）` 或 `Web Console`）。
2. **同主题合并**：解决同一个问题的 Issue 与 PR（或同一批关联改动）合并到同一 `• ` 条目下，减少重复描述。
3. **正文凝练**：
   - 每条以 `• ` 开头，控制在 1–2 句内。
   - 写清“动作 + 核心内容 + 关键结果/结论”，去掉实现细节、测试条数堆砌和冗余过渡语。
   - 不在正文里重复“该 PR 已合并/待评审”等状态词（状态统一由下方标签表达）。
4. **链接强制标注「类型 + 状态」**：
   - 每条链接单独一行，缩进 2 个空格，格式：
     `  <类型> [<状态>] <完整 URL>`
   - **PR 类型参考**：`Feature PR`、`Fix PR`、`Refactor PR`、`Perf PR`、`Docs PR`、`Live Demo PR`、`Revert PR`、`Chore PR`
   - **Issue 类型参考**：`Proposal Issue`、`Bug Issue`、`Docs Issue`、`Audit Issue`、`Issue`
   - **状态集合**：`[Open]`、`[Draft]`、`[Merged]`、`[Closed]`
5. **纯文本代码块输出**：
   - 整个日报放在 ` ```text ... ``` ` 中。
   - 代码块内不使用 `**粗体**`、反引号等 Markdown 语法。
   - 同一项目下多条 `• ` 之间保留一个空行，不同项目之间保留一个空行。

## 输出模板（脱敏示例）

```text
日报

API 网关（api-gateway）
• 统一鉴权中间件的租户上下文校验，修复跨空间请求偶发丢上下文问题。
  Fix PR [Merged] https://github.com/acme-org/api-gateway/pull/142
  Bug Issue [Closed] https://github.com/acme-org/api-gateway/issues/138

• 排查海外节点创建环境 60s 返回 504 问题，定位全链路同步等待模板构建触发网关超时根因。
  Bug Issue [Open] https://github.com/acme-org/api-gateway/issues/145

Web 控制台（web-console）
• 简化侧边栏行内操作图标与分区骨架。
  Proposal Issue [Closed] https://github.com/acme-org/web-console/issues/88
  Refactor PR [Merged] https://github.com/acme-org/web-console/pull/91

• 提交新版官网首页交互式 Live Demo 草稿，并修复上游目录变更引发的 CI 失败。
  Live Demo PR [Draft] https://github.com/acme-org/web-console/pull/94

开发者文档站（docs-site）
• Review 并合并产品图标接入，关闭 SEO/GEO 审计 Issue，重开产品页死链需求继续跟进。
  Feature PR [Merged] https://github.com/acme-org/docs-site/pull/62
  Audit Issue [Closed] https://github.com/acme-org/docs-site/issues/55
  Issue [Open] https://github.com/acme-org/docs-site/issues/60
```

## 自检清单

输出前快速检查：
- [ ] 时间窗口是否严格匹配用户要求，未混入窗口外日期的活动？
- [ ] 是否已过滤个人仓库（`<login>/*`），仅保留组织仓库？
- [ ] 每个 `OPEN` PR 是否都已核实 `isDraft`，准确区分 `[Draft]` 与 `[Open]`？
- [ ] 每条链接是否同时包含**类型**和**状态**？
- [ ] 描述是否简洁凝练、无大段细节，适合直接发群？
- [ ] 是否使用 ` ```text ... ``` ` 纯文本代码块包裹，保留完整换行与缩进？
