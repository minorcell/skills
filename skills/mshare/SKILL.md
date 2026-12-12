---
name: mshare
description: 自托管受控静态分享网关 minorcell/mshare 的一体化技能：支持引导用户从零自部署到自己的 Cloudflare 账号（Workers + R2 + KV）并完成 CLI 验收，以及日常使用 mshare CLI 将任意静态 HTML、SPA 或前端构建产物受控发布、续期、轮换口令或下线。
license: MIT
---

# mshare 自部署与受控分享技能

`mshare` 是一个开源、可自部署的私有受控静态分享网关，完整运行在用户自己的 Cloudflare 账号中（Workers + R2 + KV）。本技能覆盖完整生命周期：**首次从零自部署** + **日常发布与管理**。

## 意图路由

收到请求后先判断用户处于哪个阶段：

- **需要自部署**：用户明确提出部署/搭建 `mshare`，或检查发现本地尚未配置自托管网关 → 执行 **「一、从零自部署到 Cloudflare」**。
- **日常发布或管理**：用户已有运行中的 `mshare` 网关，希望发布 HTML/目录、查看列表、续期、轮换口令或下线 → 执行 **「二、日常受控发布与管理」**。

---

## 一、从零自部署到 Cloudflare

### 部署原则

- **绝不泄露密钥**：`ADMIN_TOKEN` 与 `ADMIN_SECRET` 仅通过 `wrangler secret put` 写入 Cloudflare Secrets，禁止写入 `wrangler.jsonc`、`.env` 或任何会被提交到 Git 的文件。
- **先探测、少打扰**：能通过命令自动探测的环境信息直接探测，只向用户询问必要的业务配置。
- **每步幂等**：如果目录、KV Namespace 或 R2 Bucket 已存在，复查并复用，不要盲目覆盖。

### 1. 环境与账号探测

```bash
node -v        # 需要 >= 20
pnpm -v        # 如未安装，可引导执行 corepack enable 或 npm i -g pnpm
wrangler --version
wrangler whoami
```

- 如果 `wrangler` 未安装，建议先 `npm install -g wrangler` 或使用项目内的 `pnpm exec wrangler`。
- 如果 `wrangler whoami` 未登录，暂停并让用户执行 `wrangler login` 完成浏览器授权后再继续。
- 提醒用户确认该 Cloudflare 账号已在 Dashboard 中开通 **R2**。

### 2. 收集最小必要配置

一次性向用户确认以下信息（给出推荐默认值）：

1. **访问域名**：推荐托管在当前 Cloudflare 账号下的自定义子域名（如 `share.example.com`）；若只想先试用，可启用 `workers.dev`。
2. **R2 Bucket 名称**：默认 `mshare-assets`。
3. **Worker 名称**：默认 `mshare`。
4. **本地代码目录**：默认 `./mshare`（若当前目录已是 `mshare` 仓库则直接使用）。

### 3. 拉取仓库与安装依赖

```bash
git clone https://github.com/minorcell/mshare.git
cd mshare
pnpm install
```

### 4. 创建 KV Namespace 与 R2 Bucket

```bash
# 创建 KV（记录输出中的 id；若已存在可用 wrangler kv namespace list 查询复用）
pnpm exec wrangler kv namespace create SHARES_KV

# 创建 R2 Bucket（若提示未开通 R2，先引导用户在 Cloudflare Dashboard 开通）
pnpm exec wrangler r2 bucket create <bucket_name>
```

### 5. 生成 `wrangler.jsonc`

以 `wrangler.example.jsonc` 为模板生成 `wrangler.jsonc`（已在 `.gitignore` 中，不会提交）：

- 填入 `name`、`kv_namespaces[0].id` 与 `r2_buckets[0].bucket_name`。
- **保留默认 `ratelimits` 配置**：模板自带 Workers 原生分层限流 Binding（`UNLOCK_RATE_LIMITER`、`API_AUTH_RATE_LIMITER`、`MISS_RATE_LIMITER`），随 `wrangler deploy` 自动生效，无需在控制台配置 WAF 限流，也不会误伤静态子资源或 `mshare deploy` 多文件上传。
- **自定义域名模式**：保持 `workers_dev: false`，设置 `routes[0].pattern` 为用户域名且 `"custom_domain": true`。
- **`workers.dev` 试用模式**：设置 `workers_dev: true` 并移除 `routes`。

### 6. 生成并写入高熵 Secrets（含可选 Turnstile 无感人机验证）

```bash
ADMIN_TOKEN=$(node -e "console.log(require('node:crypto').randomBytes(24).toString('base64url'))")
ADMIN_SECRET=$(node -e "console.log(require('node:crypto').randomBytes(32).toString('base64url'))")

printf '%s' "$ADMIN_TOKEN" | pnpm exec wrangler secret put ADMIN_TOKEN
printf '%s' "$ADMIN_SECRET" | pnpm exec wrangler secret put ADMIN_SECRET
```

**可选增强：为口令解锁页启用 Cloudflare Turnstile**（若用户需要防多 IP 口令爆破，且已绑定自定义域名）：

