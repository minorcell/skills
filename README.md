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
```

`-y` 可跳过确认提示；`--agent` 可指定要安装的 Agent 工具（如 `claude-code`、`cursor`），不指定则自动检测已安装的工具。

## Skills 列表

| Skill | 说明 |
|---|---|
| [writing-proposals](./skills/writing-proposals) | 起草、改写和评审技术提案、RFC、API、语言、工具、协议设计及实施计划。从真实用户场景出发，以小步推进、减法设计和明确边界形成可评审、可实现、可验证的方案，按风险选择简短模板、标准模板或完整规范。 |
| [tencent-meeting-transcript](./skills/tencent-meeting-transcript) | 从腾讯会议录制分享链接导出完整文字稿，复用浏览器登录会话捕获转写接口，合并分页、去重并检查缺段，保留发言人、时间戳和原文。 |

## 使用示例

安装 `writing-proposals` 后，可在支持 skill 的 Agent 中提出以下请求；显式调用方式以所用工具为准：

```text
使用 writing-proposals，把以下 API 改造想法整理成中文技术提案：……
使用 writing-proposals，评审这份 RFC，指出边界、兼容性和错误处理中的缺项。
使用 writing-proposals，为这个协议变更编写提案，说明消息格式、版本协商和重试行为。
```

`writing-proposals` 提供中文写作指导，输出语言和格式遵循用户要求及项目规范。不需要额外脚本、运行时或专用工具。

安装 `tencent-meeting-transcript` 后，可以提出：

```text
使用 tencent-meeting-transcript，把这个腾讯会议分享链接的完整文字稿导出到会议记录目录：……
使用 tencent-meeting-transcript，通过已登录浏览器的转写接口导出原文，保留发言人和时间戳。
```

导出技能需要可访问目标会议的浏览器工具；接口捕获方式需要该工具提供网络观察能力，附带的转换脚本需要 Node.js。企业微信会议 CLI 是可选读取方式。脚本不接收 Cookie，也不会自动登录或更改分享权限。

## 目录规范

```
skills/
├── README.md
├── LICENSE
└── skills/
    ├── writing-proposals/
    │   ├── SKILL.md         # 中文指导、工作流程、模板和评审检查项
    │   └── LICENSE
    └── tencent-meeting-transcript/
        ├── SKILL.md         # 读取方式、完整性要求和导出流程
        ├── references/      # 浏览器接口捕获方法
        ├── scripts/         # 无第三方依赖的 TXT 转换脚本
        ├── tests/           # 分页、原文和文件写入测试
        └── LICENSE
```

## 许可证

本仓库使用 [MIT 许可证](./LICENSE)。各 skill 在 frontmatter 中声明 `license: MIT`，并附带许可证副本，便于单独安装和分发。

更多 skill 会持续加入，欢迎 Star ⭐
