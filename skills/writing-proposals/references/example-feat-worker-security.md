# 单模块子提案范例二：同源隔离与分层安全防护（`Feat-Design`）

> 本范例承接 [`example-sysarch-design.md`](example-sysarch-design.md) 子提案清单第 2 项，锁定唯一独立发布模块 `mshare-worker`，完整示范**浏览器同源（Origin）隔离路由、无需服务端会话表的 HMAC 签名 Cookie 即时吊销机制，以及 Workers 原生分层限流与可选 Turnstile 的 Fail-Closed 设计**。

---

# 提案：`mshare-worker` — 管理端 `ADMIN_HOST` 同源隔离、签名会话吊销与原生限流防护

## 1. 摘要与归属模块
归属独立发布模块 `mshare-worker`。在不引入任何外部会话数据库的前提下，为网关补齐三层纵深安全机制：
1. 支持通过可选环境变量 `ADMIN_HOST` 与 `SHARE_ORIGIN` 将管理台/API 与分享静态内容按浏览器 Origin 物理隔离（未配置时 100% 兼容单域名部署）；
2. 将管理会话与访客按 `slug` 隔离的解锁 Cookie 升级为绑定当前有效凭证摘要的 HMAC-SHA256 签名令牌，实现口令轮换后旧浏览器会话零延迟失效；
3. 接入 Cloudflare Workers 原生 `ratelimits` 分层限流与可选 Turnstile 人机验证，并对残缺配置执行严格 Fail-Closed（返回 `503`）。

## 2. 场景与动机
1. **单域名同源下的管理接口滥用风险**：管理台登录凭证从 `sessionStorage` 迁移至 `HttpOnly; Secure; SameSite=Strict` Cookie 后，虽然阻止了分享页面内的脚本直接读取明文 `ADMIN_TOKEN`，但由于 `/<slug>/index.html` 与 `/api/shares` 处于同一 Origin，若管理员在已登录管理台的浏览器中点开了包含不可信第三方脚本的分享页，该脚本发起的同源 `fetch("/api/shares")` 仍会自动携带管理员 `HttpOnly` Cookie。
2. **口令轮换后旧访客 Cookie 滞留**：早期解锁 Cookie 若仅标记“已解锁 `<slug>`”或未与当前生效口令绑定，管理员执行 `mshare rotate <slug>` 更换口令后，此前已解锁的访客在 7 天 Cookie 有效期内仍能继续访问，违背应急轮换的止损预期。
3. **公网口令暴力枚举与配置漏配隐患**：4~24 位口令解锁端点与 `/api/auth/login` 暴露在公网，需原生防爆破限流；且当部署者仅配置了 `TURNSTILE_SITE_KEY` 却遗漏 `TURNSTILE_SECRET_KEY` 时，若静默跳过服务端校验会造成虚假安全感。

一句话需求：在不增加外部状态存储与保持单 Worker 部署的前提下，实现浏览器级 Origin 隔离、无状态口令轮换即时会话吊销与边缘防爆破护栏。

## 3. 当前替代做法
- 要求管理员每次查看分享前手动在管理台点“退出登录”或使用无痕窗口：依赖人工习惯，极易遗忘。
- 依赖用户在 Cloudflare Dashboard 手工配置 WAF Rate Limiting 规则：免费版规则额度受限，且无法通过 `wrangler deploy` 或 Agent Skill 一键随代码版本化交付。

## 4. 目标与边界
- **目标**：
  - 配置 `ADMIN_HOST` 后，分享域名彻底屏蔽管理台与 `/api/*`（返回 `404`），管理域名彻底屏蔽 `/<slug>/*` 分享渲染（返回 `404`）；
  - 轮换任一分享口令或修改实例 `ADMIN_TOKEN` 后，所有旧浏览器 Cookie 立即验签失败，无需维护服务端会话黑名单；
  - 对管理端鉴权失败与分享口令提交按客户端 IP 执行原生边缘限流，超限返回 `429`；Turnstile 支持全自动集成且半配置时强制闭合报错。
- **不在本次范围内**：
  - 不实现每个 `<slug>` 独立泛子域（`<slug>.share.example.com`）路由（避免强制要求用户购买或配置通配符证书）；
  - 不修改 `@minorcell/mshare` CLI 命令参数（启用 `ADMIN_HOST` 的用户仅需将 `mshare login --url` 指向 `https://admin.share.example.com` 即可无缝工作）。
- **外部模块依赖**：`mshare-skill` 在初始化部署流程中同步支持可选 `wrangler turnstile` 创建与 Secret 注入，与本模块运行时解耦。

## 5. 设计方案

### 5.1 `ADMIN_HOST` 与 `SHARE_ORIGIN` 双域名路由隔离契约

在 Worker `Env` 中新增两个可选配置项：`ADMIN_HOST?: string`（大小写不敏感主机名，如 `admin.share.example.com`）与 `SHARE_ORIGIN?: string`（公开分享基础源，如 `https://share.example.com`，用于管理接口在 `ADMIN_HOST` 下拼接对外可访问的 `shareUrl`）。

