# 单模块子提案范例三：CLI 生命周期与机器可读契约（`Feat-Design`）

> 本范例承接 [`example-sysarch-design.md`](example-sysarch-design.md) 子提案清单第 3 项，锁定唯一独立发布模块 `@minorcell/mshare`（npm CLI），完整示范**客户端模块边界守护、受控并发流式上传、危险批量操作（`prune` vs `revoke`）的安全语义，以及面向脚本与 AI Agent 的 `--json` 输出契约**。

---

# 提案：`@minorcell/mshare` — CLI 全生命周期管理、受控并发上传与 `--json` 契约

## 1. 摘要与归属模块
归属独立发布 npm 模块 `@minorcell/mshare`（`cli/`）。在零运行时第三方依赖且不反向引用 `worker/` 运行时模板的前提下，补齐从网关登录预检（`login` / `whoami` / `logout`）、受控并发流式发布（`deploy`）到日常巡检与应急治理（`list --status` / `info` / `update` / `rotate` / `revoke` / `delete` / `prune`）的完整命令行契约，并为所有数据类命令提供统一的 `--json` 机器可读输出。

## 2. 场景与动机
1. **`password` 模式发布与轮换后缺少口令回显**：`password` 模式的分享 URL 不含 `?token=` 参数；若 CLI 发布或轮换后只打印 URL，使用者被迫额外打开浏览器登录管理台才能查到刚生成的随机口令。
2. **多文件前端产物串行上传慢、无上限全并发又易触发连接重置**：现代 SPA 构建目录常含数十至上百个静态资源；纯串行上传耗时过长，而一次性 `Promise.all` 全并发在大目录或大文件下易打爆本地内存与边缘连接限制。
3. **配置填错延迟暴露**：`login` 若只做本地文件写入，输错域名（例如漏写 `admin.` 子域）或填错 `ADMIN_TOKEN` 要等到下次 `deploy` 才报错，甚至覆盖掉原本可用的旧配置。
4. **过期清理与手动临时停用的语义易混淆**：用户需要一键清理已自然过期的历史分享释放存储，但绝不能误删管理员临时手动停用（`revoke` / `disabled`）拟后续恢复的分享。
5. **AI Agent Skill 与 CI 脚本解析脆弱**：人类可读的多列对齐文本表在 `slug` 较长或字段扩展时难以稳定解析，自动化调用方需要结构稳定的标准输出与错误退出码约定。

一句话需求：为终端用户、CI 流水线与 AI Agent 提供零外部依赖、传输高效、边界安全且输出可编程的完整 CLI 生命周期工具。

## 3. 当前替代做法
- 查 `password` 口令与访问量：发布后手动登录网页管理台查看。
- 批量轮换口令或清理过期项：执行 `mshare list` 后人工挑选 `slug`，逐条手动运行 `update` 或 `delete`。

## 4. 目标与边界
- **目标**：
  - 全部生命周期操作在终端单条命令闭环，支持环境变量（`MSHARE_URL` / `MSHARE_TOKEN`）优先于本地配置文件（`~/.config/mshare/config.json`，权限 `0600`）的无状态 CI 调用；
  - `deploy` 支持单文件（自动映射为远端 `index.html`）与递归目录，采用有界并发池（默认上限 `6`）与流式文件体传输；
  - 所有查询与变更命令统一支持 `--json`，失败时以非零退出码终止；
  - 严格守住原生 Node.js ESM 模块边界，确保 `npm pack` 独立安装后不依赖任何打包器或 Cloudflare 专属包。
- **不在本次范围内**：
  - 不修改 `mshare-worker` 服务端存储结构（完全基于已锁定的 `/api/shares` REST 协议通信）；
  - 不引入交互式全屏 TUI 或第三方命令行解析框架（如 `commander` / `chalk`）；
  - 不支持同一配置文件内管理多套命名 Profile（多环境通过 `MSHARE_URL` / `MSHARE_TOKEN` 环境变量切换）。
- **外部模块依赖**：依赖 `mshare-worker` 已定稿的 `GET/POST/PUT/PATCH/DELETE /api/shares*` 接口与 `ShareAdminView` 响应契约；共享纯逻辑 MIME 映射抽离至纯 TypeScript 无副作用文件，禁止触碰 `.html` 模板模块。

## 5. 设计方案

