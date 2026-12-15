# 微提案范例（承接既有架构的单一小规则变更）

> 本范例基于 [`minorcell/mshare`](https://github.com/minorcell/mshare) 后续真实迭代（Issue `#18` / PR `#19`），示范当变更**仅涉及单一模块内的一条局部容错规则、不改变外部协议与数据结构**时，如何用简短三段把触发条件、预期行为与验证边界写清，避免用长篇模板过度包装。

---

### 提案内容

在 `mshare-worker` 的受控分享读路径（`worker/src/index.ts`）中，将入口页面授权通过后的访问计数递增 `store.incrementVisits(slug, record.visits)` 改为**非阻塞容错执行**：
- 当运行时提供 `ExecutionContext`（`ctx.waitUntil`）时，将 `incrementVisits(...).catch(...)` 交由 `ctx.waitUntil` 在后台完成，不阻塞静态资源流响应；
- 当 `SHARES_KV.get` 或 `SHARES_KV.put` 在更新 `visits:<slug>` 时抛出配额超限（如免费版每日 1,000 次 KV `put` 上限耗尽）或瞬时网络错误时，仅通过 `console.error` 记录结构化诊断日志，**正常返回 `200 OK` 与目标静态页面内容**，不再向访问者抛出 `500 Internal Server Error`。

```text
触发条件：SHARES_KV.put("visits:demo", ...) 抛出 "KV put() limit exceeded for the day."
当前行为：未捕获异常冒泡至 Worker 顶层，访问者打开 https://share.example.com/demo/ 收到 HTTP 500
修改后行为：console.error 记录计数失败日志，访问者正常收到 HTTP 200 与 /demo/index.html 页面内容
```

### 背景与动机

Cloudflare Workers 免费计划对 KV `read` 提供每日 100,000 次额度，但对 KV `put` 仅提供每日 1,000 次额度。当某个公开或热门受控分享链接在单日内被访问超过 1,000 次时，`visits:<slug>` 的递增写入会率先触顶报错；访问统计属于非关键辅助指标，不应因计数写入失败导致核心静态内容读取整体不可用。

### 当前替代做法

无（现行代码在读路径直接 `await store.incrementVisits(...)` 且未捕获写入异常，一旦当日 KV 写入配额耗尽，所有分享项的入口页面访问均会连带失败，只能等待次日配额重置或升级付费计划）。