| 请求路径 | 未配置 `ADMIN_HOST`（单域名兼容模式） | 已配置 `ADMIN_HOST` · 访问**管理域名** | 已配置 `ADMIN_HOST` · 访问**分享域名** |
| --- | --- | --- | --- |
| `GET /` | 渲染 Admin Portal（未配置独立域名时的管理入口） | 渲染 Admin Portal | 渲染极简无特权网关根页（或重定向），**绝不返回管理台** |
| `/api/*` | 正常处理管理 API（Cookie 写操作强制校验 `Origin` 与 `Sec-Fetch-Site`） | 正常处理管理 API（同上） | **固定返回 `404 Not Found`**（不校验、不回显任何鉴权信息） |
| `/<slug>` 与 `/<slug>/*` | 走访问门禁与静态资源渲染 | **固定返回 `404 Not Found`**（禁止在管理源执行任何分享页脚本） | 走访问门禁与静态资源渲染 |
| `GET /robots.txt` | 仅 `Allow` 活跃的 `public + indexable` 路径，其余 `Disallow: /` | **固定返回全局 `Disallow: /`** | 仅 `Allow` 活跃的 `public + indexable` 路径，其余 `Disallow: /` |
| `GET /llms.txt` | 仅列出含 `llms.txt` 的活跃 `indexable` 分享 | **固定返回 `404 Not Found`** | 仅列出含 `llms.txt` 的活跃 `indexable` 分享 |
| `GET /healthz` | `200 {"status":"ok"}` | `200 {"status":"ok"}` | `200 {"status":"ok"}` |

### 5.2 绑定凭证版本的无状态 HMAC 签名 Cookie 契约

摒弃在 Cookie 中直接存明文口令或仅存布尔标记的做法，统一使用 `ADMIN_SECRET` 派生的 HMAC-SHA256 密钥签发自包含会话令牌：

1. **分享项解锁 Cookie**：
   - 名称与作用域：`mshare_t_<slug>`（连字符转为下划线），`Path=/<slug>/; HttpOnly; Secure; SameSite=Lax; Max-Age=604800`（7 天）。`Path=/<slug>/` 从浏览器层面阻止访问 `/<other-slug>/` 或 `/api/*` 时附带该 Cookie。
   - 签名载荷格式：`<expiresAtUnixMs>.<hmacHex>`，其中 HMAC 输入为：
     ```text
     share-session:v1:<slug>:<expiresAtUnixMs>:<currentPlaintextToken>
     ```
   - **即时吊销原理**：当管理员执行 `rotate` 或修改口令时，`ShareRecord.encryptedToken` 改变，解密出的 `<currentPlaintextToken>` 随之改变；旧 Cookie 重新计算出的期望 HMAC 必然失配（常量时间比对 `timingSafeEqual` 返回 `false`），无需查任何撤销表即刻退回 `401` 解锁页。

2. **管理员登录会话 Cookie**：
   - 名称与作用域：`mshare_admin_session`，`Path=/api; HttpOnly; Secure; SameSite=Strict; Max-Age=43200`（12 小时）。
   - 签名输入：`admin-session:v1:<expiresAtUnixMs>:<env.ADMIN_TOKEN>`；轮换 `ADMIN_TOKEN` 后所有已登录浏览器会话同步自动失效。
   - **CSRF 双重校验**：凡通过 `mshare_admin_session` Cookie 鉴权的非 `GET/HEAD` 请求，必须同时通过 `isSameOriginMutationAllowed`（若存在 `Origin` 头则必须严格等于当前请求 `url.origin`；若存在 `Sec-Fetch-Site` 头则必须为 `same-origin` 或 `none`），否则直接返回 `403 forbidden`。（CLI 使用 `Authorization: Bearer <ADMIN_TOKEN>` 头不受浏览器 Cookie CSRF 影响。）

### 5.3 原生分层限流与可选 Turnstile Fail-Closed 规则

1. **Workers 原生 Rate Limiting 绑定（零外部数据库、零额外延迟）**：
   - `UNLOCK_RATE_LIMITER`（分享口令解锁尝试，键 `unlock:<clientIp>:<slug>`）：触发限流时解锁页直接返回 `429 Too Many Requests` 并渲染错误提示，**在限流拦截后不再执行 KV 解密或 Turnstile 远端校验**。
   - `API_AUTH_RATE_LIMITER`（`/api/auth/login` 登录提交及 `/api/*` 携带错误 Bearer/Cookie 鉴权失败，键 `api_auth:<clientIp>`）：超限返回 `429` JSON `{ "error": "rate_limited", "message": "..." }` 并附带 `Retry-After: 60`（注意：已通过合法 Bearer Token 鉴权的 CLI 高频批量文件上传**不计入**鉴权失败限流桶，防止多文件并发 `deploy` 被误伤！）。
