# agent-ent 开发任务

## 1. 核心实现

- [x] 1.1 完成 FastAPI 平台层、20 张业务表和 SQLite/PostgreSQL SQLAlchemy 2.0 抽象。
- [x] 1.2 实现 Agent 全生命周期、角色版本、模型加密、Skill、知识库、记忆、飞书、Session、审计 API。
- [x] 1.3 实现唯一 veadk 运行时适配器，测试通过协议注入替身，不做 fake/native 降级。
- [x] 1.4 实现先落库后 SSE 广播、执行轨迹、工具调用与 Token 记录。
- [x] 1.5 实现 JWT/PBKDF2/AES-256-GCM/CORS/SHELL_ENABLED 安全闭环。
- [x] 1.6 实现 React 18 + TypeScript 5 + Vite 5 + Tailwind 3 管理台与对话界面。
- [x] 1.7 提供 Docker 单 worker 部署与可复现构建验证命令。

## 2. 验证

- [x] 2.1 编写 19 个 pytest 测试模块、157 个测试函数。
- [x] 2.2 执行后端 pytest 与 Python 编译验证。
- [x] 2.3 执行前端 TypeScript 与 Vite 构建验证。
- [x] 2.4 使用 Python 3.11 解析 `veadk-python==1.1.28` 完整依赖树，修正 FastAPI/Starlette/Uvicorn/cryptography 版本冲突。

## 3. v3 深色侧边栏原型改造

- [x] 3.1 完整读取 v3 原型设计、HTML、交互脚本、样式 token 与浏览器验收记录。
- [x] 3.2 将前端视觉切换为深色侧栏 + 浅灰主区 + Indigo 品牌色，并移除登录页与侧栏内部实现细节。
- [x] 3.3 按 v3 重构 Agent 列表、Agent 详情、Skill 库、知识库与 Chat 页面结构。
- [x] 3.4 后端支持多目录有序 Skill 扫描、全局同名去重、目录统计、审批拒绝与详情 API。
- [x] 3.5 执行后端全量测试、前端 TypeScript/Vite 构建与生产依赖 audit。
- [x] 3.6 完成真实前后端进程与浏览器运行态检查，并修复 SKILL.md 多行 front matter 解析。

## 4. 联调问题修复

- [x] 4.1 对话发送前校验 Agent 模型绑定，veadk 缺失时返回可操作错误提示；veadk 节点名改为合法 Python identifier，修复 agent-1 报错。
- [x] 4.2 移除三个历史内置 Skill，并在启动时清理存量预置数据。
- [x] 4.3 新增 Skill 上传：支持 SKILL.md 与安全 ZIP 包，上传后进入待审批。
- [x] 4.4 模型删除前检查 Agent 绑定与知识库 Embedding 引用；Embedding 模型改为独立必填；连接测试增加等待状态。

## 5. 推理与图标修复

- [x] 5.1 veadk Agent/Runner 名称使用合法 Python identifier，补齐 ARK/OpenAI 默认 Base URL，并对初始化及运行错误脱敏展示原始原因。
- [x] 5.2 为侧栏导航、Chat 标题、消息、工具卡片、附件、发送和会话操作增加 lucide 小图标，保持深色侧栏与浅色主区风格。

## 6. Session、对话与审计体验改造

- [x] 6.1 为 Session API 与界面统一增加 `sess_xxxxxx` 标识，补齐 Agent、消息数、轨迹数、工具数和最近活动时间。
- [x] 6.2 重构 Session 管理与对话双栏工作台，支持搜索筛选、新建/关闭/中断/续跑、SSE 状态和草稿/最终消息原位更新。
- [x] 6.3 重构 Session 详情，按消息与 Trace 时间线展示完整工具输入、输出和运行事件。
- [x] 6.4 新增 Agent 对话审计 API 与页面，支持 Agent/Session/工具/状态/关键词筛选，并关联消息、Token、Trace 和 ToolCall 详情。
- [x] 6.5 操作审计、请求日志、错误统计和执行轨迹补充结构化详情；按用户要求不执行 pytest，仅完成 Python 与 TypeScript 编译检查。

