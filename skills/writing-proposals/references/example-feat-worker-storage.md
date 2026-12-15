# 单模块子提案范例一：存储协议与生命周期闭环（`Feat-Design`）

> 本范例承接 [`example-sysarch-design.md`](example-sysarch-design.md) 子提案清单第 1 项，锁定唯一独立发布模块 `mshare-worker`，完整示范**数据存储模型、两阶段流式上传与原子提交契约、KV 读写分离消除并发竞态，以及基于 Cron 的长效存储自动回收机制**。

---

# 提案：`mshare-worker` — 不可变版本发布协议、KV 计数分离与 R2 自动清理

## 1. 摘要与归属模块
归属独立发布模块 `mshare-worker`。定义网关底层 KV 与 R2 存储契约：采用“按 `rev` 前缀流式上传文件 + 单次 `commit` 原子切换指针”的两阶段发布协议；将主元数据 `share:<slug>`（利用 KV `metadata` 内联消除列表 `N+1` 读取）与高频访问计数 `visits:<slug>` 物理分离；并通过 Worker `scheduled` 定时任务持续回收超宽限期的过期分享、历史旧版本及中断上传遗留的 R2 孤儿对象。

## 2. 场景与动机
1. **多文件静态站点无损更新**：前端构建产物通常包含数十个文件。若原地覆盖同名 R2 对象，上传期间访客会读到新 HTML 配旧 JS（或 404）；上传中途断网还会直接损坏线上版本。
2. **高并发访问与管理员撤销的写覆盖竞态**：若每次页面访问都在读路径读取 `share:<slug>`、`visits + 1` 后整条写回 KV，当管理员恰在此时执行 `revoke`（置 `enabled = false`）或 `rotate`（更新口令），读路径持有的旧内存快照会覆写 KV，导致已下线的分享重新“复活”。
3. **分享列表 `N+1` 读取延迟**：随着分享数量增长，若 `GET /api/shares` 先执行 `KV.list` 再逐条 `KV.get` 主记录，列表响应延迟随条目数线性恶化并快速消耗 KV 读取配额。
4. **长期运行的 R2 存储泄漏**：自然到期（TTL）、多次覆盖发布淘汰的旧 `rev` 以及客户端断网遗留的未提交文件，若仅靠人工执行 `DELETE` 清理，长期自托管运行后 R2 存储会持续膨胀。

一句话需求：在纯 KV + R2 无外部数据库的前提下，实现零中断原子发布、无竞态访问统计、常数级元数据列表查询与全自动存储空间回收。

## 3. 当前替代做法
- 发布时先删旧前缀再逐个传新文件：存在数秒至数十秒的线上 `404` 窗口。
- 仅在 `DELETE /api/shares/:slug` 时手动递归删除 R2 前缀：过期未删项与历史覆盖的旧 `rev` 永久滞留 R2，属于缺少持续回收闭环的半成品设计。

## 4. 目标与边界
- **目标**：
  - 确保任意时刻线上 `activeRev` 指向完整不可变的文件集合，发布切换耗时仅为单次 KV 写入；
  - 彻底隔离管理写路径与访客读路径的 KV 键空间，消除并发写覆盖竞态；
  - `ShareStore.list()` 通过 KV `list` 返回的 `metadata` 单次分页拉取主记录，不为每条记录单独发起 `KV.get(share:<slug>)`；
  - 建立每日自动执行的 R2 过期与孤儿对象清理机制（保留安全恢复宽限期），并规范受控/公开模式的 `Cache-Control` 策略。
- **不在本次范围内**：
  - 不在 Worker 内保存多历史版本回滚队列 UI（旧 `rev` 超过孤儿保护窗口后统一回收）；
  - 不涉及客户端上传并发池控制（归属 `@minorcell/mshare` CLI 模块子提案）。
- **外部模块依赖**：无外部模块阻塞依赖；`@minorcell/mshare` CLI 按本提案锁定后的 HTTP 契约对接。

## 5. 设计方案

### 5.1 核心数据结构与键值空间划分

| 存储介质 | 键格式 | 写入方 | 数据结构与权威职责 |
| --- | --- | --- | --- |
| **Cloudflare KV** | `share:<slug>` | **仅管理接口**（`commit` / `PATCH` / `DELETE`） | JSON 字符串序列化 `ShareRecord`，同时将完整 `ShareRecord` 同步写入该键的 KV `metadata` 字段（单条远小于 KV 1024 字节 metadata 上限），使 `kv.list({ prefix: "share:" })` 零额外 `get` 即可还原全量主记录（历史无 `metadata` 的旧键自动回退单次 `get`）。 |
| **Cloudflare KV** | `visits:<slug>` | **访客读路径**（仅入口页放行后递增）+ 删除时连带清理 | 纯十进制整数字符串（如 `"42"`）。管理接口组装 `ShareAdminView` 时读取该键（缺失时回退旧 `ShareRecord.visits` 初始值）。 |
| **Cloudflare R2** | `releases/<slug>/<rev>/<relPath>` | 管理端文件上传接口写入；`DELETE` 与定时清理任务删除 | 不可变静态文件字节流，写入时携带推断或显式指定的 `httpMetadata.contentType`。 |

