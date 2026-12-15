# 微提案范例（单一小变更）

> 本范例示范单一规则或小参数变更的**篇幅尺度与行为契约深度**；具体命令与规则随目标项目而定。

---

### 提案内容

为 `mshare list` 与 `mshare info <slug>` 命令新增 `--json` 可选参数：
- 传入 `--json` 时，向标准输出打印单行紧凑 JSON（UTF-8），不输出表格边框、颜色控制符与交互提示。
- 未传入 `--json` 时，保持现有终端表格输出不变。
- 命令执行失败时，向标准错误输出 `{ "error": { "code": "<ERROR_CODE>", "message": "<描述>" } }` 并以非零状态码退出。

```text
$ mshare info demo-report --json
{"slug":"demo-report","status":"active","expiresAt":"2026-12-22T08:00:00Z","url":"https://share.example.com/s/demo-report"}

$ mshare info missing-slug --json
# stderr: {"error":{"code":"NOT_FOUND","message":"Share 'missing-slug' does not exist"}}
# exit code: 1
```

### 背景与动机

自动化脚本与 Coding Agent 调用 CLI 发布或巡检分享项时，需要读取准确的到期时间与状态字段。解析人类可读的对齐表格容易因列宽截断或文案微调而出错。

### 当前替代做法

调用方通过正则表达式截取终端表格文本，字段超长折行时解析失败；或直接绕过 CLI 拼接底层管理端 HTTP 请求，重复处理鉴权配置。
