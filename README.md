<div align="center">

<img src="https://raw.githubusercontent.com/minorcell/skills/main/assets/banner.jpg" alt="minorcell/skills" width="100%" />

<br />

<p>
  <strong>面向 AI Coding Agent 的个人 Skills 合集</strong><br />
  兼容 <a href="https://github.com/vercel-labs/skills">Vercel Agent Skills</a>（<code>npx skills</code>）规范 · 不绑定特定 Agent · 脚本仅依赖 Python 3 标准库
</p>

<p>
  <a href="#skills"><img src="https://img.shields.io/badge/Skills-5-6366f1?style=flat-square" alt="Skills" /></a>
  <a href="https://github.com/vercel-labs/skills"><img src="https://img.shields.io/badge/Agent_Skills-npx_skills-0ea5e9?style=flat-square" alt="Agent Skills" /></a>
  <a href="#skills"><img src="https://img.shields.io/badge/Python-3.9%2B_stdlib-3776ab?style=flat-square&logo=python&logoColor=white" alt="Python 3.9+" /></a>
  <a href="./LICENSE"><img src="https://img.shields.io/github/license/minorcell/skills?style=flat-square&color=10b981" alt="License" /></a>
  <a href="https://github.com/minorcell/skills/stargazers"><img src="https://img.shields.io/github/stars/minorcell/skills?style=flat-square&color=f59e0b" alt="GitHub Stars" /></a>
</p>

<p>
  <a href="#skills">Skills</a> &nbsp;·&nbsp;
  <a href="https://minorcell.dev/skills">在线文档</a> &nbsp;·&nbsp;
  <a href="#安装">安装</a> &nbsp;·&nbsp;
  <a href="#使用">使用</a> &nbsp;·&nbsp;
  <a href="#许可证">许可证</a>
</p>

</div>

---

## Skills

| Skill | 说明 | 依赖 | 在线文档 |
| --- | --- | --- | --- |
| [`writing-proposals`](./skills/writing-proposals) | 起草、改写与评审技术提案、RFC、API/协议设计及实施计划，规范 GitHub Issue 元信息与 PR 追踪 | 无 | [文档](https://minorcell.dev/skills/writing-proposals) |
| [`writing-product-design`](./skills/writing-product-design) | 起草、改写与评审产品设计文档、PRD 与功能规格，明确业务规则、状态变化与验收条件 | 无 | [文档](https://minorcell.dev/skills/writing-product-design) |
| [`tencent-meeting-transcript`](./skills/tencent-meeting-transcript) | 从腾讯会议录制分享链接导出完整逐字稿，优先通过本地缓存 Cookie 直调转写 API 分页拉取并校验完整性 | Python 3（标准库） | [文档](https://minorcell.dev/skills/tencent-meeting-transcript) |
| [`github-daily-report`](./skills/github-daily-report) | 拉取并核实指定时间窗口内的 GitHub 组织仓库活动，生成可直接发群的纯文本日报 | [`gh` CLI](https://cli.github.com/) | [文档](https://minorcell.dev/skills/github-daily-report) |
| [`mshare`](./skills/mshare) | 自托管受控静态分享网关 [`minorcell/mshare`](https://github.com/minorcell/mshare) 的一体化技能：支持 AI 引导从零自部署到 Cloudflare，以及日常受控发布、续期与下线 | Node.js 20+、[Wrangler CLI](https://developers.cloudflare.com/workers/wrangler/) / `@minorcell/mshare` | [文档](https://minorcell.dev/skills/mshare) |

## 安装

无需克隆仓库，直接通过 `npx skills` 安装：

```bash
# 安装全部 skills（当前项目）
npx skills add minorcell/skills

# 安装单个 skill
npx skills add minorcell/skills --skill <skill-name>

# 全局安装（写入 ~/.agents/skills/）
npx skills add minorcell/skills --skill <skill-name> --global
```

常用参数：`-y` 跳过确认提示；`--agent <name>` 指定目标 Agent（如 `claude-code`、`cursor`），默认自动检测。

> 未安装 Node.js 的环境也可直接克隆本仓库，将 `skills/<skill-name>` 复制或软链接到所用 Agent 的 skills 目录。

## 使用

安装后在对话中直接说明目标或显式点名对应 skill，例如：

```text
使用 writing-proposals，把以下 API 改造想法整理成技术提案：……
使用 writing-product-design，评审这份 PRD 的状态变化与异常恢复。
使用 tencent-meeting-transcript，导出这个腾讯会议分享链接的完整文字稿：……
使用 github-daily-report，汇总今天我在 GitHub 组织仓库的进展并生成日报。
使用 mshare，帮我把 minorcell/mshare 自部署到我的 Cloudflare 账号并完成登录验收。
使用 mshare，把这个分析图 HTML 发布到我的分享网关，slug 叫 arch-demo，7 天后自动过期。
```

各 skill 的详细流程、参数与约定见各自目录下的 `SKILL.md`。

## 许可证

本仓库采用 [MIT License](./LICENSE)，每个 skill 目录均附带独立许可证副本，便于单独分发与安装。