```ts
export type ShareMode = "token" | "password" | "public";

export interface ShareRecord {
  slug: string;
  activeRev: string;
  mode: ShareMode;
  /** AES-GCM(ADMIN_SECRET) 加密后的口令（"ivBase64.cipherBase64"）；public 模式为空串 */
  encryptedToken: string;
  /** ISO-8601 到期时间；null 表示永久有效 */
  expiresAt: string | null;
  enabled: boolean;
  spa: boolean;
  /** 仅 mode === "public" 时允许为 true，默认 false */
  indexable?: boolean;
  visits: number;
  createdAt: string;
  updatedAt: string;
}
```

### 5.2 两阶段发布与管理接口契约

1. **阶段一：按版本前缀流式上传单文件**
   - `PUT /api/shares/:slug/revisions/:rev/files/:filePath...`
   - 校验：`validateSlug(slug)` 合法（匹配 `/^[a-z0-9][a-z0-9-]{0,62}[a-z0-9]$|^[a-z0-9]$/` 且不在保留集合 `api | healthz | favicon.ico | robots.txt | llms.txt` 内）；`rev` 匹配 `/^[a-zA-Z0-9_-]{1,40}$/`；`filePath` 禁止包含 `..` 路径穿越段。
   - 流式直传优化：当请求头携带合法非负整数 `Content-Length` 且 `request.body` 存在时，直接将 `ReadableStream` 流式透传至 `ASSETS_R2.put(key, request.body)`，避免在 Worker 128MB 内存中缓冲整包 `ArrayBuffer`。
   - 返回：`200 OK` `{ "ok": true, "key": "releases/<slug>/<rev>/<filePath>", "size": 18432 }`。

2. **阶段二：原子提交版本切换（新建或覆盖更新）**
   - `POST /api/shares/:slug/commit`
   - 请求体：`{ "rev": "20261215-a1b2c3", "mode"?: "token"|"password"|"public", "ttl"?: "7d"|"12h"|"30m"|"never", "spa"?: boolean, "indexable"?: boolean, "token"?: string, "rotateToken"?: boolean }`
   - 核心规则：
     - 首次创建未传 `mode` 默认 `"token"`，未传 `ttl` 默认 `"7d"`；覆盖更新未传字段时继承既有 `ShareRecord` 配置（但自动将 `enabled` 置为 `true`）。
     - 若目标 `mode !== "public"` 且显式传入 `indexable: true`，直接拒绝并返回 `400`；若从 `public` 切换为 `token` 或 `password` 且未显式传 `indexable`，强制重置 `indexable = false`。
     - 将 `activeRev` 更新为 `body.rev` 并写入 `share:<slug>`，返回完整 `ShareAdminView`（`200 OK`）。

3. **属性更新、列表与删除**
   - `GET /api/shares`：返回 `{ "items": ShareAdminView[] }`。
   - `PATCH /api/shares/:slug`：支持修改 `mode`、`ttl`、`token`、`rotateToken`、`enabled`、`spa`、`indexable`（遵守相同的 `indexable` 与 `mode` 互斥规则）。
   - `DELETE /api/shares/:slug`：递归批量删除 R2 `releases/<slug>/` 前缀下全部对象，并并发删除 KV `share:<slug>` 与 `visits:<slug>`。

### 5.3 静态资源响应头与缓存细分规则

| 访问模式与资源类型 | `Cache-Control` | `X-Robots-Tag` | `Referrer-Policy` |
| --- | --- | --- | --- |
| `token` / `password`（全部文件） | `private, no-store`（确保停用或轮换口令后浏览器零残留） | `noindex, nofollow` | `no-referrer` |
| `public` + `indexable: false`（HTML 入口与 SPA 回退） | `public, max-age=0, must-revalidate` | `noindex, nofollow` | `no-referrer` |
| `public` + `indexable: false`（带指纹哈希静态资源，如 `app.8f9c12a4.js`） | `public, max-age=31536000, immutable`（普通静态资源为 `public, max-age=3600`） | `noindex, nofollow` | `no-referrer` |
| `public` + `indexable: true` | 同上（按 HTML vs 静态资源区分缓存时长） | **不发送**（允许收录） | `strict-origin-when-cross-origin` |

### 5.4 长效 R2 存储自动回收机制（Cron + 手动触发）

在 Worker 中注册 `scheduled` 处理器（默认 `wrangler.jsonc` 配置每日 Cron `0 3 * * *`，同时开放管理员接口 `POST /api/cleanup` 复用同一函数 `sweepStaleAssets`）：
1. **超宽限期过期分享回收（默认宽限期 `DEFAULT_EXPIRED_GRACE_MS = 7 天`）**：
   - 遍历 `ShareStore.list()`：若 `expiresAt !== null && Date.parse(expiresAt) + 7d <= nowMs`，先删除 R2 `releases/<slug>/` 下全部对象，再删除 KV `share:<slug>` 与 `visits:<slug>`。
   - *设计考量*：刚过期 7 天内的分享仅返回 `410 Gone`，不立即物理删文件，保留管理员发现过期后一键续期恢复的窗口；超过 7 天无人续期则彻底回收物理空间。
