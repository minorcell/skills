# 单模块功能提案范例（单一发布模块契约）

> 本范例示范**锁定唯一独立发布模块、面向通用接入方定义契约、核查宿主系统前提与向后兼容**的写法；具体接口形式随目标项目而定。

---

# 提案：`api-auth` — 支持 API Key 轮换宽限期（双密钥过渡）

## 1. 摘要与归属模块
归属独立发布模块 `api-auth`。为服务间调用的 API Key 新增带可选宽限期（`grace_period_seconds`）的原子轮换接口：签发新密钥的同时允许旧密钥在指定过渡窗口内继续通过校验，消除调用方多实例滚动更新配置期间的鉴权中断。

## 2. 场景与动机
生产环境的下游服务、CI 流水线与定时任务通常在多台节点上并发持有同一个 API Key。执行定期合规轮换时，新密钥写入配置中心并分发至全部运行实例需要数分钟至数小时。

一句话需求：在不中断在线流量的前提下完成单条 API Key 的平滑轮换，并保留同一密钥 ID 的调用审计连续性。

## 3. 当前替代做法
调用方先手动创建第二条新 API Key，逐台替换线上实例配置，观察无流量后再手动删除旧 Key：
- 操作步骤繁琐，旧 Key 经常因遗忘而长期未清理，扩大泄露暴露面；
- 新旧两条 Key 拥有不同的 `key_id`，导致同一业务客户端的配额统计与调用审计日志被切断。

## 4. 目标与边界
- **目标**：保持 `key_id` 与绑定权限不变，单次调用完成新密钥签发与旧密钥倒计时作废；支持密钥疑似泄露时传入 `0` 秒宽限期立即吊销旧密钥；完全兼容存量单密钥校验逻辑。
- **不在本次范围内**：不负责将新密钥自动推送至外部配置中心或第三方托管平台；不改变交互式用户网页登录 Session 的刷新机制（属 `session-manager` 模块职责）。
- **外部模块依赖**：审计日志复用 `audit-log` 模块既有事件通道，仅新增 `api_key.rotated` 事件类型，无阻塞依赖。

## 5. 设计方案

### 5.1 核心规则与状态模型
- 每条 API Key 记录除主密钥摘要 `primary_secret_hash` 外，新增可选的过渡密钥摘要 `retiring_secret_hash` 与过期时间戳 `retiring_expires_at`（默认均为空）。
- **宽限期范围**：`grace_period_seconds` 取值范围为 `0 ~ 604800`（最长 7 天），未传时默认 `86400`（24 小时）；传入 `0` 时立即清空 `retiring_secret_hash`。
- **校验规则**：鉴权中间件按密钥前缀定位 `key_id` 后，优先比对 `primary_secret_hash`；若不匹配且 `now < retiring_expires_at`，再比对 `retiring_secret_hash`。命中过渡旧密钥时正常放行，并在响应头附加 `Warning: 299 - "API key is retiring"` 供调用方监控排查未更新节点。
- **重复轮换保护**：当某条 Key 仍处于过渡宽限期内（`retiring_expires_at > now`）时，若再次调用轮换接口且未显式声明 `force: true`，拒绝执行并返回冲突错误，防止误操作提前挤掉尚未替换完的旧密钥。

### 5.2 接口与命令契约

```http
POST /v1/api-keys/{key_id}/rotate
Content-Type: application/json

{
  "gracePeriodSeconds": 3600,
  "force": false
}
```

成功返回 `200 OK`（新密钥明文仅在此响应中返回一次）：
```json
{
  "keyId": "key_01J9Z8X",
  "newSecret": "sk_live_9f8a7b6c...",
  "retiringKeyValidUntil": "2026-12-15T07:00:00Z",
  "rotatedAt": "2026-12-15T06:00:00Z"
}
```

### 5.3 行为示例

```text
1. 平滑轮换（宽限期 3600 秒）：
POST /v1/api-keys/key_01/rotate {"gracePeriodSeconds": 3600}
-> 宽限期内使用新密钥请求：返回 200 OK
-> 宽限期内使用旧密钥请求：返回 200 OK，附带响应头 Warning: 299 - "API key is retiring"
-> 3601 秒后使用旧密钥请求：返回 401 Unauthorized (KEY_EXPIRED)

2. 紧急泄露吊销（宽限期 0 秒）：
POST /v1/api-keys/key_01/rotate {"gracePeriodSeconds": 0, "force": true}
-> 旧密钥立即返回 401 Unauthorized (INVALID_KEY)，新密钥立即生效

3. 宽限期内误触发二次轮换：
POST /v1/api-keys/key_01/rotate {"gracePeriodSeconds": 3600}
-> 返回 409 Conflict (ROTATION_IN_PROGRESS)，现有主密钥与过渡密钥均保持不变
```

### 5.4 错误处理、系统前提与兼容性

| 条件 | 状态码与错误码 | 处理行为 |
| --- | --- | --- |
| `gracePeriodSeconds` 为负数或超 7 天 | `400 INVALID_GRACE_PERIOD` | 拒绝执行，提示合法数值区间 |
| Key 已处于已吊销终态（`revoked`） | `409 KEY_ALREADY_REVOKED` | 拒绝轮换，已吊销密钥不可复活 |
| 宽限期内未传 `force: true` 重复轮换 | `409 ROTATION_IN_PROGRESS` | 拒绝覆盖，返回当前过渡密钥的剩余到期时间 |

- **系统前提与兼容性**：保持鉴权层无会话、单次哈希缓存查验的性能前提（同一 `key_id` 缓存条目仅增加两个定长可空字段，无需额外查表）；存量未轮换过的 Key 字段为空，既有校验行为与延迟零变化。

## 6. 备选方案
- **方案 A：自动新建一条继承权限的子 Key 并定时删除父 Key**：会导致 `key_id` 变化，下游按 `key_id` 配置的速率限制桶与财务对账聚合全部失效，故不采用。

## 7. 验证策略与变更清单
- **验证断言**：① 轮换后新旧密钥在宽限期内共享同一 `key_id` 的限流配额；② 过渡期届满后无需后台定时清理任务即可在读取时精准拦截旧密钥；③ `gracePeriodSeconds: 0` 能在单次缓存失效周期内立即阻断旧密钥。
- **变更清单**：`api_keys` 存储结构新增可空字段 `retiring_secret_hash` 与 `retiring_expires_at`；鉴权校验函数补充过渡分支与告警响应头；新增 `POST /v1/api-keys/{key_id}/rotate` 接口与对应 CLI `auth key rotate` 命令。
