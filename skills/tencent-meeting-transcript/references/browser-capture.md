# API 接口拉取与浏览器捕获指南

## 1. 转写核心接口

当前腾讯会议网页录制分享的转写端点为：

```text
GET https://meeting.tencent.com/wemeet-cloudrecording-webapi/v1/minutes/detail
```

常用查询参数（以当次分享实际观察为准）：
- `id` / `sharing_id`：来自 URL `?id=<uuid>`
- `recording_id`：可从分享详情接口或页面初始化请求/HTML 中获取
- `lang=zh`
- `limit=50`（或 `20`）
- `start_pid=0`（后续分页取上一页末段 `pid + 1` 或接口返回的游标）

响应结构示例：

```json
{
  "code": 0,
  "more": false,
  "minutes": {
    "paragraphs": [{
      "pid": "0",
      "start_time": 1234,
      "end_time": 4567,
      "speaker": { "user_name": "发言人甲" },
      "sentences": [{ "words": [{ "text": "开始讨论。" }] }]
    }]
  }
}
```

> 不要把摘要接口 `query-summary-and-note` 当成逐字稿。

## 2. 本地持久化 Cookie 缓存

本地脚本 `scripts/fetch-transcript.mjs` 默认读写：

```text
~/.cache/tencent-meeting-transcript/auth.json
```

结构如下（文件权限建议 `0600`）：

```json
{
  "cookie": "wemeet_xxx=...; ...",
  "headers": {
    "referer": "https://meeting.tencent.com/",
    "user-agent": "..."
  },
  "updatedAt": "2026-12-07T12:58:00.000Z"
}
```

写入方式：

```bash
node /Users/mcell/.agents/skills/tencent-meeting-transcript/scripts/fetch-transcript.mjs \
  --save-auth \
  --cookie "<从浏览器或请求头获取的 Cookie>"
```

保存后即可直接运行：

```bash
node /Users/mcell/.agents/skills/tencent-meeting-transcript/scripts/fetch-transcript.mjs \
  --url "https://meeting.tencent.com/meeting-record/shares?id=..." \
  --output "/path/to/meeting.txt"
```

## 3. 浏览器页面内主动 fetch 分页（无需滚动）

当已在浏览器登录成功、且环境支持在页面上下文执行 JS 时，直接用 `fetch` 循环拉完所有分页，比滚动虚拟列表快一个数量级：

```js
// 在已打开的 shares 页面上下文执行（复用当前页面真实查询参数）
async function fetchAllMinutes(baseQueryParams) {
  const pages = [];
  let startPid = 0;
  while (true) {
    const params = new URLSearchParams({
      ...baseQueryParams,
      start_pid: String(startPid),
      limit: '50',
    });
    const res = await fetch(`/wemeet-cloudrecording-webapi/v1/minutes/detail?${params}`, {
      credentials: 'include',
    });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    const data = await res.json();
    if (data.code !== 0) throw new Error(`API code=${data.code}`);
    pages.push({
      code: data.code,
      more: data.more,
      minutes: {
        paragraphs: (data.minutes?.paragraphs || []).map(p => ({
          pid: p.pid,
          start_time: p.start_time,
          end_time: p.end_time,
          speaker: { user_name: p.speaker?.user_name },
          sentences: (p.sentences || []).map(s => ({
            words: (s.words || []).map(w => ({ text: w.text })),
          })),
        })),
      },
    });
    if (!data.more) break;
    const lastPid = Number(data.minutes.paragraphs.at(-1).pid);
    startPid = lastPid + 1;
  }
  return pages;
}
```

## 4. 沙箱受限时的 DOM 滚动兜底

如果运行环境的浏览器沙箱既限制网络响应体大小（例如截断到 2048 字节）、又禁用 `page.evaluate`，则按虚拟列表节点（如 `.minutes-module-paragraph` / `pid-*-content`）分批滚动采集 `pid`、`start_time`、`end_time`、`speaker`、`sentences`，拼装为分页 JSON 后交给 `scripts/export-transcript.mjs` 统一校验连续性与去重导出。
