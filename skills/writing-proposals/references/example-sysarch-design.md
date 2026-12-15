# 跨模块总体方案范例（`SysArch-Design`）

> 本范例基于开源项目 [`minorcell/mshare`](https://github.com/minorcell/mshare) 的系统架构与演进整理，示范如何**界定多个独立发布模块的职责与单向依赖、守护宿主系统基础前提、定位核心开发瓶颈，并将全局架构拆解为正交的子 `Feat-Design` 提案**。与同目录下的 `example-ued-design.md` 及三篇 `example-feat-*.md` 子提案配套阅读。

---

# 总体方案：`mshare` 自托管受控静态分享网关系统架构

## 1. 背景与总体取舍

### 1.1 核心目标（做什么）
构建一套完全运行在用户自有 Cloudflare 账号（Workers + R2 + KV）内的轻量受控静态分享系统，统一承接本地终端（CLI）、AI Coding Agent（Skill）与浏览器管理台（Admin Portal）的静态页面发布、口令门禁、到期回收与日常巡检。

### 1.2 明确边界（不做什么）
- **不引入外部有状态基础设施**：不依赖 MySQL / PostgreSQL / Redis 或中心化协调节点，全部状态与静态产物收敛在单 Worker 绑定的 KV 与 R2 内。
- **不构建多租户账号与组织权限系统**：采用实例级 `ADMIN_TOKEN` 单主体管理模型；不自建 OAuth / SSO 身份提供商。
- **不在网关内做服务端编译或构建**：网关仅接收并托管已构建完毕的静态文件字节流。

---

## 2. 系统与模块职责划分

系统整体包含三个**拥有独立发布周期与分发渠道的物理模块**，各模块内部组件（如路由表、加解密函数、HTML 模板、并发池）随所属模块一同发版，不单独对外暴露：

```text
+------------------------+       HTTPS (/api/*)       +-----------------------------------+
|  mshare-skill          |  calls CLI   +---------->  |  mshare-worker (Cloudflare Edge)  |
|  (minorcell/skills)    | -----------> |  @minorcell |  - Admin API & Embedded Portal UI |
|  Agent 部署与发布引导    |              |  /mshare    |  - Host Isolation & Access Gate   |
+------------------------+              |  (npm CLI)  |  - Immutable R2 Asset Serving     |
                                        +---------->  |  - KV Metadata / Visits / Cron GC |
                                                      +-----------------------------------+
```

| 独立发布模块 | 发布形态与运行环境 | 核心职责边界 | 严格禁止事项（防越界约束） |
| --- | --- | --- | --- |
| **`mshare-worker`** | Cloudflare Worker 服务（绑定 `ASSETS_R2`、`SHARES_KV` 与原生 `ratelimits`） | 1. 域名级路由隔离（管理端 vs 分享端）；<br>2. `/api/*` 管理接口与内嵌单页 Admin Portal；<br>3. `/<slug>/*` 统一访问门禁、口令加解密、签名会话校验、防爆破限流与安全响应头注入；<br>4. R2 静态资源读取、动态 `/robots.txt` 与 `/llms.txt` 生成、Cron 定时存储回收。 | 不保存 Cloudflare 账号级 API Token；不在读路径执行重型跨键事务。 |
| **`@minorcell/mshare`** | npm 独立发版 CLI 包（Node.js ≥ 20 原生 ESM，**零运行时第三方依赖**） | 1. 本地目录扫描、单文件 HTML 映射与 MIME 推断；<br>2. 受控并发流式上传文件并提交版本切换；<br>3. 本地网关凭证读写（`~/.config/mshare/config.json`）及全生命周期管理命令（`login/deploy/list/info/update/rotate/revoke/delete/prune`），支持 `--json` 机器可读输出。 | **严禁直接引用或打包 `worker/src/*` 下的 `.html` 模板及 Cloudflare 运行时专属对象**，确保编译产物在原生 Node.js 下零打包魔改即可运行；不直接操作 R2/KV SDK，所有变更一律经网关 `/api/*` 完成。 |
| **`mshare-skill`** | Agent Skill 规范包（发布于 `minorcell/skills`） | 1. 引导用户通过 Wrangler 在自有账号完成 KV、R2、Secrets 与可选 Turnstile 的幂等初始化部署；<br>2. 在日常对话中调用 `@minorcell/mshare` CLI 完成受控发布与口令管理，默认执行防误公开安全约束。 | 不在仓库或配置文件中落盘任何明文 `ADMIN_TOKEN` / `ADMIN_SECRET` / `TURNSTILE_SECRET_KEY`。 |

---

## 3. 核心系统前提与隔离策略

本系统赖以保持极简、高可用与安全的四项底层前提，任何子模块迭代均不得破坏：

### 3.1 不可变版本存储与原子指针切换前提
- **问题**：静态站点包含入口 `index.html` 与数十个 JS/CSS/数据文件，逐文件原地覆盖会导致发布窗口期内线上访客读到半新半旧的损坏页面，且上传中断会直接破坏线上版本。
- **架构前提**：R2 对象键强制按 `releases/<slug>/<rev>/<filePath>` 组织，每个 `rev` 一旦写入永不原地修改；KV 主记录 `share:<slug>` 中的 `activeRev` 字段是线上生效版本的**唯一权威指针**。只有全部文件上传完毕并调用 `POST /api/shares/:slug/commit` 原子写入 KV 后，新版本才对外可见。

### 3.2 高频读路径与低频管理写路径分离前提
- **问题**：Cloudflare KV 为最终一致键值存储，不支持跨字段原子部分更新。若访客每次打开分享页都在读路径执行“读取 `ShareRecord` → `visits + 1` → 整条写回 `share:<slug>`”，一旦与管理员的 `revoke`（停用）或 `rotate`（轮换口令）并发，读路径的旧快照写回会直接覆盖管理操作，导致**已停用分享被访客流量“复活”**；且 KV 写入偶发报错或配额抖动会直接打挂页面访问。
- **架构前提**：`share:<slug>` **仅允许管理接口写入**；读路径访问计数彻底拆分至独立 KV 键 `visits:<slug>`，并通过 `ctx.waitUntil` 异步吞吐错误——计数失败绝不阻断 `200 OK` 页面响应。

### 3.3 不可信分享内容与管理面的浏览器同源（Origin）隔离前提
- **问题**：分享网关托管的 HTML 可能包含第三方脚本或大模型生成的任意前端代码。若管理台（`/`、`/api/*`）与分享内容（`/<slug>/*`）共处同一域名，即便管理会话采用 `HttpOnly; SameSite=Strict` Cookie，分享页面内的脚本在管理员已登录状态下仍可发起同源 `fetch('/api/shares')` 请求，浏览器会自动附带管理 Cookie。
- **架构前提**：网关原生支持可选 `ADMIN_HOST`（如 `admin.share.example.com`）与 `SHARE_ORIGIN`（如 `https://share.example.com`）双域名物理隔离——配置后分享域名对 `/` 与 `/api/*` 一律返回 `404`（彻底切断同源攻击面），管理域名对 `/<slug>/*` 一律返回 `404`；未配置时平滑保持单域名兼容并辅以 `Origin` / `Sec-Fetch-Site` 写操作校验。

### 3.4 默认安全闭合（Fail-Closed）前提
- 未知状态、半配置状态（如仅配置了 `TURNSTILE_SITE_KEY` 却漏配 `TURNSTILE_SECRET_KEY`）、口令轮换后的旧浏览器 Cookie，一律按拒绝访问处理（分别返回 `503` 或 `401`），绝不因容错降级而绕过鉴权。

---

## 4. 核心开发瓶颈与推进里程碑

制约三大模块并行推进的**最高优先级开发瓶颈**是：**锁死管理端两阶段发布 HTTP 契约（`PUT .../files/*` + `POST .../commit`）与 `ShareAdminView` JSON 数据结构**。该契约定稿后，`mshare-worker` 内部实现、`@minorcell/mshare` CLI 与 `mshare-skill` 即可完全解耦并行开发：

- **M1（核心闭环）**：敲定存储模型与管理 API 契约，交付 `mshare-worker` 基础门禁/资源服务与 `@minorcell/mshare` 核心发布命令。
- **M2（安全加固与 CLI 完整治理）**：落地 `ADMIN_HOST` 同源物理隔离、签名 Cookie 即时吊销、Workers 原生分层限流 + 可选 Turnstile，以及 CLI 全生命周期命令（`info` / `rotate` / `prune` / `--json`）。
- **M3（长期运行回收与公开检索发现）**：落地 Cron 定时 R2 过期/孤儿版本回收、公开模式缓存细分策略，以及显式 `indexable` 开关驱动的动态 `/robots.txt` 与 `/llms.txt`。

---

## 5. 正交子提案拆分清单

本架构总纲由以下相互独立、边界正交的单模块子提案承接落地：

| 子提案标题 | 归属模块 | 提案类型 | 前置依赖 | 计划阶段 | 参考范例文件 |
| --- | --- | --- | --- | --- | --- |
| 不可变版本发布协议、KV 计数分离与 R2 定时回收机制 | `mshare-worker` | 单模块提案（`Feat-Design`） | 无（核心契约瓶颈，最先定稿） | M1 → M3 | [`example-feat-worker-storage.md`](example-feat-worker-storage.md) |
| 管理端 `ADMIN_HOST` 同源隔离、签名会话吊销与原生分层限流 | `mshare-worker` | 单模块提案（`Feat-Design`） | 基础门禁与存储契约 | M2 | [`example-feat-worker-security.md`](example-feat-worker-security.md) |
| CLI 全生命周期管理闭环、受控并发流式上传与 `--json` 契约 | `@minorcell/mshare` | 单模块提案（`Feat-Design`） | `/api/shares` 管理契约定稿 | M1 → M2 | [`example-feat-cli-lifecycle.md`](example-feat-cli-lifecycle.md) |
| 读路径访问计数 KV 写入异常静默降级 | `mshare-worker` | 微提案（单一可靠性规则） | `visits:<slug>` 独立键已落地 | M2 补丁 | [`example-micro.md`](example-micro.md) |
