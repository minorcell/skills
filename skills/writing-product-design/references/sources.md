# 来源与提炼范围

## 来源快照

本技能基于 [goplus/builder 的产品文档目录](https://github.com/goplus/builder/tree/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product) 提炼，整理日期为 2026-12-03，来源提交为 `c1704f4be6641f4e683da56e6f2fce47ec6446a6`。

实际目录为 `docs/product/`，不是 `docs/products/`。目录包含 20 个主题、40 份中英文文件。本次逐篇阅读中文版本，核对英文版本的章节结构及关键修订说明；并未逐句校对全部译文。

下文链接固定到该提交，便于追溯当时依据，不表示当前实现或最新协议。技能抽取的是文档组织方法与产品决策维度，没有复制完整产品规格，也没有将 `docs/develop/` 或 `docs/writing/` 作为本次总结范围。中文文件对应的英文版本为同目录去掉 `.zh` 的文件。

## 各主题的提炼

| 来源 | 主要内容 | 可复用的方法 |
| --- | --- | --- |
| [产品总览](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/index.zh.md) | User、Project、Stage、Sprite、素材及创作路径 | 先建概念和归属关系，再写保存、导入、复用与离线场景；区分对象元数据与内容 |
| [项目类型](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/project-type.zh.md) | 多类型项目与跨页面组织 | 概念和规则独立于 UI；新增类型贯穿用户路径，注明兼容规则及示意类型 |
| [社区](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/community.zh.md) | 发布、版本、改编、关注与喜欢 | 区分工作内容与不可变快照，明确公开性、来源追踪及不同角色的操作 |
| [代码编辑器](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/code-editor.zh.md) | 引用、提示、诊断、补全、助手与运行反馈 | 按上下文列行为矩阵；同一资源在多个入口保持同步；定义反馈保留和清除时机 |
| [动画](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/animation.zh.md) | 动画类型、精灵模型与动画绑定 | 分离视觉效果和业务状态，明确能力前置条件及基础与进阶能力的关系 |
| [素材生成](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/assets-gen.zh.md) | 项目设定、素材设定、生成任务与检索 | 以可用业务对象为产物，说明上下文继承、任务状态、采用时点和成本权衡 |
| [素材编辑](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/assets-edit.zh.md) | 直接编辑、AI 草稿、回退与采用 | 明确版本基线、结果生效、恢复和删除语义，以及关联配置与描述同步 |
| [AI 交互](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/ai-interaction.zh.md) | AI 角色、上下文、命令与响应 | 区分模型回应和动作执行成功，定义反馈、失败与主动中断 |
| [摄像机](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/camera.zh.md) | 世界与视口、位置、缩放与跟随 | 定义容易混淆的坐标语义，以默认值和示例解释隐含机制 |
| [控件](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/widget.zh.md) | 游戏界面元素与通用、专有配置 | 通过位置、遮挡和交互规则划清相邻概念，分别定义共性和类型差异 |
| [物理引擎](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/physics.zh.md) | 舞台与精灵配置、物理模式 | 小功能保持短文档；以全局和对象级配置表达作用范围，检查枚举一致性 |
| [字体](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/font.zh.md) | 字体集合、偏好、覆盖和加载 | 从运行环境限制推导产品规则，区分项目依赖与运行时默认资源 |
| [用户教程](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/tutorial.zh.md) | Copilot 引导、课程、会话与无副作用编辑 | 同时走查学习者和创作者，明确会话生命周期、引导目标和原件隔离 |
| [教程 v2](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/tutorial-v2.zh.md) | 引导式与目标式课程、课程系列 | 从实践问题修订设计，按流程驱动者区分模式，保留旧机制适合的场景 |
| [用户反馈](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/feedback.zh.md) | 反馈、诊断、管理员处理和回复 | 明确同意与采集时点、部分缺失、失败保留、并发终态和通知联动 |
| [站内通知](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/in-product-notification.zh.md) | 消息格式、分类、未读与批量已读 | 共用展示和阅读机制，明确稳定排序、分页与批量操作的时间范围 |
| [授权系统](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/authz.zh.md) | 角色、能力、配额与访问限制 | 让界面权限表达与后端执行一致，用角色和验收矩阵界定能力 |
| [账号系统](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/account.zh.md) | 账号、身份绑定、会话、管理与迁移目标 | 区分账号身份和产品授权，明确系统职责、生命周期和目标状态 |
| [自有 app 登记与接入](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/account-app-integration.zh.md) | app、OAuth client、用户委托与 app 自主访问 | 按主体和授权来源建模，明确稳定标识、停用传播、缓存及业务边界 |
| [Account facades](https://github.com/goplus/builder/blob/c1704f4be6641f4e683da56e6f2fce47ec6446a6/docs/product/account-facades.zh.md) | 多端登录入口、跨入口认证与恢复 | 区分参与者责任，用中断矩阵覆盖取消、过期、回跳丢失与重复事件 |

## 版本差异与使用边界

这些材料同时包含基础设计、专项修订和目标方案，不能合并为一份“当前 Builder 功能事实表”。

| 情况 | 总结时的处理 |
| --- | --- |
| 教程 v2 明确修订并扩展原教程 | 保留 Guided Course，新增 Playground Course；不写成旧课程完全被替代 |
| app 接入文档明确接管 app 登记、OAuth client 与访问授权边界 | 在这些主题内采用专项文档的 app/client 区分，不继续沿用基础账号文档中的一对一简化 |
| 基础账号文档允许 PAR 携带 provider credential handoff，而 facades 文档明确 PAR 不承载第三方凭证 | 保留为范围与版本差异；本技能只提炼职责和恢复方法，不提供混合后的协议流程 |
| 总览把 User Name 视为不可变，账号目标设计把 username 视为可变 handle | 不把“用户名不可变”总结为全局通则；提炼稳定身份与展示字段应明确区分 |
| 授权文档采用 JWT/Casdoor 背景，账号文档描述移除 Casdoor、采用 opaque token 的目标状态 | 区分历史背景与目标设计；不声称已经完成迁移 |
| Project Type 中 comic、robot-app 是示意类型 | 仅说明建模与用户路径，不将其列为已确定产品能力 |
| Physics 文档写“三种模式”却列出四项 | 将其作为数量与枚举不一致的评审案例，不凭猜测删去某项 |
| 文档中的 TODO、划去条目、未来字体 UI、模型生成规划、价格或模型名称 | 保留规划与不确定性；不提升为已交付功能，不复制时效性数字为通用事实 |

## 提炼与补充的区别

概念定义、业务规则、用户故事、职责边界及上述案例来自这些产品文档。技能中的统一文档骨架、选读路由、评审问题和验收表是对这些材料的归纳，不是声称原仓库存在同名规范。

涉及新的认证实现、平台接入或具体 API 用法时，应查阅目标版本的官方资料；本技能不替代协议、安全或平台规范。迁移策略、人工确认方式、重试限制及计费规则也应由目标产品的实际需求决定。
