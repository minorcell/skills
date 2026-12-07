---
name: tencent-meeting-transcript
description: 从腾讯会议录制分享链接导出完整逐字稿或文字稿，优先直调转写 API（支持本地磁盘持久化 Cookie 缓存与主动分页拉取），必要时回退浏览器会话补登或 DOM 兜底。适用于 meeting.tencent.com/meeting-record/shares 链接及腾讯会议文字稿归档；不用于创建会议或以智能纪要替代逐字稿。
license: MIT
---

# 腾讯会议文字稿导出（API 优先）

以**最短路径、API 接口优先**拿回完整准确的逐字稿。优先直接调用腾讯会议转写 API 并复用本地持久化 Cookie 缓存，避免每次重新登录或在页面上慢速滚动虚拟列表。

## 执行优先级

### 1. 本地 API 直拉（首选）

1. 检查输出目录的项目约定和现有命名。保留已有文件，选择不冲突的名称；无特殊要求时输出 UTF-8 TXT，格式为 `发言人(HH:MM:SS): 原文`，段落之间空一行。
2. 检查本地 Cookie/鉴权缓存 `~/.cache/tencent-meeting-transcript/auth.json`（用户自用本地缓存，**不要写入任何业务项目仓库**）。
3. 若缓存存在（或用户直接提供了 Cookie / cURL），直接运行本地拉取脚本：

```bash
node /Users/mcell/.agents/skills/tencent-meeting-transcript/scripts/fetch-transcript.mjs \
  --url "<分享链接>" \
  --output "<目标路径/meeting-transcript.txt>"
```

脚本会自动读取 `~/.cache/tencent-meeting-transcript/auth.json` 中的 Cookie，解析分享参数并循环调用 `https://meeting.tencent.com/wemeet-cloudrecording-webapi/v1/minutes/detail`（`start_pid` 递增分页），直到 `more: false`，再通过 `buildTranscript()` 校验完整性并落盘。

### 2. 浏览器补登 + 更新本地缓存 / 页面内主动 fetch

当本地无缓存、返回 401/403 或提示登录过期时：

1. 使用浏览器打开用户给出的完整链接，请用户扫码/登录并进入录制页面。
2. 登录成功后，**优先获取可用认证状态并写回本地磁盘**（`~/.cache/tencent-meeting-transcript/auth.json`，权限 `0600`），再由本地 `fetch-transcript.mjs` 直接拉取全部接口分页：
   - 若工具支持读取浏览器 Cookie 或已发起请求的 `Cookie` / 请求头，提取后通过 `fetch-transcript.mjs --save-auth` 持久化到 `~/.cache/tencent-meeting-transcript/auth.json`。
   - 若工具支持 `page.evaluate` / CDP 但不能导出 Cookie，直接在页面上下文用 `fetch('/wemeet-cloudrecording-webapi/v1/minutes/detail?...')` 主动循环拉取直至 `more: false`，见 [API 与浏览器捕获](references/browser-capture.md)。
3. 若环境已有企业微信会议连接器或 CLI 且有权限读取该会议转写，也可直接调用该接口。

### 3. DOM 滚动兜底（仅前两步均受限时）

当受限于浏览器沙箱（既无法导出 Cookie、网络监听响应体又被截断且禁用 `page.evaluate`）时，再滚动逐字稿虚拟列表按稳定 `pid` 分批采集，并交由 `scripts/export-transcript.mjs` 合并去重与校验连续性。

## 完整性与原文规则

- 必须拉取到接口明确返回 `more: false`（或 DOM 确认到达列表末尾且 `pid` 从 `0` 到末段连续无缺号）。
- 转写响应结构：`code`、`more`、`minutes.paragraphs[]`（含 `pid`、`start_time`、`end_time`、`speaker.user_name`、`sentences[].words[].text`，时间单位毫秒）。
- 分页边界允许重复 `pid`，内容完全一致才去重；冲突时报错不静默覆盖；严格按 `pid` 从 `0` 连续排序。
- 按接口顺序拼接 `words[].text` 和各句，不擅自加空格、纠错、润色、总结或删句。时间戳向下取整到秒。
- 区分“最后一段开始时间”、“最后一段结束时间”和“录制总时长”。
- 多份录制或多语言分别拉取导出，不混入同一 `pid` 映射。

## 本地缓存约定

- Cookie 和请求头等本地鉴权缓存统一存放在 `~/.cache/tencent-meeting-transcript/auth.json`（`0600` 权限），方便跨会话免扫码复用。
- **严禁将 `auth.json`、Cookie、Token 写入业务代码仓库或提交到 Git**；调试用中间文件放在临时目录或工具 artifact/scratch 目录。
- 保存导出 TXT 后回读核对段落数与首尾段，若有项目会议索引（如 `READMD.md` / `README.md`）可按需补上链接。