1. 优先尝试通过 Wrangler CLI 自动创建 Widget（需 Wrangler ≥ 4.109 且账号具备 `Account.Turnstile:Edit` 权限；切勿在终端或对话中打印返回的 `secret`）：
   ```bash
   # 在静默子 shell 中创建 Widget，将 sitekey 写入 wrangler.jsonc 的 vars.TURNSTILE_SITE_KEY，
   # 将 secret 通过 stdin 直接管道写入 TURNSTILE_SECRET_KEY，不落盘、不回显
   (
     set +x
     set -euo pipefail
     json="$(pnpm exec wrangler turnstile widget create "mshare" --domain "<your-domain>" --mode managed --json)"
     sitekey="$(printf '%s' "$json" | node -e 'const d=JSON.parse(require("fs").readFileSync(0,"utf8")); console.log(d.sitekey||"")')"
     secret="$(printf '%s' "$json" | node -e 'const d=JSON.parse(require("fs").readFileSync(0,"utf8")); console.log(d.secret||"")')"
     test -n "$sitekey" && test -n "$secret"
     printf '%s' "$secret" | pnpm exec wrangler secret put TURNSTILE_SECRET_KEY
     echo "TURNSTILE_SITE_KEY=$sitekey"
   )
   ```
2. 将输出的 `TURNSTILE_SITE_KEY` 写入 `wrangler.jsonc` 的 `"vars": { "TURNSTILE_SITE_KEY": "<sitekey>" }`。
3. **降级策略**：若 `wrangler turnstile` 报权限不足，提示用户可在 Cloudflare Dashboard 手动建 Widget 或直接跳过（默认内置的 `ratelimits` Binding 仍会保底生效；**禁止只配置其中一个变量**，半配置会触发 Fail-Closed 503）。

### 7. 部署 Worker、健康检查与 CLI 验收

```bash
pnpm deploy:worker

# 验证管理 Portal 与防爬虫端点
curl -fsS -I "https://<your-domain>/"
curl -fsS "https://<your-domain>/robots.txt"

# 安装并登录本地 CLI（login 默认校验远端连通性与口令），验证鉴权全链路
npm install -g @minorcell/mshare
mshare login --url "https://<your-domain>" --token "$ADMIN_TOKEN"
mshare whoami
```

### 8. 部署交付清单

完成后向用户汇总：
1. 自托管网关与管理 Portal 地址：`https://<your-domain>/`
2. 管理员口令 `ADMIN_TOKEN`（提醒妥善保存到密码管理器；`ADMIN_SECRET` 仅存于 Cloudflare Secrets，无需手记）
3. 本地 CLI 已安装并完成登录，可直接开始发布页面

---

## 二、日常受控发布与管理

### 前置检查

1. 检查 `which mshare` 与 `mshare --version`；未安装或版本低于 `0.2.0` 时运行 `npm install -g @minorcell/mshare`。
2. 执行 `mshare whoami` 验证登录态与配置来源（配置在 `~/.config/mshare/config.json`，也支持环境变量 `MSHARE_URL` 与 `MSHARE_ADMIN_TOKEN`）。
3. 若尚未部署网关，先按上方 **「一、从零自部署到 Cloudflare」** 引导完成部署，切勿编造或使用他人域名。

### 核心安全护栏

- **禁止默认公开**：除非用户明确要求公开，否则绝不传 `--public` 或 `--mode public`。
- **必须带过期时间**：默认 `7d`，除非用户显式要求长期保留，否则不传 `--ttl never`。
- **路径型相对路径检查**：网关按路径 `https://<your-domain>/<slug>/` 分发，发布前确认静态资源使用相对路径 `./` 而非根路径 `/`（例如前端框架构建需配置 `base: "./"`）。
- **敏感渠道提醒**：若不希望口令出现在 URL 中，使用 `--mode password`（CLI 会直接返回独立口令）。
- **自动化优先 `--json`**：需要解析链接、口令、访问次数或清理统计时，优先追加 `--json` 获取结构化输出。

### 常用命令

```bash
# 登录（自动校验连通性与口令）、检查状态与退出
mshare login --url https://<your-domain> --token <ADMIN_TOKEN>
mshare whoami [--json]
mshare logout

# 发布目录或单文件 HTML（默认 token 模式 + 7 天自动过期；单文件自动映射为 index.html）
mshare deploy ./dist --slug <slug> --ttl 7d [--json]
mshare deploy ./report.html --slug q4-report --ttl 7d

# 开启 SPA 路由回退
mshare deploy ./dist --slug app-demo --spa --ttl 14d

# 仅口令页进入（URL 不带明文 token，CLI 直接输出口令）
mshare deploy ./dist --slug secret-demo --mode password --ttl 7d

# 显式公开（仅在用户明确要求时使用）
mshare deploy ./dist --slug public-demo --public --ttl 7d

# 查看列表、单条详情（含访问次数/口令/版本）、口令滚动、续期、下线与清理
mshare list [--status active|expired|disabled] [--json]
mshare info <slug> [--json]
mshare rotate <slug> [--json]               # 滚动单个分享口令
mshare rotate --all [--json]                # 批量滚动全部在线受控分享口令
mshare update <slug> --ttl 14d --rotate-token
mshare revoke <slug>                        # 立即下线（返回 410）
mshare delete <slug>                        # 彻底删除 KV 与 R2 文件
mshare prune --dry-run                      # 预览待清理的已过期分享项
mshare prune [--json]                       # 一键清理全部已过期分享项
```

### 发布交付检查

1. 向用户明确返回：完整访问链接（`password` 模式分开给出链接与口令）、访问模式（`token` / `password` / `public`）与过期时间。
2. 告知用户也可在 `https://<your-domain>/` 打开简易管理 Portal，随时一键复制链接、续期、轮换口令或下线。