## 7. 模型绑定与 Runtime Tools

- [x] 7.1 修复 Agent 首次绑定时下拉框有显示值但 `modelId` 为空的问题；仅允许选择 LLM 配置，增加保存状态、防重复提交和明确错误提示。
- [x] 7.2 按 veadk 1.1.28 原生 `Agent(tools=[...])` 协议接入四个工具；`search_knowledge` 使用原生 `LoadKnowledgebaseTool` + 只读平台 Backend，不新增第二套工具执行引擎。
- [x] 7.3 工具使用独立数据库会话并写入 ToolCall/Trace；Shell 由环境变量控制（第 8 节调整为默认启用），Skill 正文仅作为不可信工具结果，安装仍需审批且不会自动绑定。
- [x] 7.4 通过 56 项后端定向测试、Python 编译及前端 TypeScript/Vite 构建；核对 veadk 1.1.28 原生工具与知识库源码契约。

## 8. Shell 默认启用

- [x] 8.1 `AGENT_ENT_SHELL_ENABLED` 默认值及部署示例改为 `true`，`run_shell` 不设置命令白名单，可执行服务账号权限内的任意命令。
- [x] 8.2 移除生产环境对 Shell 开关的强制禁用校验，保留密钥、密码和 CORS 检查；文档明确非 OS 沙箱及权限风险。
- [x] 8.3 增加默认启用、生产可用和显式禁用测试，22 项定向测试通过；保留输出截断与 Session 工作目录行为；第 9 节将默认超时调整为 120 秒。

## 9. Shell 超时调整

- [x] 9.1 `run_shell` 默认超时改为 120 秒，可配置范围同步调整为 1–120 秒，并更新工具声明、文档和签名测试。

## 10. 对话时间线与 Session 管理完善

- [x] 10.1 ToolCall Input/Output 改为上下布局；Trace、思考、工具与 Assistant 回复共享同一内容列，左右边界平齐。
- [x] 10.2 采集 veadk thought 事件，为思考和工具分配序号并按时间线展示；失败、中断同样保留已发生事件。
- [x] 10.3 移除旧预检索及人工 `kb_search` 记录，知识检索只由原生 `search_knowledge` 按需执行。
- [x] 10.4 Session 点击新建即创建，首条消息自动命名；新增持久化随机公开 ID、SQLite 回填迁移和会话内 Agent 切换。
- [x] 10.5 新增独立 `/sessions` 列表页，详情页可返回列表或继续对话，Chat 支持通过 `session_id` 定位会话。

## 11. Session 删除与飞书官方扫码创建

- [x] 11.1 新增 Session 删除 API 和对话页/列表页/详情页入口；清理消息、Trace、ToolCall、Token 和会话级记忆，保留操作审计，运行中需先中断。
- [x] 11.2 升级 `lark-oapi==1.9.0`，使用官方 `register_app` OAuth Device Flow、`create_only=True`、应用名称预置和最小机器人 addons 权限。
- [x] 11.3 使用真实官方授权 URL 和标准 QR SVG，删除伪二维码及手工 Secret 确认接口；后台轮询成功自动加密凭据并启动长连接，支持失败和重新扫码。
- [x] 11.4 通过 45 项 Session/飞书/迁移/审计定向测试及前端 TypeScript/Vite 构建。

## 12. 会话标识、标题与 Agent 工作区调整

- [x] 12.1 ToolCall 改为当前 Trace 内顺序号，不再暴露全局数据库 ID；ExecutionTrace 新增持久化随机公开 ID 与 SQLite 回填。
- [x] 12.2 首条消息落库后立即发布 `session_updated`，前端同时乐观更新标题；失败时重新读取服务端状态。
- [x] 12.3 移除先落库/草稿更新等内部说明和正常消息的 Final 标签；ToolCall 展示只保留顺序、状态与耗时。
- [x] 12.4 Session 列表和详情展示输入、输出及总 Token；汇总来自 TokenUsage。
- [x] 12.5 Agent 选择器移到 Session 工作区顶部，只负责筛选和新建；移除已有会话 Agent 修改 API，保持历史 Agent 不变。
- [x] 12.6 通过 59 项相关后端测试及前端 TypeScript/Vite 构建，恢复并验证 Session 删除回归用例。