### 5.1 核心规则与安全约束
1. **凭证优先级与安全落盘**：读取配置时固定按 `环境变量 (MSHARE_URL + MSHARE_TOKEN) > 本地配置文件 (~/.config/mshare/config.json)` 解析；写入配置文件时目录权限设为 `0700`、文件权限设为 `0600`。
2. **`login` 预检保护**：`mshare login --url <url> --token <token>` 默认先向 `<url>/api/shares` 发起一次 `Bearer` 鉴权探测；若网络不可达、返回 `404`（如误填了已开启隔离的分享域名）或 `401`，直接报错退出且**保留原本地配置文件不被覆盖**；仅显式传入 `--skip-verify` 时允许离线写入。
3. **有界并发与部分失败中止**：`deploy` 生成唯一版本标识 `rev`，通过固定并发上限 `DEFAULT_CONCURRENCY = 6` 的工作池上传文件（大文件直接以文件流 + 精确 `Content-Length` 发送）；**只要任一文件上传失败，立即汇总失败文件路径报错退出，绝不调用 `/commit`**，确保远端旧生效版本不受影响。
4. **`rotate --all` 与 `prune` 的精确状态过滤**：
   - 客户端统一按 `getShareStatus(item)` 推导三态：`!enabled -> "disabled"`，`expired -> "expired"`，其余为 `"active"`。
   - `mshare rotate --all`：**仅**对 `status === "active" && mode !== "public"` 的分享项执行口令轮换；跳过 `public`、`expired` 与 `disabled` 项。
   - `mshare prune`：**仅**对 `status === "expired"` 的分享项执行 `DELETE`（支持 `--dry-run` 仅列出待删清单不执行删除）；**严禁删除 `active` 或 `disabled`（手动停用）的分享项**。
5. **互斥参数前置拦截**：在发起任何网络请求前校验参数合法性——例如同时传入 `--indexable` 与 `--no-indexable`、或将 `--indexable` 与 `--mode token|password` 组合时，直接在本地参数校验阶段报错退出。

### 5.2 命令与输出契约

| 命令与参数 | 人类可读默认输出（`stdout`） | `--json` 模式输出（`stdout`，单行紧凑 JSON） |
| --- | --- | --- |
| `mshare login --url <u> --token <t> [--skip-verify]` | 验证结果与配置文件保存路径 | `{"ok":true,"url":"...","verified":true}` |
| `mshare whoami [--json]` | 当前生效 URL、凭证来源（`env`/`file`）与远端连通状态 | `{"url":"...","source":"env"\|"file","authenticated":true}` |
| `mshare logout` | 已移除本地配置提示 | `{"ok":true,"removed":true}` |
| `mshare deploy <path> --slug <s> [--mode token\|password\|public] [--public] [--indexable\|--no-indexable] [--ttl 7d] [--spa] [--token <t>] [--rotate-token] [--json]` | 打印 `URL:`、`Mode:`、`Expires:`；**当 `mode === "password"` 时额外打印 `Token: <token>` 行** | 完整 `ShareAdminView` 对象 |
| `mshare list [--status active\|expired\|disabled] [--json]` | 对齐列表（`SLUG`、`STATUS`、`MODE`、`VISITS`、`EXPIRES`、`URL`） | `{"items": ShareAdminView[]}` |
| `mshare info <slug> [--json]` | 单条完整详情（含 `ActiveRev`、`Token`、`SPA`、`Indexable`、`Visits`、`ShareUrl`） | 完整 `ShareAdminView` 对象 |
| `mshare update <slug> [options] [--json]` | 更新后的 `URL:`、`Mode:`、`Status:`（`password` 模式含 `Token:`） | 更新后的 `ShareAdminView` 对象 |
| `mshare rotate <slug> \| --all [--json]` | 单条打印新 `URL:` 与 `Token:`；`--all` 打印每条轮换后的新链接/口令摘要 | 单条为 `ShareAdminView`；批量为 `{"rotated": ShareAdminView[]}` |
| `mshare revoke <slug>` | 确认已立即下线（线上返回 `410`） | `ShareAdminView`（`enabled: false`） |
| `mshare delete <slug>` | 确认已永久删除 KV 与 R2 资源 | `{"ok":true,"deleted":"<slug>"}` |
| `mshare prune [--dry-run] [--json]` | 列出匹配的过期 `slug` 清单及删除计数（空列表提示无过期项） | `{"dryRun":boolean,"deleted":string[]}` |

### 5.3 行为示例