2. **可选 Cloudflare Turnstile 状态机（Fail-Closed）**：
   - `TURNSTILE_SITE_KEY` 与 `TURNSTILE_SECRET_KEY` **均为空**：不启用人机验证，仅依靠 `UNLOCK_RATE_LIMITER` 防护。
   - **两者均已配置**：解锁页渲染 `.cf-turnstile` 组件（`action="mshare_unlock"`）；`POST` 提交口令时先向 Turnstile `siteverify` 校验令牌有效性、主机名与 action，失败返回 `403`。
   - **仅配置其一（半配置错误）**：所有受保护分享的门禁请求直接返回 `503 Service Unavailable` 明文诊断提示，严禁静默当成“未启用”放行。

### 5.4 行为示例

```text
1. 启用 ADMIN_HOST="admin.share.example.com", SHARE_ORIGIN="https://share.example.com"：
GET https://share.example.com/api/shares
  Authorization: Bearer <VALID_ADMIN_TOKEN>
-> 返回 404 Not Found（分享域名彻底关闭管理 API 入口，即使携带合法 Token 也不响应）

GET https://admin.share.example.com/api/shares
  Authorization: Bearer <VALID_ADMIN_TOKEN>
-> 返回 200 OK，其中 items[0].shareUrl 为 "https://share.example.com/q4-review/?token=..."

2. 口令轮换后旧会话立即失效：
访客持有 Cookie: mshare_t_q4_review=1797990000000.<hmac_with_old_token>
管理员调用 POST /api/shares/q4-review/commit {"rev": "r1", "rotateToken": true}
访客再次请求 GET https://share.example.com/q4-review/assets/app.js
-> HMAC 验签失配，立即返回 401 Unauthorized（拦截子资源，不泄露文件内容）

3. Turnstile 漏配密钥触发 Fail-Closed：
环境变量仅设置了 TURNSTILE_SITE_KEY="0x4AAA..."，未设置 TURNSTILE_SECRET_KEY
访客请求受控分享 GET https://share.example.com/q4-review/
-> 返回 503 Service Unavailable: "Turnstile is misconfigured: both TURNSTILE_SITE_KEY and TURNSTILE_SECRET_KEY must be set."
```

### 5.5 错误处理与兼容性

| 条件 | 状态码 | 处理行为 |
| --- | --- | --- |
| 访问被 `ADMIN_HOST` 隔离禁用的跨面路由 | `404` | 返回标准 `Not Found` 并注入 `X-Robots-Tag: noindex, nofollow` |
| Cookie 鉴权写请求 `Origin` 或 `Sec-Fetch-Site` 跨源 | `403` | 返回 `{"error":"forbidden","message":"Cross-origin request rejected."}` |
| 解锁尝试或管理鉴权失败触发频率上限 | `429` | 解锁页渲染限流提示；API 返回 `429` 及 `Retry-After: 60` |
| Turnstile 仅配置单个密钥 | `503` | 拒绝服务并提示补齐双密钥配置 |

- **向后兼容性**：`ADMIN_HOST`、`SHARE_ORIGIN`、`TURNSTILE_*` 与 `*_RATE_LIMITER` 绑定均为可选或平滑兼容；未配置 `ADMIN_HOST` 的既有单域名实例升级后无需修改任何本地 CLI 配置。

## 6. 备选方案
- **方案 A：在 KV 中维护已签发 Session ID 列表以支持口令轮换吊销**：每次静态子资源（HTML/JS/CSS/图片）请求都需要额外查一次会话 KV，既拖慢边缘静态响应又成倍消耗 KV 读取额度；将当前口令摘要纳入 HMAC 输入可在零额外存储查询下达到强一致即时吊销，故不采用会话表方案。

## 7. 验证策略与变更清单
- **验证断言**：
  1. 设置 `ADMIN_HOST` 后，对分享域名请求 `/api/shares`、`/api/auth/login` 均返回 `404`，对管理域名请求 `/<slug>/`、`/llms.txt` 均返回 `404`，管理域名 `/robots.txt` 返回全局 `Disallow: /`；
  2. CLI 携带正确 `ADMIN_TOKEN` 连续并发上传 50 个文件不触发 `API_AUTH_RATE_LIMITER`；连续发送错误 `ADMIN_TOKEN` 超阈值后返回 `429`；
  3. 篡改 `mshare_t_<slug>` 的过期时间戳、跨 `slug` 移植 Cookie 值或轮换分享口令后，请求页面与 `.js` 子资源均返回 `401`；
  4. 仅注入 `TURNSTILE_SITE_KEY` 时访问 `token`/`password` 分享返回 `503`，访问 `public` 分享仍正常返回 `200`。
- **变更清单**：
  - `worker/src/crypto.ts`：`signShareSession` / `verifyShareSession` 与 `signAdminSession` / `verifyAdminSession` HMAC 签发校验；
  - `worker/src/index.ts`：`ADMIN_HOST` 双域名路由分流与 `/robots.txt`、`/llms.txt` 主机隔离；
  - `worker/src/admin.ts`：`SHARE_ORIGIN` 解析、Cookie 登录/登出、同源写校验与鉴权失败限流；
  - `worker/src/gate.ts`、`ratelimit.ts`、`turnstile.ts`：门禁限流前置、Turnstile Fail-Closed 判定与 `Path=/<slug>/` Cookie 注入。