## 13. 飞书长连接消息修复

- [x] 13.1 恢复 `_process_feishu_message` 共享 helper，Webhook 与长连接 worker 复用同一 Session 映射、消息落库、veadk 推理和发送逻辑。
- [x] 13.2 删除 worker 在 helper 返回后的第二次 `send_feishu_text`，确保每条事件只回复一次。
- [x] 13.3 新增 worker 导入契约及共享 helper 单次发送测试；飞书模块 9 项测试和 Python 编译通过。

## 14. 飞书连接生命周期与事件循环修复

- [x] 14.1 lark `on_message` 不再于常驻 event loop 内直接调用 `asyncio.run()`；业务处理迁移到独立线程的新 loop，并在线程内创建 SQLAlchemy Session，修复协程未 await 和 `FEISHU_WS 502 RuntimeError`。
- [x] 14.2 扫码创建后的首次长连接默认延迟 30 秒启动，避免事件订阅生效前形成陈旧连接；支持 `AGENT_ENT_FEISHU_WS_START_DELAY_SECONDS` 配置及取消延迟任务。
- [x] 14.3 新增真实 running-loop 回调模拟和延迟启动测试；飞书模块 11 项测试、Python 编译和前端构建通过。

## 15. 实时输出、Agent 标识与审计体验

- [x] 15.1 后端工具完成即通过 SSE 推送 `tool_call` 事件；前端实时渲染思考过程和工具调用 Input/Output，完成后由持久化 Trace 替换。
- [x] 15.2 Agent 新增持久化随机 `ag_<hex>` 公开 ID 与 SQLite 回填迁移；多 Agent 管理列表展示随机 ID，名称可点击进入配置页。
- [x] 15.3 Token 用量与执行轨迹返回并展示 Agent 名称、模型名称和 Session 随机 ID。
- [x] 15.4 飞书创建改为按钮 + Modal；修复扫码按钮文案与禁用逻辑；前端 TypeScript/Vite 构建通过。

## 16. 对话流式体验与模型弹窗

- [x] 16.1 后端 `message_draft` 事件补充 `status: draft` 与 `role: assistant`，前端实时渲染流式内容和闪烁光标。
- [x] 16.2 运行提示从技术内部信息改为“正在思考…，回复将实时展示”。
- [x] 16.3 添加模型改为按钮 + Modal 弹窗，与飞书创建模式一致；前端 TypeScript/Vite 构建通过。

## 17. Lark CLI 用户凭证注入

- [x] 17.1 飞书机器人新增可选用户 OAuth Token，使用 AES-256-GCM 加密保存，接口仅返回配置状态，支持替换与清除。
- [x] 17.2 绑定 Agent 执行 Shell 时按机器人配置注入 `LARKSUITE_CLI_USER_ACCESS_TOKEN`、`LARKSUITE_CLI_APP_ID`、`LARKSUITE_CLI_BRAND=feishu`，工具输出中的明文 Token 会被掩码。
- [x] 17.3 创建与编辑弹窗补充 Token 的 OAuth 来源、用户权限、过期与官方文档说明，区分扫码创建机器人与用户授权。

## 18. 飞书用户授权自动获取 Token

- [x] 18.1 移除创建/更新机器人时的手工 Token 参数和前端输入框，改为“用户授权”按钮与飞书官方 OAuth Device Flow 二维码。
- [x] 18.2 后端自动获取并 AES-256-GCM 加密保存用户 Access/Refresh Token，持久化授权状态、到期时间、权限与审核提示；接口不返回任何 Token 明文。
- [x] 18.3 Shell 注入前检查 Token 有效期，支持 Refresh Token 自动刷新；无刷新能力或刷新失败时明确提示重新授权，且不影响普通非 lark-cli 命令。
- [x] 18.4 补充授权成功、拒绝、手工参数失效、Token 刷新和过期重新授权测试，并完成前端构建与 Python 编译检查。