```text
# 1. password 模式发布：直接回显独立口令，便于链接与口令分开发送
$ mshare deploy ./dist --slug board-deck --mode password --ttl 3d --spa
Deployed 'board-deck' (rev: 20261215-9f2c1a, 14 files)
  URL:     https://share.example.com/board-deck/
  Mode:    password (SPA)
  Token:   7c4e91a0b3d28f16e5a409c1
  Expires: 2026-12-18T06:00:00.000Z

# 2. Agent / CI 使用 --json 获取确定性结构
$ mshare info board-deck --json
{"slug":"board-deck","activeRev":"20261215-9f2c1a","mode":"password","token":"7c4e91a0b3d28f16e5a409c1","shareUrl":"https://share.example.com/board-deck/","expiresAt":"2026-12-18T06:00:00.000Z","enabled":true,"expired":false,"spa":true,"indexable":false,"visits":3,"createdAt":"...","updatedAt":"..."}

# 3. 批量过期清理预览与执行（不触碰 disabled 项）
$ mshare prune --dry-run --json
{"dryRun":true,"deleted":["old-report-nov","temp-chart-01"]}

# 4. 非法组合在本地前置拦截（零网络请求，非零退出码）
$ mshare deploy ./report.html --slug s1 --mode token --indexable
Error: --indexable can only be used with --mode public (or --public).
# exit code: 1
```

### 5.4 错误处理、系统前提与兼容性

| 条件 | CLI 行为与退出码 | 副作用保证 |
| --- | --- | --- |
| 本地未登录且未设 `MSHARE_URL` / `MSHARE_TOKEN` | `stderr` 提示先执行 `mshare login`，退出码 `1` | 不创建空配置文件 |
| `login` 远端返回 `401` / `404` 或网络超时 | `stderr` 打印具体 HTTP 状态与原因，退出码 `1` | **本地已有 `config.json` 原样保留** |
| `<path>` 不存在，或目录内缺少 `index.html`（非单 HTML 文件时） | 上传前本地报错指明缺失入口文件，退出码 `1` | 零远端上传请求 |
| 多文件上传中第 K 个文件返回 `5xx` 或断网 | 等待当前在途请求结束后立即中止，打印失败文件名，退出码 `1` | **不调用 `/commit`**，线上旧版本完好 |

- **系统前提与兼容性**：保持 `package.json` 的 `dependencies` 为空（100% 使用 Node.js ≥ 20 内置 `fs`、`path`、`crypto`、`fetch`）；在 CI 中增加 `npm pack` 隔离目录安装冒烟测试（`scripts/smoke-npm-pack.mjs`），杜绝误引入未发布开发依赖或 Worker `.html` 模板导致外部用户安装后启动崩溃。

## 6. 备选方案
- **方案 A：打包阶段用 esbuild 将 CLI 编译为单文件 bundle**：虽可掩盖跨目录引用 `.html` 模板的问题，但会让发布产物失去可读源码堆栈且掩盖模块边界污染；通过抽离纯逻辑 `mime.ts` 并用原生 `tsc` 编译 + `npm pack` 冒烟校验能从根源锁死模块边界，故不采用打包掩盖方案。

## 7. 验证策略与变更清单
- **验证断言**：
  1. `login` 鉴权失败时原配置文件内容与 `mtime` 不变；`MSHARE_URL` 环境变量存在时覆盖本地文件配置且 `whoami --json` 显示 `"source": "env"`；
  2. 构造 20 个文件的目录执行 `deploy`，断言任意时刻并发 `PUT` 请求数不超过 `6`，模拟其中 1 个文件失败时 `/commit` 调用次数为 `0`；
  3. 同时存在 `active`、`disabled`、`expired` 三类分享时，`prune` 仅向 `expired` 项发送 `DELETE`，`rotate --all` 仅向非公开 `active` 项发送轮换请求；
  4. 独立临时目录执行 `npm pack` 安装后运行 `mshare --version` 与 Miniflare 端到端发布、解锁、轮换、清理全链路通过。
- **变更清单**：
  - `cli/src/config.ts`：环境变量优先级合并与 `0600` 权限读写；
  - `cli/src/files.ts`：单文件 `index.html` 映射、入口校验与流式读取；
  - `cli/src/client.ts`：REST 客户端封装与结构化错误映射；
  - `cli/src/commands.ts` & `cli/src/index.ts`：全套命令路由、有界并发池、`--json` 输出与退出码控制；
  - `scripts/smoke-npm-pack.mjs`：发包隔离环境冒烟校验脚本。