2. **历史淘汰旧版本与中断上传孤儿对象回收（默认保护窗口 `DEFAULT_ORPHAN_GRACE_MS = 24 小时`）**：
   - 将所有未超期分享的 `slug -> activeRev` 记入活跃映射表；
   - 按游标分页扫描 R2 `releases/` 前缀：凡是 `(slug, rev)` 不等于当前 `activeRevs.get(slug)`，且对象上传时间 `nowMs - obj.uploaded.getTime() >= 24h` 的对象，按页批量删除。
   - *设计考量*：24 小时保护窗口确保**正在上传中尚未调用 `commit` 的新版本文件绝不会被定时任务误删**。

### 5.5 行为示例

```text
1. 两阶段无损更新：
PUT /api/shares/demo/revisions/rev-02/files/index.html  (上传期间线上访客仍读取 rev-01)
POST /api/shares/demo/commit {"rev": "rev-02"}          (activeRev 原子切至 rev-02，即刻生效)
24 小时后 Cron 触发 sweepStaleAssets()                  (自动清理 releases/demo/rev-01/* 旧对象)

2. 读路径计数与撤销并发互不干扰：
时刻 T1：访客打开 /demo/ 放行，ctx.waitUntil 异步递增 visits:demo -> "15"
时刻 T1：管理员执行 PATCH /api/shares/demo {"enabled": false} 写入 share:demo
结果：share:demo 的 enabled 稳定保持 false，绝不会被读路径覆写复活；若 visits:demo 写入超时，访客仍正常收到 200 HTML。

3. 非法开启收录被拦截：
POST /api/shares/secret-doc/commit {"rev": "rev-01", "mode": "token", "indexable": true}
-> 返回 400 Bad Request {"error": "invalid_input", "message": "Only public shares can be marked indexable."}
```

### 5.6 错误处理与兼容性

| 条件 | 状态码与错误码 | 处理行为 |
| --- | --- | --- |
| `slug` 含大写字母、非法字符或命中系统保留词 | `400 invalid_slug` | 拒绝上传或提交，不写入 R2/KV |
| `filePath` 含 `..` 或 `rev` 格式非法 | `400 invalid_input` | 拒绝写入 R2 |
| `ttl` 非 `<正整数>[mhd]` 或 `never` | `400 invalid_ttl` | 拒绝更新，保留原记录不变 |
| 非 `public` 模式请求 `indexable: true` | `400 invalid_input` | 拒绝提交，防止受控链接泄露至 `/robots.txt` |
| 读路径 `incrementVisits` 抛出 KV 异常 | 记录日志并吞掉异常 | **正常返回 `200 OK` 页面内容**，不向访客暴露 `500` |

- **向后兼容性**：存量 KV 中尚未带 `metadata` 的旧 `share:<slug>` 键由 `ShareStore.list()` 的 `fallbackKeys` 分支自动回退 `kv.get` 读取，下次 `put` 时自动补齐 `metadata`；尚未迁移 `visits:<slug>` 的旧记录以 `ShareRecord.visits` 作为初始基数累加，零停机迁移。

## 6. 备选方案
- **方案 A：引入 Cloudflare D1（SQLite）替代 KV 存储元数据与计数**：虽支持 SQL `UPDATE shares SET visits = visits + 1`，但额外增加了自部署用户创建数据库、执行 Schema Migration 的运维门槛，破坏了单 KV + 单 R2 开箱即用的极简前提，故不采用。
- **方案 B：`commit` 时同步阻塞删除旧 `rev` 的全部 R2 对象**：当单次分享包含数百个静态文件时，同步删除会显著拉长 `deploy` 响应耗时甚至触发请求超时；交由后台 Cron 异步批量回收更稳妥。

## 7. 验证策略与变更清单
- **验证断言**：
  1. 并发执行 `incrementVisits("s1")` 与 `PATCH /api/shares/s1 {"enabled": false}`，`s1` 始终保持 `disabled` 状态且计数准确递增；
  2. 注入 `SHARES_KV.put` 抛错模拟 KV 写入故障，访问已授权分享页仍返回 `200 OK`；
  3. 模拟时间推进：过期 3 天的分享经 `sweepStaleAssets` 扫描仍保留 R2 文件且续期可恢复；过期满 8 天的分享被彻底清除 R2 对象与 KV 键；上传未满 24 小时的未提交 `rev` 对象不被误删。
- **变更清单**：
  - `worker/src/share.ts`：`ShareRecord` 类型、`validateSlug`（含保留词）、`ShareStore`（`metadata` 内联列表与 `visits:<slug>` 独立读写）；
  - `worker/src/assets.ts`：`buildR2Key`、`deleteR2Prefix` 分页清理与按模式/指纹细分的 `Cache-Control` 注入；
  - `worker/src/cleanup.ts`：`sweepStaleAssets` 宽限期与孤儿回收逻辑；
  - `worker/src/admin.ts` & `worker/src/index.ts`：流式 `PUT` 上传、`commit` 校验、`POST /api/cleanup` 与 `scheduled` 入口对接。
