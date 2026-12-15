# 单模块功能提案范例（单一发布模块契约）

> 本范例示范**锁定唯一独立发布模块、面向通用接入方定义契约、核查宿主系统前提与向后兼容**的写法；具体接口形式随目标项目而定。

---

# 提案：`static-hosting` — 支持 Bucket 静态站点按版本 Tag 切换与回滚

## 1. 摘要与归属模块
归属独立发布模块 `static-hosting`。为启用静态站点托管的存储空间（Bucket）新增可选的“版本目录指针（Active Tag）”机制：每次发布将静态产物上传至独立版本前缀，通过原子更新指针完成上线或秒级回滚，无需重传文件。

## 2. 场景与动机
多个前端站点（主页、文档站、活动专题页）直接托管在静态存储上。高频发布时，一旦新版前端资源存在样式错乱或配置错误，调用方需要立即回退至上一可用版本，并保留近期历史版本供排查对比。

一句话需求：在不引入动态网关的前提下，为静态托管空间提供原子切换线上版本与秒级回滚的能力。

## 3. 当前替代做法
调用方每次发布直接覆盖根目录同名文件（如 `index.html` 与资源清单）：
- 覆盖过程中存在新旧 HTML 与静态资源短暂不匹配的窗口；
- 发现线上问题需回滚时，只能重新拉取旧提交跑完整构建并再次全量覆盖上传，耗时数分钟且旧构建环境可能已变化。

## 4. 目标与边界
- **目标**：支持按版本 Tag 隔离存储静态构建产物；支持单次 API 调用毫秒级切换当前生效 Tag；完全兼容未开启该特性的存量 Bucket。
- **不在本次范围内**：不提供按流量比例灰度的动态分流（属边缘网关模块职责）；不负责构建产物的自动编译。
- **外部模块依赖**：CDN 缓存在指针切换后的主动刷新复用 `cdn-purger` 模块现有接口，无需新增外部改造。

## 5. 设计方案

### 5.1 核心规则与状态模型
- 版本指针为 **Bucket 级可选开关**（`versioned_routing: boolean`，默认 `false`）：
  - `false`（默认）：完全走既有根目录直接寻址逻辑，存量 Bucket 零改动、零性能损耗。
  - `true`：Bucket 元数据维护 `active_tag` 字段；外部访问 `/path/to/file` 时，内部映射读取 `/_releases/<active_tag>/path/to/file`。
- 切换 `active_tag` 前必须校验 `/_releases/<target_tag>/index.html` 已存在，防止切向空目录或未传完的版本导致全站 404。
- 历史版本清理由 Bucket 生命周期规则按保留最近 N 个 Tag 自动执行，避免历史产物无限堆积。

### 5.2 接口与命令契约

```http
PUT /v1/buckets/{bucket}/hosting/active-tag
Content-Type: application/json

{
  "tag": "20261215-r2",
  "purgeEntryCache": true
}
```

成功返回 `200 OK`：
```json
{
  "bucket": "site-prod",
  "previousTag": "20261214-r1",
  "activeTag": "20261215-r2",
  "switchedAt": "2026-12-15T06:00:00Z"
}
```

### 5.3 行为示例

```text
当前形式（未开启版本路由）：
GET /pricing.html  -> 读取 Bucket 对象 pricing.html

提议形式（versioned_routing=true, active_tag="v2"）：
GET /pricing.html  -> 读取 Bucket 对象 _releases/v2/pricing.html

回滚至 v1：
PUT /v1/buckets/site-prod/hosting/active-tag {"tag":"v1"}
GET /pricing.html  -> 读取 Bucket 对象 _releases/v1/pricing.html

无效情况（目标版本未上传入口文件）：
PUT /v1/buckets/site-prod/hosting/active-tag {"tag":"v3-incomplete"}
-> 返回 409 Conflict (RELEASE_ENTRY_MISSING)，active_tag 保持 "v1" 不变
```

### 5.4 错误处理、系统前提与兼容性

| 条件 | 状态码与错误码 | 处理行为 |
| --- | --- | --- |
| Bucket 未开启 `versioned_routing` | `400 ROUTING_NOT_ENABLED` | 拒绝切换，提示先启用版本路由并指定初始 Tag |
| 目标 Tag 下缺少 `index.html` | `409 RELEASE_ENTRY_MISSING` | 拒绝切换，原 `active_tag` 保持不变 |
| 并发提交两个不同 Tag 切换 | `200` / `409`（支持可选 `expectedPreviousTag`） | 传入乐观锁参数且不匹配时返回 `409 STALE_TAG` |

- **系统前提与兼容性**：不改变静态托管层无状态、免登录、纯对象读取的前提；未开启开关的存量 Bucket 不读写新元数据字段，回归风险趋近于零。

## 6. 备选方案
- **方案 A：前置 Nginx / 动态 SSR 服务做版本路由**：需维护有状态服务端实例并承担流量转发开销，削弱了对象存储直接托管静态站的简洁性与高可用优势，故不采用。

## 7. 验证策略与变更清单
- **验证断言**：① 默认 Bucket 读写路径与耗时无变化；② 启用版本路由后切换 `v1 -> v2 -> v1`，读取结果立即对应切换且缺失 `index.html` 时切换被拦截；③ 保留最近 10 个版本的定期清理任务不会误删当前 `active_tag` 指向的版本。
- **变更清单**：`bucket-meta` 新增可选字段 `versioned_routing` 与 `active_tag`；静态寻址中间件增加前缀映射分支；CLI 新增 `hosting release switch <tag>` 子命令及集成测试。
