# 通过浏览器捕获转写响应

下面记录的是 2026-12-03 实际验证过的网页行为，不是腾讯会议的稳定公开 API。端点、字段和分页参数都需要用当次页面请求确认。

## 选择正确的数据

打开分享链接，核对标题、日期，进入“逐字稿”。当前观察到的转写端点是：

```text
https://meeting.tencent.com/wemeet-cloudrecording-webapi/v1/minutes/detail
```

响应示例（合成数据）：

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

它与 `query-summary-and-note` 等摘要接口不同。不要因为名称里有 `minutes` 就把该响应当成 AI 纪要；应检查它是否包含逐句文字、说话人和时间。

## 捕获顺序

使用环境提供的浏览器网络观察能力；不要另起一个没有用户会话的浏览器来替代已登录页面。先读当前工具的文档，再执行：

1. 开启该标签页的网络观察，记录事件游标。
2. 刷新当前录制页面，或执行会触发转写加载的正常 UI 操作。
3. 从游标增量读取响应事件，只保留目标来源的转写请求。仅输出端点路径、HTTP 状态和数量，避免打印带令牌的 URL 或请求头。
4. 用真实的请求标识取得响应体，检查 `code`、`more`、段落范围。若响应是 Base64 编码，先解码再解析 JSON。
5. 页面可能自动请求后续分页；优先捕获这些响应。若 `more` 仍为真且没有后续请求，用正常滚动或页面的加载控件触发下一页，或者在工具允许时重放已经观察到的读取请求，并仅使用响应实际给出的分页参数。不能猜测 `offset`、`cursor`、签名或 Cookie 值。
6. 遇到事件截断、响应体已被淘汰，或页面未发出完整分页时，不能仅凭最后一页的 `more: false` 宣称完整；重新捕获缺失页并核对编号。仍失败时说明具体缺失，保留可恢复的工作状态。

网络事件缓冲区有上限。该页面还会加载视频和第三方内容，若等整页加载完才读取事件，早期文字稿响应可能已经被淘汰。应在刷新期间连续收集事件，并尽早取回目标响应体。

### Codex 浏览器 CDP 示例

仅在当前浏览器工具明确提供 `cdp` 能力时使用。`tab` 必须来自当前工具已选择的、打开目标 HTTPS 页面的标签页；不要自己建立调试端口或读取 Chrome 配置目录。首次使用先阅读 `await (await tab.capabilities.get('cdp')).documentation()`。

以下是基于已公开能力的捕获片段。它等待有限时间收集一轮响应，**时间到并不代表全文完成**；之后必须核对终页和编号。

```js
const cdp = await tab.capabilities.get('cdp');
await cdp.send('Network.enable');
const methods = ['Network.responseReceived'];
let cursor = (await cdp.readEvents({ methods })).cursor;
const seenRequests = new Set();
const pendingRequests = new Set();
const capturedPages = [];
let truncated = false;
await cdp.send('Page.reload');

try {
  const deadline = Date.now() + 10000;
  while (Date.now() < deadline) {
    const batch = await cdp.readEvents({
      afterSequence: cursor, methods, limit: 1000, timeoutMs: 100
    });
    cursor = batch.cursor;
    truncated ||= batch.truncated;
    for (const event of batch.events) {
      const p = event.params;
      if (!p?.response?.url) continue;
      const url = new URL(p.response.url);
      if (url.origin !== 'https://meeting.tencent.com' ||
          url.pathname !== '/wemeet-cloudrecording-webapi/v1/minutes/detail') continue;
      if (p.response.status !== 200) {
        throw new Error(`转写接口 HTTP ${p.response.status}`);
      }
      if (!seenRequests.has(p.requestId)) {
        seenRequests.add(p.requestId);
        pendingRequests.add(p.requestId);
      }
    }
    // responseReceived 只表示收到响应头，响应体可能尚未下载完。
    for (const requestId of pendingRequests) {
      let response;
      try {
        response = await cdp.send('Network.getResponseBody', { requestId });
      } catch {
        continue; // 只在本轮有限时间内重试尚未可读的响应体。
      }
      const body = response.base64Encoded
        ? Buffer.from(response.body, 'base64').toString('utf8')
        : response.body;
      capturedPages.push(JSON.parse(body));
      pendingRequests.delete(requestId);
    }
    // 部分实现的 readEvents 会立即返回；仅空轮询时短暂让出执行权。
    if (!batch.hasMore && batch.events.length === 0) {
      await new Promise(resolve => setTimeout(resolve, 100));
    }
  }
} finally {
  await cdp.send('Network.disable');
}
// 检查 truncated、pendingRequests、各页段落编号与 more。
// 若同一页面包含多份录制/语言，先按实际请求上下文分组。
```

取回响应的完成顺序可能与分页顺序不同。交给转换脚本前，按段落范围排列并把明确的终页放在最后；重复刷新产生的另一轮响应要分开处理。不要将捕获脚本中的定时等待替代浏览器 UI 工具自带的状态等待。

## 缩减中间文件

只保留导出所需字段即可，不需要将整个网络日志、请求头、`nonce`、头像或账户标识落盘：

```js
const pagesForExport = orderedPages.map(page => ({
  code: page.code,
  more: page.more,
  minutes: {
    paragraphs: page.minutes.paragraphs.map(p => ({
      pid: p.pid,
      start_time: p.start_time,
      end_time: p.end_time,
      speaker: { user_name: p.speaker?.user_name },
      sentences: p.sentences.map(s => ({
        words: s.words.map(w => ({ text: w.text }))
      }))
    }))
  }
}));
```

先检查接口错误再运行上面的投影。保存到允许写入的临时目录，传给 `scripts/export-transcript.mjs`。脚本负责从 0 开始的编号覆盖、重叠一致性、终页标记、时间戳、原文拼接和独占创建文件；它不能证明页面对应用户想要的会议，这一步必须通过标题、日期和请求上下文完成。

## DOM 备用读取

如果工具没有网络观察能力，但页面逐字稿可访问，可以按正常 UI 滚动逐批读取渲染出的段落，并按稳定编号收集。实际观察到的容器是 `pid-0-content` 等，文本列表采用虚拟渲染，初始 DOM 只含少量段落。

选择器也可能变化，要先观察实际 DOM。一直滚到列表底部，检查已收集编号的连续性并确认末段；不要用一次 `innerText` 或“全选复制”假定获得全文。此路径没有接口终页标记，应明确以页面末尾为完整性依据。
