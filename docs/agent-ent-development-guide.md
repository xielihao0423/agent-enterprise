# agent-ent 开发文档：从零构建企业级 Agent 平台

> 本文档面向“从零实现同类系统”的开发者 / Agent，内容以仓库当前实现为准，不描述未落地的规划。
> 阅读顺序建议：第 1~3 章建立全局认识 → 第 4 章逐模块实现 → 第 6 章对照数据模型与接口 → 第 7 章按里程碑推进 → 第 9~10 章避坑。
>
> 代码基线：`veadk-python==1.1.28`、FastAPI + SQLAlchemy 2.0、React 18 + Vite + TypeScript + Tailwind CSS。
> 文档中路径均相对于仓库根目录 `agent-ent/`。

## 目录

1. [项目定位与能力边界](#1-项目定位与能力边界)
2. [整体架构与技术栈](#2-整体架构与技术栈)
3. [目录结构](#3-目录结构)
4. [后端核心模块](#4-后端核心模块)
5. [前端结构](#5-前端结构)
6. [数据模型与关键接口](#6-数据模型与关键接口)
7. [从零搭建的开发顺序与里程碑](#7-从零搭建的开发顺序与里程碑)
8. [部署运行方式](#8-部署运行方式)
9. [测试策略](#9-测试策略)
10. [已知坑与设计取舍](#10-已知坑与设计取舍)
11. [附录：二次开发入口清单](#11-附录二次开发入口清单)

---

## 1. 项目定位与能力边界

### 1.1 一句话定位

agent-ent 是一个**面向小团队私有化部署的单租户 Agent 管理平台**：把 Agent 的角色文件、模型、Skill、知识库、长期记忆和飞书机器人统一纳管，提供管理台、会话界面、执行轨迹与审计能力。推理运行时优先委托 [veadk-python](https://github.com/volcengine/veadk-python) 的 `Agent` / `Runner`，同时保留原生 OpenAI 兼容调用作为可配置的降级路径。

### 1.2 规模与场景假设

| 维度 | 假设 | 对设计的影响 |
|------|------|--------------|
| 租户 | 单租户，私有化部署 | 没有 `tenant_id`，所有数据全局可见；权限只有“登录/未登录”和管理员标记 |
| 用户规模 | < 50 人 | 单进程、SQLite 足够；不需要分布式会话与配额 |
| Agent 数量 | < 10 个 | Agent 列表全量返回、前端不做虚拟滚动 |
| 部署形态 | 单实例 / 单 worker | SSE 事件总线、运行线程、飞书长连接都在进程内 |
| 数据规模 | 知识库文档数量中小规模 | 分块向量存 JSON 列，检索在 Python 内存中计算余弦，不引入向量数据库 |

### 1.3 能力范围

| 模块 | 已实现能力 | 关键代码 |
|------|------------|----------|
| 多 Agent 管理 | 创建、编辑、启停、软删除、恢复、复制；`?purge=true` 物理删除并清理关联数据 | `backend/app/routers/agents.py` |
| 角色文件 | `Agent.md` / `USER.md` / `IDENTITY.md` / `SOUL.md` 四类文件，版本快照、历史列表、回溯（回溯生成新版本） | `backend/app/routers/role_files.py` |
| 模型配置 | ARK / OpenAI 两类供应商；AES-256-GCM 加密凭据、掩码返回、连接测试、Embedding 测试；按 Agent 绑定模型与 `temperature / max_tokens / top_p` | `backend/app/routers/model_providers.py`、`backend/app/crypto.py` |
| Skill | 平台 Skill CRUD、预置技能、审批安装、本机目录扫描与显式绑定、启停、版本升级提示、URL 安装、SkillHub CLI 搜索/安装 | `backend/app/routers/skills.py`、`backend/app/services/skill_*.py`、`external_skills.py` |
| 知识库 | 知识库 CRUD、PDF/DOCX/TXT/MD/CSV 上传、解析分块、API/本地哈希向量、混合检索、按 Agent 绑定 Top-K 与阈值、独立试检索、重建索引 | `backend/app/routers/knowledge_bases.py`、`backend/app/services/rag.py` |
| 长期记忆 | Agent / 用户 / 会话三级作用域；自动或手动写入；按查询相关性注入；按作用域查看与清理 | `backend/app/services/memory.py`、`backend/app/routers/memories.py` |
| 飞书机器人 | 机器人 CRUD、App Secret 加密、1:1 绑定 Agent、长连接与 Webhook、单聊/群聊会话映射、文本与文件/图片附件 | `backend/app/services/feishu.py`、`backend/app/routers/feishu_bots.py` |
| 对话与 Session | 多会话、上下文隔离、消息历史、执行轨迹、中断/续跑/关闭、附件上传、SSE 实时推送 | `backend/app/routers/sessions.py`、`backend/app/services/runtime.py`、`session_events.py` |
| 运维 | 操作审计、Token 用量、错误统计、请求日志、执行轨迹 | `backend/app/routers/metrics.py`、`backend/app/services/audit.py`、`logging_setup.py` |

### 1.4 明确的非目标 / 当前不支持

- 多租户隔离、计费、配额、组织架构与细粒度 RBAC。
- 飞书卡片消息、交互按钮回调；首期只支持文本、文件、图片（图片按文件落盘）。
- Skill 在线编辑器、知识库分块在线编辑、文档增量同步。
- 移动端适配；前端按桌面端设计（侧边栏固定 240px，内容区最大 1320px）。
- 多实例 / 多 worker 的 SSE 与飞书长连接；当前是单进程内组件。
- 向量数据库 / ANN 检索；当前是全量分块内存打分。
- 生产级数据库迁移框架；当前用 SQLAlchemy `create_all` + 启动时补列。

### 1.5 贯穿全局的设计原则

1. **平台层与运行时适配器分离**：业务数据、上下文组装、持久化在平台层；`veadk` / `native` / `fake` 只是 `generate_reply()` 内部的分支。升级 veadk 时不改路由与数据模型。
2. **失败显式，不静默降级**：`RUNTIME_ENGINE=veadk` 下 veadk 缺失或异常会直接抛 `LLMError`；只有显式 `auto` 才回退原生调用。知识库显式 Embedding 配置失败会让文档索引失败，而不是悄悄换供应商。
3. **先落库再广播**：消息、状态、删除事件都在数据库 `commit()` 之后发布；避免事务回滚但客户端已收到事件。
4. **能力可观测**：每次运行写 `execution_traces`；工具调用写 `tool_calls`；知识库命中/未命中写 `knowledge` 诊断；请求、运行、检索、索引共享 `request_id` 日志上下文。
5. **外部内容不可信**：外部 Skill 正文不进入 system prompt；URL 安装只接受白名单域名的 `SKILL.md`；Shell 默认为只读白名单且明确声明“不是沙箱”。

---

## 2. 整体架构与技术栈

### 2.1 技术栈清单

| 层 | 选型 | 版本/约束 | 说明 |
|----|------|-----------|------|
| 后端框架 | FastAPI | `>=0.115,<1.0` | 路由、依赖注入、SSE `StreamingResponse` |
| ORM | SQLAlchemy 2.0 | `>=2.0,<3.0` | `Mapped` / `mapped_column` 声明式模型 |
| 数据库 | SQLite（默认）/ PostgreSQL | 默认 `sqlite:///./data/platform.db` | `DATABASE_URL` 切换；SQLite 需显式清理关联数据 |
| 配置 | pydantic-settings | `>=2.4,<3.0` | 环境变量 + `backend/.env` |
| 鉴权 | PyJWT + PBKDF2-SHA256 | `PyJWT>=2.8` | 密码 260,000 次迭代；JWT HS256；登出写 `revoked_tokens` |
| 凭据加密 | cryptography AES-256-GCM | `cryptography>=42.0` | `ENCRYPTION_KEY` 经 SHA-256 派生 32 字节密钥；密文前缀 `v1:` |
| 模型调用 | httpx | `>=0.27,<1.0` | 直接调用 OpenAI 兼容 `/chat/completions` 与 `/embeddings` |
| Agent 运行时 | veadk-python | 固定 `1.1.28` | 内部依赖 google-adk、litellm、volcengine SDK 等，安装较重 |
| 文档解析 | pypdf / python-docx | `>=4.2` / `>=1.1` | PDF、DOCX；TXT/MD/CSV/JSON 直接按文本读取 |
| 飞书长连接 | lark-oapi | 可选 `>=1.4.0` | 未安装时长连接状态为 `unsupported`，可改用 Webhook |
| 前端 | React 18 + TypeScript 5 + Vite 5 | — | 单页应用，React Router 6 |
| 样式 | Tailwind CSS 3 | 自定义 `brand` 色板 | 无组件库，`components/ui.tsx` 提供基础组件 |
| Markdown 渲染 | react-markdown + remark-gfm | — | 助手消息支持 GFM |
| 图标 | lucide-react | — | 全站图标 |
| 测试 | pytest + FastAPI TestClient | `pytest>=8.0` | 默认 `RUNTIME_ENGINE=fake`，不调用真实模型 |

### 2.2 运行时架构图

```
┌──────────────────────────────────────────────────────────────────────────┐
│ 浏览器（React SPA）                                                       │
│  管理台 / 对话页 / Session 详情 / 审计                                    │
│  REST: fetch + Bearer Token       SSE: fetch 读取 text/event-stream       │
└───────────────┬──────────────────────────────────┬───────────────────────┘
                │ /api/v1/*                        │ /api/v1/sessions/{id}/events
                ▼                                  ▼
┌──────────────────────────────────────────────────────────────────────────┐
│ FastAPI（backend/app/main.py）                                            │
│  RequestContextMiddleware（request_id、访问日志、响应头回写）              │
│  routers: auth / agents / role-files / model-providers / skills /         │
│           knowledge-bases / memories / feishu-bots / sessions /           │
│           metrics / uploads                                               │
│  deps: DbDep、CurrentUser、PaginationDep、get_current_user_ephemeral       │
└───────────────┬──────────────────────────────────────────────────────────┘
                │
                ▼
┌──────────────────────────────────────────────────────────────────────────┐
│ services 层                                                              │
│  runtime.generate_reply()                                                │
│    ├─ build_instruction()  角色文件 + Skill + 记忆 + 知识库 + 附件路径     │
│    ├─ veadk 路径：VeadkAgent + VeadkRunner + ADK SSE 事件流               │
│    │    工具：知识库 / install_skill / SkillHub / run_shell / 内置工具     │
│    │    回调：before/after/error → ToolCallRecorder                       │
│    └─ native 路径：llm.chat_completion() 流式 OpenAI 兼容调用             │
│  session_events：进程内事件总线 → SSE                                     │
│  rag：解析 / 分块 / Embedding / 混合检索 / 诊断                           │
│  memory：三级作用域 / 注入 / 自动写入                                     │
│  feishu：长连接 / Webhook / 会话映射 / 附件下载与回复                     │
│  skill_files / skill_install / skill_presets / skill_url / external_skills│
│  audit / llm / attachments / veadk_builtin_tools / shell_tool            │
└───────────────┬──────────────────────────────────────────────────────────┘
                │
                ▼
┌──────────────────────────────────────────────────────────────────────────┐
│ 持久化与文件                                                             │
│  SQLite/PostgreSQL：20 张业务表                                           │
│  data/uploads/     对话附件、知识库文档、飞书附件                         │
│  data/workspaces/  <agent_id>/ 工具工作目录 + attachments/                │
│  data/skills/      受管 Skill：library/<code>/SKILL.md                    │
│  data/logs/        应用日志（按大小轮转、多进程文件锁）                    │
└──────────────────────────────────────────────────────────────────────────┘
```

### 2.3 一次对话的完整链路

```
POST /api/v1/sessions/{id}/messages
  → 校验会话状态（closed / running 拒绝）
  → 写用户 Message，更新 session.status=running、title、last_message_at
  → commit
  → publish message + status（SSE）
  → RunManager.start(session_id)：后台 daemon 线程
      → 新建独立 DB Session
      → 写 assistant 草稿（content=""，token_usage.streaming=true）
      → publish stream_start
      → generate_reply()
          → 附件同步到 workspace
          → build_instruction()：角色文件 → 描述 → Skill → 记忆 → 知识库 → 附件
          → veadk / native / fake 分支
          → on_delta → streamed 累积 + publish delta + 每 0.5s 落库草稿
          → on_reasoning → 单独累积 + publish reasoning_delta
          → on_tool_call → timeline + publish tool_call
      → 写最终内容、token_usage、timeline、ExecutionTrace
      → session.status = idle / interrupted；last_message_at
      → commit
      → publish message（完整消息覆盖草稿）+ status
      → RunManager.finish() 释放运行槽位
      → memory.auto_write()（失败只记日志）
      → 飞书会话则发送回复
```

关键点：**草稿 ID 在整轮运行中稳定**，增量事件都带这个 `message_id`；断线重连拿到的快照包含已落库的部分内容，前端按 ID 覆盖而不是追加新消息。

### 2.4 运行时四种模式

`RUNTIME_ENGINE` 控制 `runtime.generate_reply()` 的分支：

| 值 | 行为 | 工具调用 | 知识库策略 | 失败行为 |
|----|------|----------|------------|----------|
| `veadk`（默认） | 强制走 veadk `Agent` + `Runner` | 有（取决于工具配置） | 已绑定知识库时注册 `search_knowledge_base` 工具，由模型按需多轮检索 | 未安装、凭据异常、ADK 异常都直接报错，不降级 |
| `auto` | 优先 veadk，执行异常时降级原生 | veadk 可用时有 | veadk 可用时工具模式；降级后重新预检索注入 | 已推送的增量会 `on_reset()` 清空草稿，再由原生调用重新推送 |
| `native` | 直接调用 ARK / OpenAI `/chat/completions` | 不执行工具（流中的 `tool_calls` 只记录，不执行） | 发送前预检索并拼入 system prompt | 按 `LLMError` 错误类型返回 |
| `fake` | 不调用模型，固定演示回复，按 24 字符切片模拟流式 | 无 | 预检索并标注命中/未命中 | 不产生模型错误 |

`fake` 仅用于本地体验与自动化测试；测试夹具在导入应用前设置 `RUNTIME_ENGINE=fake`。

---

## 3. 目录结构

```
agent-ent/
├── backend/
│   ├── app/
│   │   ├── main.py                 # FastAPI 入口：lifespan、路由挂载、静态资源、/health
│   │   ├── config.py               # pydantic-settings 配置，全部环境变量集中于此
│   │   ├── database.py             # engine、SessionLocal、init_db、启动补列/迁移
│   │   ├── models.py               # 全部 20 张表的 SQLAlchemy 模型
│   │   ├── schemas.py              # 请求体 Pydantic 模型
│   │   ├── serializers.py          # ORM → API 响应字典（掩码、ISO 时间）
│   │   ├── security.py             # PBKDF2 密码哈希、JWT 签发/校验
│   │   ├── crypto.py               # AES-256-GCM 加密、解密、掩码
│   │   ├── deps.py                 # DbDep / CurrentUser / 分页 / SSE 短生命周期鉴权
│   │   ├── errors.py               # 统一错误码、ApiError、响应包装、异常处理器
│   │   ├── middleware.py           # 纯 ASGI 请求上下文中间件（不用 BaseHTTPMiddleware）
│   │   ├── logging_setup.py        # contextvars 日志上下文、文件锁轮转、脱敏
│   │   ├── seed.py                 # 管理员、内置 Skill、预置 Skill 初始化
│   │   ├── routers/
│   │   │   ├── auth.py             # 登录 / 登出 / 当前用户
│   │   │   ├── agents.py           # Agent CRUD、状态流转、复制、物理删除
│   │   │   ├── role_files.py       # 四类角色文件、版本、回溯
│   │   │   ├── model_providers.py  # 供应商 CRUD、连接测试、Agent 模型绑定
│   │   │   ├── skills.py           # Skill 库、扫描、预置、安装申请、绑定
│   │   │   ├── knowledge_bases.py  # 知识库、文档、索引、试检索、Agent 绑定
│   │   │   ├── memories.py         # 记忆配置、条目 CRUD、按作用域清理
│   │   │   ├── feishu_bots.py      # 飞书机器人、绑定、连接、Webhook、会话
│   │   │   ├── sessions.py         # 会话、消息、中断/续跑/关闭/删除、轨迹、SSE
│   │   │   ├── metrics.py           # 审计日志、Token、错误、总览
│   │   │   ├── uploads.py           # 对话附件上传
│   │   │   └── common.py            # get_agent_or_404、附件文件收集
│   │   └── services/
│   │       ├── runtime.py           # 运行时编排、上下文组装、RunManager、轨迹
│   │       ├── llm.py               # ARK/OpenAI 兼容流式对话、Embedding、错误映射
│   │       ├── session_events.py    # 进程内事件总线、事件构造、SSE 快照
│   │       ├── rag.py               # 文档解析、分块、向量化、混合检索、索引
│   │       ├── knowledge_tool.py    # 供 veadk 调用的知识库检索工具
│   │       ├── memory.py            # 三级记忆、相关性打分、自动写入
│   │       ├── attachments.py       # 附件复制到 Agent workspace
│   │       ├── skill_files.py       # 平台 Skill → 受管 SKILL.md 目录
│   │       ├── skill_presets.py     # 7 个内置预置技能
│   │       ├── skill_install.py     # install_skill 工具与审批落地
│   │       ├── skill_url.py         # 白名单 HTTPS 下载第三方 SKILL.md
│   │       ├── external_skills.py   # 本机技能目录扫描、SkillHub CLI 工具
│   │       ├── shell_tool.py        # run_shell（readonly/full，非沙箱）
│   │       ├── veadk_builtin_tools.py# veadk 内置工具注册与 document_parse 包装
│   │       ├── feishu.py            # 飞书客户端、消息接入、长连接管理、回复
│   │       └── audit.py             # 审计写入
│   ├── tests/                       # pytest 集成测试（19 个 test 模块 + conftest）
│   ├── data/                        # 运行期数据（默认 gitignore）：DB、上传、workspace、skills、logs
│   ├── .env.example                 # 完整配置样例
│   ├── requirements.txt             # 生产依赖（含固定版本 veadk-python）
│   ├── requirements-dev.txt         # 生产依赖 + pytest
│   ├── requirements-optional.txt    # lark-oapi
│   └── pyproject.toml               # ruff / pytest 配置
├── frontend/
│   ├── src/
│   │   ├── main.tsx                 # React 入口，挂载 AuthProvider 与 BrowserRouter
│   │   ├── App.tsx                  # 路由表与 RequireAuth
│   │   ├── index.css                # Tailwind + markdown-body 样式
│   │   ├── types.ts                 # 全部前端类型（与后端序列化结构对应）
│   │   ├── api/client.ts            # fetch 封装、Token 存储、统一响应/错误处理
│   │   ├── api/stream.ts            # SSE 解析器与 fetch 流式读取
│   │   ├── hooks/useSessionStream.ts# 重连、退避、心跳、轮询回退、可见性处理
│   │   ├── context/AuthContext.tsx  # 登录态
│   │   ├── components/
│   │   │   ├── Layout.tsx           # 侧边栏 + 内容区
│   │   │   ├── ui.tsx               # Button/Card/Modal/Tabs/Badge 等
│   │   │   ├── MessageBubble.tsx    # 消息、思考过程、时间线、详情弹窗
│   │   │   ├── ToolCallList.tsx     # 工具调用折叠卡片
│   │   │   ├── DetailPopover.tsx    # 详情浮层
│   │   │   ├── Toast.tsx            # 轻提示
│   │   │   ├── DeleteAgentModal.tsx # 软删除/彻底删除
│   │   │   └── DeleteSessionModal.tsx
│   │   └── pages/
│   │       ├── Login.tsx            # 登录
│   │       ├── Dashboard.tsx        # 工作台：Agent/Session/Token/错误/飞书总览
│   │       ├── Agents.tsx           # Agent 列表
│   │       ├── AgentDetail.tsx      # 七个配置 Tab
│   │       ├── agent/               # Overview/RoleFiles/Model/Skills/Knowledge/Memory/Feishu Tab
│   │       ├── Chat.tsx             # 对话主界面
│   │       ├── Sessions.tsx         # 按 Agent 浏览 Session
│   │       ├── SessionDetail.tsx    # 消息 + 执行轨迹 + 中断/续跑/关闭
│   │       ├── Models.tsx           # 模型供应商
│   │       ├── Skills.tsx           # Skill 库 / 安装申请
│   │       ├── Knowledge.tsx        # 知识库 / 文档 / Embedding / 试检索
│   │       ├── Memory.tsx           # 跨 Agent 记忆浏览入口
│   │       ├── Feishu.tsx           # 飞书机器人管理
│   │       └── Audit.tsx            # 审计与监控
│   ├── index.html
│   ├── package.json
│   ├── vite.config.ts               # dev server 5173 + /api、/uploads 代理
│   ├── tailwind.config.js           # brand 色板、字体、卡片阴影
│   └── tsconfig.json
├── docs/
│   ├── DEPLOYMENT.md                # 私有化部署指南
│   └── agent-ent-development-guide.md # 本文档
├── Dockerfile                       # 前端构建 + 后端运行，单镜像
├── docker-compose.yml               # 单服务 + ./data 卷
└── README.md                        # 功能、配置、运行、安全说明
```

### 3.1 分层约定

- `routers/` 只做参数校验、权限、状态冲突判断、序列化；跨表业务写 `services/`。
- `services/` 可以依赖 `models`、`database`、`llm`，但不 import `routers`（避免循环）。
- `serializers.py` 是所有响应的唯一出口，保证时间格式、密钥掩码一致。
- 前端 `types.ts` 与 `serializers.py` 一一对应；改后端响应时同步改前端类型。

---

## 4. 后端核心模块

### 4.1 应用装配与请求生命周期

#### 4.1.1 启动顺序（`app/main.py`）

`lifespan` 中按顺序执行：

1. `session_events.bind_loop(asyncio.get_running_loop())`：把主事件循环交给进程内事件总线，后台线程才能 `call_soon_threadsafe` 投递 SSE 事件。
2. `init_db()`：`Base.metadata.create_all()`，再执行三类补列/迁移：
   - `model_providers.embedding_models`、`knowledge_bases.embedding_*`、`documents.embedding_error`；
   - 旧知识库绑定阈值 `0.7 → 0.1`；
   - `skill_install_requests.skill_url`。
3. `seed()`：无用户时创建管理员；无 Skill 时创建 3 个 `builtin` 示例；补齐 7 个 `preset:*` 预置技能，并把预置技能写成受管 `SKILL.md`。
4. `runtime.recover_stale_sessions()`：把上次进程残留的 `running` 会话标记为 `interrupted`。
5. Shell 开启时打印安全告警（`full` 模式明确“等同于把宿主机 shell 交给模型”）。
6. `feishu.start_bound_bots()`：为 `long_polling` 且已绑定 Agent 的机器人启动长连接线程。

退出时 `session_events.shutdown()` 关闭所有订阅队列。

#### 4.1.2 中间件与请求上下文

`app/middleware.py` 的 `RequestContextMiddleware` 是**纯 ASGI 中间件**，刻意不使用 Starlette `BaseHTTPMiddleware`：

- `BaseHTTPMiddleware` 会包住响应体，SSE 长连接在客户端断开或服务关闭时可能无法及时取消。
- 该中间件只做三件事：读取/生成 `X-Request-ID`、注入 `scope["state"]` 与日志上下文、在响应开始时写访问日志并回写 `X-Request-ID`。
- 访问日志字段：`method / path / status_code / latency_ms / client / request_id / stream`。

`app/logging_setup.py` 提供：

- 基于 `contextvars` 的 `request_id / user_id / session_id / agent_id / run_id / kb_id / document_id`，日志行按需输出 `[req=...][session=...]`。
- 文件日志按大小轮转（默认 20MB × 10 份），多进程写入与轮转都在 `flock` 文件锁内完成，写入前校验 inode，避免多 worker 互相覆盖。
- 写入前统一脱敏：`api_key`、`access_key`、`secret`、`token`、`password`、`Authorization`、`Bearer ...`、`sk-...`、`AKLT/AKIA...` 等。
- 目录不可写时启动阶段在 stderr 报错并终止，不静默退化为仅终端输出。

#### 4.1.3 统一响应与错误码

所有业务接口返回：

```json
{ "code": 0, "message": "success", "data": { } }
```

错误码定义在 `app/errors.py`：

| code | 含义 | 典型 HTTP |
|------|------|-----------|
| 0 | 成功 | 200 |
| 1001 | 参数错误 | 400 |
| 1002 | 未认证 | 401 |
| 1003 | 无权限 | 403 |
| 1004 | 不存在 | 404 |
| 1005 | 状态冲突 | 409 |
| 1500 | 服务器内部错误 | 500 |
| 2001 | 模型调用失败 | 由上层映射 |
| 2002 | Skill 失败 | — |
| 2003 | 知识库超时 | — |
| 2004 | 飞书错误 | — |

异常处理：

- `ApiError` → 对应状态码 + `fail(code, message, data)`。
- `RequestValidationError` → 400，拼接字段级错误信息。
- 未捕获异常 → 500、记录完整堆栈、返回 `1500`。

#### 4.1.4 鉴权与依赖

- `security.py`：PBKDF2-SHA256（260,000 次）哈希密码；JWT HS256，载荷含 `sub / username / jti / iat / exp`。
- `deps.get_current_user`：要求 `Authorization: Bearer <token>`；校验签名、过期、`revoked_tokens` 中的 `jti`；成功后把用户名写入日志上下文。
- `deps.get_current_user_ephemeral`：SSE 专用，鉴权后立刻关闭 DB Session，避免整条流占用连接池。
- `PaginationDep`：`page` 从 1 开始，`page_size` 1~100，默认 20。
- 所有 `/api/v1` 业务路由都带 `Depends(get_current_user)`；例外：`POST /auth/login`、`POST /feishu/webhook/{bot_id}`。

#### 4.1.5 启动恢复与运行标记

`recover_stale_sessions()` 只处理 `status=running` 的会话，改成 `interrupted`。用户可在 UI 中“续跑”，`resume` 会基于已有上下文重新启动后台线程。

### 4.2 会话运行时

核心文件：`backend/app/services/runtime.py`（约 1490 行，最复杂的模块）。

#### 4.2.1 关键数据结构

`RunOutput` 是一次运行的统一结果：

```python
@dataclass
class RunOutput:
    content: str
    reasoning: str = ""
    input_tokens: int = 0
    output_tokens: int = 0
    tool_calls: list = field(default_factory=list)
    model_name: str = ""
    provider_type: str = ""
    engine: str = "native"        # veadk / native / fake
    error_type: str = ""
    error_message: str = ""
    interrupted: bool = False
    knowledge_sources: list[dict] = field(default_factory=list)
    knowledge_status: dict = field(default_factory=dict)
```

`RunManager` 按 `session_id` 管理后台线程：

- `_cancel_events: dict[str, threading.Event]`：中断信号。
- `_threads: dict[str, threading.Thread]`：当前运行线程。
- `start()`：若已有存活线程返回 `False`；否则复制当前 `contextvars`（继承日志上下文），启动 daemon 线程。
- `interrupt()`：设置取消事件；具体中断发生在模型流/ADK 事件的检查点。
- `finish()`：**只释放属于当前线程的记录**。生成结束后可能立刻有新一轮运行占用同一 session 槽位，旧线程收尾不能误删新运行。
- `is_running()`：供路由判断并发发送/删除/关闭。

#### 4.2.2 上下文组装 `build_instruction()`

签名：

```python
build_instruction(
    db,
    *,
    agent,
    user_id,
    session_id,
    query,
    kb_mode="prefetch",      # prefetch / tool
    skill_mode="prompt",     # prompt / tool
    attachment_paths=None,
) -> tuple[str, list[dict], dict]
```

拼装顺序（空内容跳过）：

1. 四类角色文件的最新版本，标题分别为“通用指令 / 用户上下文 / 身份设定 / 性格与表达风格”。
2. Agent 描述。
3. Skill：
   - `skill_mode="tool"`（veadk）：只列已绑定技能名称，并提示模型先调用 `load_skill` 加载完整说明；不把正文塞进 system prompt。
   - `skill_mode="prompt"`（native）：平台 Skill 拼 `name + description + instructions`；来源为 `dir:` / `url:` 的外部技能只列名称，并明确“native 无法加载”。
4. 长期记忆：`memory.build_context()` 返回的相关条目。
5. 知识库：
   - `kb_mode="tool"`：只注入已绑定知识库名称和工具使用说明，不预检索。
   - `kb_mode="prefetch"`：调用 `rag.search_with_diagnostics()`，把命中片段按 `[序号] 来源：文件名（知识库，相关度）` 拼入；未命中时注入明确的状态说明，要求模型不要编造。
6. 附件：把已同步到 workspace 的相对路径列出来，提示可用 `document_parse` 或 `run_shell` 读取。
7. 固定开头：`你是「{agent.name}」，一个由企业 Agent 平台托管的智能助手。请遵循以下角色设定与上下文，用中文简洁、准确地回答用户。`

返回值第二项是命中的知识片段（供 footer 和诊断使用），第三项是 `kb_status`（`bound_kbs / returned / reason / max_score / ...`）。

#### 4.2.3 历史消息裁剪 `_history()`

- 取该会话全部消息，按 `created_at` 升序，截取最后 `MAX_CONTEXT_MESSAGES`（默认 20）条。
- 只保留 `user` / `assistant`；跳过内容为空的 assistant 占位（流式草稿）。
- 用户消息带附件时，追加“（用户上传了附件：文件名（工作目录相对路径：...））”，让模型知道文件可读。
- veadk 路径不会复用 ADK 的对话历史，而是把历史拼成 `用户：... / 助手：...` 的纯文本放到当前 prompt；原生路径则作为 `messages` 数组。

#### 4.2.4 `generate_reply()` 分支

```python
def generate_reply(db, *, agent, session_obj, user_text, cancel_event,
                   on_delta=None, on_reset=None, on_tool_call=None,
                   on_reasoning=None) -> RunOutput
```

1. `use_veadk = settings.runtime_engine in ("auto", "veadk")`。
2. `tool_mode`：veadk 可用 + 非 fake + 绑定了知识库；决定知识库走工具还是预检索。
3. `skills_tool_mode`：veadk 可用 + 非 fake；决定 Skill 走 `SkillToolset` 还是 prompt。
4. 附件同步：`attachments.materialize_session_attachments()`，失败只告警并继续。
5. `build_instruction()`。
6. `_provider_and_binding()`：未绑定模型或供应商被删时抛 `LLMError`。
7. `fake`：`_fake_reply()`，按 24 字符切片触发 `on_delta`。
8. `veadk`：
   - 组装 tools：知识库工具（工具模式）、`install_skill`（开启时）、`run_shell`（开启时）、veadk 内置工具、SkillHub 工具（开启时）。
   - Skill 目录：`skill_files.agent_skill_dirs()` 只返回**已显式绑定且启用**的技能；`load_skill_from_dir` 后包成 `SkillToolset(discovery_mode=LAZY)`，只暴露 list/load/resource，不暴露 bash/写文件/注册工具。
   - 调 `_run_veadk()`。
   - `cancel_event` 或 `result.interrupted` 时补“（已中断）”。
   - 工具模式：`_apply_tool_observability()` 合并知识库 collector 与 Skill/Shell collector；非工具模式：`_attach_knowledge()` + 合并 Skill collector。
   - `ImportError`：`veadk` 模式直接抛错；`auto` 继续原生。
   - 其他异常：`veadk` 模式直接抛错；`auto` 时若已推送增量先 `on_reset()`，然后**重新用 prefetch 模式构建 instruction** 再走原生。
9. `native`：构造 `system + history + user`，调 `llm.chat_completion()`，返回 `RunOutput(engine="native")`。

#### 4.2.5 `_run_veadk()` 细节

- `VeadkAgent` 的 `name` 使用 `agent_<id[:8]>`，**不能用中文 Agent 名**：ADK 要求节点名是合法 Python identifier，中文会导致校验失败。
- `model_provider="openai"`：ARK 与 OpenAI 都走 OpenAI 兼容协议。
- `model_api_base` 优先供应商 `base_url`，否则按类型取 `ARK_BASE_URL` / `OPENAI_BASE_URL`。
- `VeadkRunner(app_name="agent_enterprise", user_id=user_id or "web-user")`。
- 若 `runner.short_term_memory` 存在，先 `create_session(app_name, user_id, session_id=f"platform-{session_id}")`；`Runner.run_async` 不像 `Runner.run` 那样自动建会话。
- `RunConfig(streaming_mode=StreamingMode.SSE)`。
- 消费事件：
  - `event.content is None` 或没有 parts 时跳过。
  - `part.thought` 为真：partial 事件累积并 `on_reasoning`；完整事件只补推尚未流式发送的尾部，避免重复。
  - 非思考文本：partial 事件累积并 `on_delta`；完整事件用 `startswith` 校准，只补推尾部；`last_final` 记录完整文本。
  - 每收到事件检查 `cancel_event`，中断时保留当前轮已生成部分。
- `asyncio.run(_consume())` 在后台线程内新建事件循环；事件总线通过 `call_soon_threadsafe` 回到主循环，因此可以跨线程推送。
- token 用量：veadk 不返回 usage 时用 `llm.estimate_tokens()` 粗估（中文 1 字≈1 token，英文 4 字符≈1 token）。

#### 4.2.6 `RunManager._run()` 的完整流程

1. 新建 `SessionLocal()`，`set_log_context(session_id, run_id)`。
2. 校验会话/Agent 存在。
3. `session.status = running`，commit，publish status。
4. 取最后一条用户消息作为 `user_text`：
   - 无用户消息 → “请继续上一条回复。”
   - 最后一条助手消息晚于最后一条用户消息 → “上一条回复可能未完成。请基于现有上下文继续完成任务，不要重复已经给出的内容。”
   - 否则用最后一条用户消息内容。
5. 新建 assistant 草稿（`content=""`、`token_usage={"streaming": True, "run_id": run_id}`），commit，publish `stream_start`。
6. 定义回调：
   - `on_delta`：累积 `streamed`、`seq++`、publish `delta`、`flush_draft()`。
   - `on_reasoning`：累积 `reasoning_streamed`、追加/合并 timeline 的 reasoning 段、publish `reasoning_delta`、`flush_draft()`。
   - `on_tool_call`：把工具调用写入 timeline（按 id 去重）、publish `tool_call`；**不碰数据库 Session**，因为 ADK 工具回调可能在线程池执行。
   - `on_reset`：清空增量与 seq、重置草稿并 publish 新的 `stream_start`。
7. `flush_draft()`：最多每 0.5 秒把 `content`、`reasoning`、`timeline` 写入草稿并 commit；失败 rollback 并告警。
8. 调 `generate_reply()`。
9. 收尾：
   - `interrupted = cancel_event.is_set() or output.interrupted`。
   - 内容为空时填“（已中断）”或“（未生成内容）”。
   - 追加 `_knowledge_footer(output)`。
   - `assistant.content = content`；`token_usage` 写 input/output tokens、knowledge、knowledge_sources、tool_calls、reasoning、timeline。
   - 写 `ExecutionTrace`（模型、Token、工具、耗时、状态）。
   - `last_message_at`；除非已关闭，状态改为 `idle` 或 `interrupted`。
   - commit → publish `message` + `status` → **立即 `finish()` 释放运行标记**，避免后续记忆抽取阻塞用户发下一条消息。
10. 自动写记忆（失败只告警）；飞书来源则发送回复。
11. 异常处理：
    - `LLMError`：按 `auth / quota / timeout / unknown` 映射为中文友好提示；写失败 trace；复用草稿追加提示或新建错误消息；commit 后 publish message + status。
    - 其他异常：同理，记录完整堆栈。
12. `finally`：再 `finish()`、关闭 DB。

#### 4.2.7 中断与续跑语义

- 中断接口只允许 `running` → `interrupted`，设置取消事件；实际停止点：
  - native：`llm.chat_completion()` 每读一行检查一次 `cancel_event`；
  - veadk：每消费一个 ADK 事件检查一次。
- 中断会保留已生成内容；native 在内容末尾追加“（已中断）”，veadk 由 `generate_reply()` 补。
- 续跑接口只允许 `interrupted` → `running`，重新启动后台线程；`_run()` 会基于最后一条用户消息继续，或在助手消息更新时使用“继续完成任务”的提示。
- 关闭只允许非 `running`；关闭后发送消息返回 409。

### 4.3 流式事件（SSE）

核心文件：`backend/app/services/session_events.py`、`backend/app/routers/sessions.py`、`frontend/src/api/stream.ts`、`frontend/src/hooks/useSessionStream.ts`。

#### 4.3.1 事件总线模型

- 进程内 `SessionEventBus`：
  - `_subscribers: dict[session_id, set[SessionSubscription]]`；
  - 每个订阅者一个 `asyncio.Queue(maxsize=SSE_QUEUE_SIZE)`（默认 100）；
  - 后端线程调用 `publish_from_thread()` → `loop.call_soon_threadsafe(_fanout)`；
  - 队列满：标记订阅 `closed`，清空队列，放入一条 `error(slow_client)`，让客户端重连拿快照；
  - `close_session()`：用于会话删除，清空并推入 `deleted`，关闭该会话所有订阅；
  - `shutdown()`：服务退出时关闭全部订阅。
- **仅支持单 worker**：多 worker 时每个进程只能看到自己发布的事件，SSE 会漏事件；必须换 Redis pub/sub 或 DB 事件日志。

#### 4.3.2 SSE 端点行为

`GET /api/v1/sessions/{session_id}/events`

1. `SSE_ENABLED=false` → 404。
2. 短生命周期鉴权（`get_current_user_ephemeral`）。
3. 线程池检查会话存在。
4. `StreamingResponse` 生成器：
   - 先 `retry: <SSE_RETRY_MS>`；
   - 订阅事件总线；
   - 用独立短 DB Session 构建 `snapshot`（会话摘要 + 最近 `SSE_SNAPSHOT_MESSAGE_LIMIT` 条消息，默认 200）；
   - 循环等待队列，超时 `SSE_HEARTBEAT_SECONDS`（默认 15s）发 `ping`；
   - 收到 `SENTINEL` 退出；异常先发 `error` 再关闭；
   - 响应头：`Cache-Control: no-cache, no-transform`、`Connection: keep-alive`、`X-Accel-Buffering: no`。

> 订阅在快照之前建立，因此快照生成期间的增量不会丢；客户端拿到快照后再按增量覆盖。

#### 4.3.3 事件类型

| event | 触发时机 | data 关键字段 | 前端处理 |
|-------|----------|---------------|----------|
| `snapshot` | 连接建立后 | `session`, `messages[]` | 全量替换会话与消息，清空实时工具调用 |
| `stream_start` | assistant 草稿创建 / 重置 | `session_id`, `message` | 插入或覆盖同 ID 消息 |
| `delta` | 回答文本增量 | `session_id`, `message_id`, `delta`, `seq` | 追加到对应消息 `content` |
| `reasoning_delta` | 思考过程增量 | `session_id`, `message_id`, `delta`, `seq` | 追加到 `token_usage.reasoning` 与 timeline 的 reasoning 段 |
| `tool_call` | 工具开始 / 结束 | `session_id`, `message_id`, `call`, `seq` | 按 `call.id` 原地合并到实时工具列表，并在 timeline 插入 tool 节点 |
| `message` | 一轮结束 / 错误消息 | `session_id`, `message` | 用完整消息覆盖草稿；若已有持久化 `tool_calls`，删除实时工具列表 |
| `status` | 会话状态变化 | `session_id`, `session` | 合并到会话列表与当前会话 |
| `ping` | 心跳 | `ts` | 忽略，仅重置前端心跳计时 |
| `error` | 流内部异常 / 慢客户端 | `code`, `message` | 提示错误；`slow_client` 会触发重连 |
| `deleted` | 会话被删除 | `session_id` | 清空当前会话、从列表移除、断开 |

#### 4.3.4 顺序保证

- 用户消息、assistant 草稿、最终消息、状态、删除事件都在数据库 `commit()` 之后发布。
- 不会出现“事务回滚但客户端已收到事件”。
- 草稿每 0.5 秒落库一次；断线重连的快照能拿到已生成的部分内容，前端按 `message.id` 覆盖而不是追加。

#### 4.3.5 前端 SSE 客户端

- 使用 `fetch` 读取 `text/event-stream`，因为浏览器原生 `EventSource` 不能携带 `Authorization` 头。
- `SSEParser` 支持多行 `data:`、`event:`、`id:`、`retry:`、CRLF、注释行。
- `useSessionStream`：
  - 状态：`idle / connecting / connected / reconnecting / polling / paused / offline`。
  - 心跳超时 35s 主动 abort；退避 `[1s, 2s, 4s, 8s, 15s]`；连续 3 次失败或连接过短 → 2.5s 轮询回退（`FALLBACK_RETRY=15s` 后重试 SSE）。
  - 连接存活超过 10s 重置失败计数。
  - 页面隐藏暂停推送；恢复可见重连；`online/offline` 事件处理网络切换。
  - 401 清空本地登录态并跳转登录页。
- 对话页在 `polling` 状态下每 2.5 秒重新拉取 session + messages。

### 4.4 工具调用与时间线

核心文件：`backend/app/services/runtime.py`（`ToolCallRecorder`）、各工具构造函数、`frontend/src/components/ToolCallList.tsx`、`MessageBubble.tsx`。

#### 4.4.1 记录模型

`ToolCallRecorder` 在每次运行内创建，线程安全（`threading.Lock`）：

```python
{
  "id": "call-...",          # ADK function_call_id，缺失时用 tool-<seq>
  "name": "search_knowledge_base",
  "arguments": {...},
  "status": "running",       # running / success / error / timeout / rejected / interrupted
  "duration_ms": 0,
  "hits": 0,
  "error": "",
  "result": "",              # 工具结果预览，最多 1200 字符
  "sources": [],             # 知识库来源 [{filename, kb_name, score}]
  "started_at": "ISO8601"
}
```

- `started()`：记录 running，立即 `on_tool_call` 推送。
- `finished()`：`_summarize_tool_result()` 把 dict 压缩成结果预览；有 `error` 或 `ok=false` 或 `timed_out` 时标记为错误。
- `failed()`：记录错误文本（截断 500）。
- `finalize()`：运行结束时把所有仍 running 的调用标记为 `interrupted`。
- `function_call_id` 缺失时，按工具名回退到最近一次 running 的调用。

#### 4.4.2 工具来源与 collector

| 工具 | 构造位置 | collector | 说明 |
|------|----------|-----------|------|
| `search_knowledge_base` | `knowledge_tool.build_knowledge_tools()` | `collector` | 每次调用记录 query/hits/duration/status/max_score/below_threshold/sources |
| `install_skill` | `skill_install.build_skill_install_tools()` | `skill_collector` | 只接受预置 slug，提交审批 |
| `run_shell` | `shell_tool.build_shell_tools()` | `skill_collector` | readonly/full，审计命令与退出码 |
| SkillHub `list/search/install` | `external_skills.build_skillhub_tools()` | `skill_collector` | 子进程调用 CLI，安装后自动绑定 |
| veadk 内置工具 | `veadk_builtin_tools.build_builtin_tools()` | 无 collector | `web_fetch/http_request/document_parse/calculator/datetime` |
| SkillToolset | ADK 原生 | 无 collector | `list_skills/load_skill/load_skill_resource`，LAZY 模式 |

`_merge_tool_calls(recorded, extra)` 的合并规则：

1. 以 ADK 回调记录 `recorded` 为主。
2. 在 `extra`（collector）中按 `name + arguments` 匹配；找不到再按 `name` 匹配。
3. 把 collector 的 `hits / sources / max_score / below_threshold / exit_code / mode / cwd / truncated / timed_out` 合并进来。
4. 保留回调记录的 `duration_ms`（更精确），collector 的耗时只作补充。
5. collector 中多出的条目（例如没有回调的工具）追加到结果。

#### 4.4.3 时间线（timeline）

`token_usage.timeline` 是按实际发生顺序排列的数组：

```json
[
  { "type": "reasoning", "text": "先确认用户问的是环境地址……" },
  { "type": "tool", "id": "call-abc" },
  { "type": "reasoning", "text": "检索结果提到 E81，继续核对端口……" },
  { "type": "tool", "id": "call-def" }
]
```

- reasoning 段：连续增量合并到最后一个 reasoning 节点，遇到工具调用后新起一段。
- tool 段：只在工具**开始**时插入一次，按 `call.id` 去重；后续状态更新只更新工具详情，不改变顺序。
- 落库：草稿每次 flush 时把 timeline 快照写入 `token_usage.timeline`；最终消息再写一次。
- 旧消息没有 timeline 时，前端回退为“思考在上、工具在下”的布局。

#### 4.4.4 前端渲染

- `ToolCallList`：按 `status` 显示运行中/成功/失败/超时/已拒绝/已中断；可展开参数、结果、错误、命中数、最高相关度、退出码、模式、工作目录、超时/截断标记、来源片段。
- `MessageBubble`：
  - 优先使用 `liveToolCalls`（SSE 实时），为空时用 `message.token_usage.tool_calls`（持久化）。
  - 有 timeline 时按顺序穿插 `ReasoningBlock` 与 `ToolCallList`；timeline 中找不到对应工具的调用作为“孤儿”统一追加在末尾。
  - 流式生成中，最后一个 reasoning 块默认展开并自动滚到底部；历史消息默认收起。
  - 顶部显示“工具调用 N 次”，详情弹窗展示完整参数与结果。

### 4.5 思考过程

思考过程是“模型推理内容”，与最终回答严格分离。

#### 4.5.1 native 路径

`llm.chat_completion()` 从 OpenAI 兼容流的 delta 中读取：

- `delta.reasoning_content`（DeepSeek/豆包等思考模型常用）；
- 或 `delta.reasoning`（部分网关字段）。

命中后：

- 累积到 `ChatResult.reasoning`；
- 通过 `on_reasoning_delta` 实时回调；
- **不会**拼进 `result.content`。

#### 4.5.2 veadk 路径

ADK 事件中 `part.thought == True` 的文本视为思考内容：

- `event.partial`：增量，直接累积并 `on_reasoning`；
- 非 partial（完整事件）：ADK 可能重复整段思考，代码只补推 `text[len(streamed):]` 的尾部；如果完整文本与已流式内容不一致，不再重复推送；
- 最终 `RunOutput.reasoning` 是所有思考片段的拼接。

#### 4.5.3 持久化与展示

- 草稿阶段：`token_usage.reasoning` + `token_usage.timeline`。
- 最终消息：`token_usage.reasoning` 保存完整思考文本，`content` 仍只包含最终回答。
- 前端 `ReasoningBlock`：
  - 标题“思考过程”；
  - 流式中显示“思考中…”/“已完成思考”；
  - 默认流式展开、历史收起；
  - 最大高度 64（`max-h-64`），内部滚动；
  - 仅在 assistant/tool 消息上显示，用户消息不显示。

> 设计动机：思考内容可能很长且包含中间假设，直接混入回答会污染 Markdown 和复制内容；单独存储也便于审计与调试。

### 4.6 技能扫描与绑定

Skill 在本项目中有四种来源，必须区分清楚：

| 来源 | `Skill.source` | 运行时加载方式 | 进入 system prompt |
|------|----------------|----------------|--------------------|
| 平台内置/手工创建 | `builtin` 或自定义 | 平台写入受管目录 `SKILLS_DIR/library/<code>/SKILL.md`，再由 `SkillToolset` 加载 | veadk 不进入；native 拼 `instructions` |
| 预置技能 | `preset:<slug>` | 同上；slug 固定，代码内置 7 个 | 同上 |
| URL 安装 | `url:<host>` | 审批通过后下载并写入受管目录 | 不进入（外部内容不可信） |
| 本机目录绑定 | `dir:<绝对路径>` | 直接加载原始目录，不复制 | 不进入（外部内容不可信） |

#### 4.6.1 平台 Skill → 受管目录

`backend/app/services/skill_files.py`：

- `normalize_skill_name()`：转小写，非 `[a-z0-9-]` 替换为 `-`，长度 2~64；失败抛 `ValueError`。
- `skill_code(skill)`：
  - `preset:<slug>` → 直接用 slug；
  - `url:<host>` → 用归一化后的 `skill.name`（ADK 要求 `SKILL.md` 的 `name` 与目录名一致）；
  - 其他 → `skill-<id[:8]>`。
- `render_skill_md()`：生成 frontmatter（`name`、`description`）+ 正文（标题、描述、可选“使用说明”）。
- `write_skill_dir()`：原子写入（临时文件 + `os.replace`），路径必须落在 `SKILLS_DIR/library` 内。
- `ensure_directory_skill()`：把本机目录技能登记为 `Skill` 记录，`source="dir:<path>"`；同名平台 Skill 已存在时抛冲突。
- `agent_skill_dirs()`：只返回 Agent **显式绑定且 enabled** 的技能目录：
  - `dir:` 技能用 `external_skills.get_library_skill()` 重新校验，不可加载则跳过并 WARNING；
  - 平台/预置/URL 技能调用 `write_skill_dir()` 确保文件存在。

#### 4.6.2 本机目录扫描

`backend/app/services/external_skills.py`：

- 扫描根目录来自 `SKILL_LIBRARY_DIRS`（默认 `~/.agents/skills,~/.claude/skills,~/.cursor/skills,~/.trae/skills,~/.codex/skills`）。
- 只扫描根目录的直接子目录，或一级命名空间（`root/namespace/skill`）。
- 每个技能必须包含 `SKILL.md`（或 `skill.md`），校验：
  - UTF-8，无 NUL/控制字符；
  - frontmatter `name` 必须匹配 `^([a-z0-9]+(-[a-z0-9]+)*|[a-z0-9]+(_[a-z0-9]+)*)$`；
  - `name` 必须与真实目录名一致（ADK 加载约束）；
  - `description` 非空且 ≤ 1024 字符；正文非空；
  - `SKILL.md` ≤ `EXTERNAL_SKILL_MAX_SKILL_MD_BYTES`（默认 512KB）；
  - 单技能文件数 ≤ `EXTERNAL_SKILL_MAX_FILES`（默认 500）、总字节 ≤ `EXTERNAL_SKILL_MAX_BYTES`（默认 10MB）；
  - 拒绝指向技能目录外的软链接。
- 同名技能先出现的根目录优先；不合规技能跳过并写 WARNING（同一技能每进程只告警一次）。
- `scan_library()` 返回 `LibrarySkill` 列表 + 扫描目录信息，用于「Skill 库」页面；`get_library_skill(path)` 用于按绝对路径读取单个技能，路径必须落在扫描目录内且深度 ≤ 2。
- `loadable` 标记：是否满足 ADK 加载条件；不满足时前端不允许绑定。

#### 4.6.3 预置技能与审批安装

`backend/app/services/skill_presets.py` 内置 7 个预置：

`document-summary`（文档摘要）、`translation`（专业翻译）、`log-analysis`（日志分析）、`meeting-notes`（会议纪要）、`sql-query`（SQL 查询助手）、`code-review`（代码审查）、`data-analysis`（数据分析）。

- `seed()` 启动时补齐预置 Skill，已存在的不覆盖管理员编辑；并确保持久化 `SKILL.md` 存在。
- `install_skill` 工具（默认关闭，`SKILL_INSTALL_ENABLED=false`）：
  - 只接受预置 slug，不能传 URL、路径、任意内容；
  - 已启用 → `already_installed`；已有 pending → `pending`；
  - 其他情况写 `skill_install_requests(status=pending)` 并返回 `pending_approval`。
- 管理员审批：
  - `POST /skills/install-requests/{id}/approve` → `ensure_preset_skill()` 或下载 URL、`write_skill_dir()`、绑定 Agent、记录审计；
  - `reject` → 只更新状态与备注。
- 管理员也可直接 `POST /agents/{agent_id}/skills/presets/{slug}` 安装并绑定，跳过申请。

#### 4.6.4 URL 第三方技能

`backend/app/services/skill_url.py`：

- 默认禁用：`SKILL_URL_ALLOWED_DOMAINS` 为空时直接拒绝。
- 只允许：
  - `https`；
  - 精确域名白名单（不支持通配）；
  - 443 端口；
  - 无用户名/密码、无 query/fragment；
  - 路径文件名必须是 `SKILL.md`；
  - 不跟随重定向（`follow_redirects=False`）。
- 下载限制：超时 `SKILL_URL_TIMEOUT_SECONDS`、大小 `SKILL_URL_MAX_BYTES`；只接受文本类 Content-Type。
- 内容校验：严格 UTF-8；拒绝 NUL/控制字符；frontmatter 必须有 `name`、`description`；正文非空；`name` 归一化为合法目录名；frontmatter 出现 `scripts/script/entrypoint/executable/exec/command` 直接拒绝。
- 审批通过后才下载；写入受管目录并绑定 Agent。
- 外部技能正文按不可信内容处理：不拼进 system prompt；veadk 只在 `load_skill` 时作为工具结果返回。

#### 4.6.5 SkillHub CLI 工具

`external_skills.build_skillhub_tools()` 返回三个工具：

- `list_skillhub_skills()`：列出本机已安装技能。
- `search_skillhub_skills(query, limit)`：调用 `skillhub search ... --json`；返回 slug/name/description/version。
- `install_skillhub_skill(skill, force=False)`：
  - 优先 `skillhub install <slug> --dir <dir> --json`，写入 `SKILLHUB_INSTALL_DIRS`；
  - 没有 `skillhub` 时回退 `skills add <package> -g -y`；
  - 安装后扫描目录，把新技能自动绑定到当前 Agent（`source=dir:`）；
  - 返回新技能的 `instructions`，本轮可按说明执行；后续轮次仍以绑定后的 `load_skill` 为准；
  - 子进程环境自动补 `SSL_CERT_FILE`（certifi），避免部分 Python 缺少系统 CA。

#### 4.6.6 运行时安全边界

- 只加载 Agent 已绑定且启用的 Skill；扫描目录中未绑定的技能不会进入 system prompt，也不会被 `load_skill` 加载。
- `SkillToolset(discovery_mode=LAZY)` 只暴露 `list_skills / load_skill / load_skill_resource`；不暴露 bash、写文件、远程注册技能。
- native 路径没有 tool calling：平台 Skill 的 `instructions` 进入 system prompt；`dir` / `url` 技能只列名称，无法加载。
- `install_skill` 只能安装预置清单；`skill_url` 只能管理员发起且审批后下载。

### 4.7 附件上传与工作区

#### 4.7.1 上传

- `POST /api/v1/uploads`（`backend/app/routers/uploads.py`）：
  - 单文件；拒绝 `.exe/.sh/.bat/.cmd/.app/.dmg`；
  - 空文件拒绝；大小 ≤ `MAX_UPLOAD_MB`（默认 30MB）；
  - 文件名取 basename；存储名 `uuid4().hex[:12] + "_" + 原文件名`；
  - 写入 `data/uploads/chat/`；
  - 返回 `{filename, size, url: "/uploads/chat/<stored>", uploaded_by}`。
- 静态挂载：`app.mount("/uploads", StaticFiles(...))`。
- 消息表 `Message.attachments` 保存 JSON 数组，前端发送时直接带上。

#### 4.7.2 同步到 Agent 工作区

工具（`document_parse`、`run_shell`）只允许访问 `data/workspaces/<agent_id>`，因此运行前必须把附件复制过去：

`backend/app/services/attachments.py`：

- `materialize_message_attachments(agent_id, attachments)` → `{附件 URL: workspace 相对路径}`。
- `materialize_session_attachments(db, session_id, agent_id)`：遍历会话所有消息的附件并复制。
- 只处理 `/uploads/` 开头的 URL；解析后必须仍在 `settings.upload_dir` 内；文件不存在/非法路径跳过并 WARNING。
- 目标：`data/workspaces/<agent_id>/attachments/<原文件名>`；文件大小一致视为已同步（上传文件名带随机前缀且不可变）。
- `build_instruction()` 会把相对路径列表注入“用户上传的附件”段落；`_history()` 会在历史用户消息后追加路径提示。

#### 4.7.3 飞书附件

- 飞书 `file` / `image` 消息通过 `download_resource()` 下载到 `data/uploads/feishu/<message_id>_<filename>`；
- 消息附件结构同为 `{filename, size, url}`；
- 运行时同样会被复制到 workspace，模型可读取。

### 4.8 知识库与 RAG

核心文件：`backend/app/services/rag.py`（约 725 行）、`knowledge_tool.py`、`backend/app/routers/knowledge_bases.py`。

#### 4.8.1 文档解析与分块

`parse_document(path, filename)`：

- `.pdf` → `pypdf.PdfReader`，逐页 `extract_text()`；
- `.docx` → `python-docx`，段落 + 表格单元格；
- `.txt/.md/.markdown/.csv/.json/.log` → UTF-8 文本；
- 其他 → 按 UTF-8 严格读取；含 NUL 时抛“不支持该文件格式”。

`chunk_text(text, size=CHUNK_SIZE, overlap=CHUNK_OVERLAP)`：

- 统一换行；按空行拆段；
- 段落累加到 buffer，超过 `size`（默认 500 字符）就落块；
- 单段超过 `size` 时按 `size - overlap`（默认 80）滑动切分；
- 去掉空块。

#### 4.8.2 向量化

两条路径：

1. **API Embedding**：`llm.embed_texts()` 调用 OpenAI 兼容 `/embeddings`。
2. **本地哈希向量**：`local_embed()`：
   - 512 维；
   - 英文/数字按 token，中文按单字 + 相邻二元组；
   - 每个特征 MD5 后取前 4 字节映射到维度，符号位取第 5 字节奇偶；
   - 归一化；
   - 确定、可离线、无需外部服务，但语义区分能力弱。

Embedding 配置优先级（`resolve_embedding_target()`）：

1. 知识库同时指定供应商 + 模型 → 严格使用该组合；
2. 只指定供应商 → 该供应商声明的第一个 Embedding 模型；未声明则用 `DEFAULT_EMBEDDING_MODEL`；
3. 只指定模型 → 找第一个声明支持该模型的供应商；
4. 都未指定 → 第一个有 API Key 的 ARK/OpenAI 供应商 + 全局默认模型；
5. 无可用供应商 → 本地哈希。

失败策略：

- 知识库**显式配置**（`kb_*` 来源）调用失败 → 抛 `EmbeddingConfigError`，文档索引失败并记录原因，**不静默换供应商**。
- 全局默认路径调用失败 → 回退本地哈希，并在 `Document.embedding_error` 记录原因。
- 文档记录 `embedding_backend`（api/local）、`embedding_provider_id`、`embedding_model`；检索时按文档记录的配置分别处理，允许混合索引。

#### 4.8.3 索引流程

`index_document(db, document)`：

1. `uploading → parsing`；
2. 解析文本、分块；空内容 → 失败；
3. `parsing → indexing`；
4. 取知识库，`embed_texts()`；
5. 删除旧分块，写入新 `DocumentChunk`（`seq`、`content`、`embedding` JSON）；
6. 更新 `chunk_count / embedding_* / status=ready`；
7. 任何异常 → `status=failed`、`error_reason`、`embedding_error`。

上传接口 `POST /knowledge-bases/{kb_id}/documents`：

- 允许 `.pdf/.docx/.txt/.md/.markdown/.csv`；
- 同名文件重新上传会删除旧文档记录与旧文件，再新建并异步索引；
- 索引在后台 daemon 线程中串行执行，`contextvars.copy_context()` 继承请求日志上下文；
- 返回时文档状态可能还是 `uploading`，前端轮询文档列表。

#### 4.8.4 混合检索打分

`_search_scopes()`：

1. 对每个绑定（`RetrievalScope`）取该知识库下 `status=ready` 的分块；可再按 `document_ids` 过滤。
2. 查询词项：
   - 英文/数字词（长度 ≥2 或纯数字）；
   - 中文连续串切成二元组，过滤“什么/怎么/可以/是否/哪些/现在/这个/如何/请问/一下/我们/你们”等停用二元组。
3. 词权重：按该知识库分块的文档频率计算 `log((N+1)/(df+1)) + 1`，稀有词（E81、IP、错误码）权重更高。
4. 每个分块：
   - `vector_score = cosine(query_vector, chunk.embedding)`；
   - `lexical_score = 命中词权重和 / 总权重`；
   - `final_score = 0.9 * max(vector_score, lexical_score) + 0.1 * vector_score`。
5. 低于该绑定 `similarity_threshold` 的分块被丢弃；每个绑定取自己的 `top_k`，再合并全局排序。
6. 诊断信息：
   - `bound_kbs / ready_documents / candidate_chunks / returned / max_score / threshold_min / threshold_max / reason / below_threshold / vector_backends`；
   - `reason`：`ok / no_binding / empty_query / no_ready_document / below_threshold / error`。
7. 查询向量：
   - 对 `embedding_backend=api` 的文档，按文档记录的供应商 + 模型重新调用 Embedding；失败时降级为关键词召回，并记录 `query_embedding=failed`；
   - local 文档用 `local_embed(query)`。

> 为什么用 `max(vector, lexical)` 而不是加权平均：短中文查询的本地哈希向量区分度有限，精确词（编号、IP、错误码）必须能稳定召回；`max` 保证关键词命中不会被向量低分拖垮，再用 0.1 的向量分做同分排序。

#### 4.8.5 两种知识库使用方式

- **工具模式（veadk）**：注册 `search_knowledge_base(query, top_k, kb_name)`；模型可多轮检索、按知识库名称限定；命中时返回 `query / count / hits / below_threshold / message`，未命中时额外返回 `diagnostics`。每次调用记录到 `collector`，最终合并进 `ExecutionTrace.tool_calls` 与消息 `token_usage.tool_calls`。
- **预检索模式（native / auto 降级 / fake）**：发送前 `rag.search_with_diagnostics()`，把命中片段拼进 system prompt；回复末尾由 `_knowledge_footer()` 标注：
  - 命中：`知识库参考：文件名（相关度 x.xx）；...`（最多 3 条）；
  - 未绑定：不标注；
  - 工具未调用：`知识库未检索：本轮未调用检索工具...`；
  - 检索异常：`知识库检索暂时不可用...`；
  - 无就绪文档：`知识库暂无可用索引...`；
  - 未命中：`知识库未命中...`。

#### 4.8.6 独立试检索

`POST /api/v1/knowledge-bases/search`：

- 请求：`query`、`kb_ids`、`document_ids`、`top_k`（1~20）、`similarity_threshold`（0~1）；
- 校验知识库/文档存在，且文档属于所选知识库；
- 与 Agent 检索共用 `rag.search_knowledge()` → `_search_scopes()`，不存在第二套检索逻辑；
- 返回 hits（含综合/向量/关键词分数、来源、embedding 配置）、`below_threshold`、`vector_backends`、`diagnostics`。

前端「知识库 → 试检索」直接调用该接口，可指定文档与阈值，用于排查“为什么没命中”。

### 4.9 长期记忆

核心文件：`backend/app/services/memory.py`、`backend/app/routers/memories.py`。

#### 4.9.1 数据结构

`MemoryConfig`（每个 Agent 一条）：

- `agent_scope_enabled`（默认 true）：Agent 级共享记忆；
- `user_scope_enabled`（默认 true）：按用户隔离；
- `session_scope_enabled`（默认 false）：按会话隔离；
- `write_strategy`：`auto` / `manual`。

`MemoryEntry`：

- `agent_id`、`scope`（agent/user/session）、`user_id`、`session_id`、`content`、`source`（auto/manual）、`created_at`。

#### 4.9.2 注入

`build_context(agent_id, user_id, session_id, query)`：

1. 读取配置，得到启用作用域；都没有则返回空。
2. 查询该 Agent 下匹配作用域的记忆（user 带 `user_id`，session 带 `session_id`），按创建时间倒序最多 200 条。
3. 用查询词项与记忆内容做 token 重叠打分（`overlap / len(query_tokens)`），按 `(score, created_at)` 倒序取 `MEMORY_RETRIEVAL_LIMIT`（默认 5）。
4. 注入 `## 长期记忆` 段落，提示“可直接使用，不要重复询问”。

#### 4.9.3 自动写入

`auto_write()` 在每轮回复完成后调用（运行标记已释放）：

- 仅当 `write_strategy=auto` 且 `MEMORY_AUTO_WRITE=true`。
- 抽取：
  1. `_extract_by_llm()`：用 Agent 当前模型绑定，temperature=0、max_tokens=400、45s 超时，要求输出 JSON 字符串数组；`fake` 模式或无 provider 时跳过。
  2. LLM 失败或无结果 → `_extract_by_rules()`：按句切分，匹配“我是/我叫/我的/我在/我负责/我们/本人/偏好/喜欢/不喜欢/习惯/记住/记得/部门/职位/邮箱/电话”等模式，句长 4~200，最多 3 条。
- 落点：
  - 主作用域：优先 `user`（启用时），否则 `agent`；
  - 若启用 `session`，额外写一条会话级；
- 去重：同 Agent + scope + content（+ user_id/session_id）已存在则跳过。
- 写入失败只记日志，不影响回复。

#### 4.9.4 手动管理与清理

- `GET /agents/{agent_id}/memory-config`、`PUT`。
- `GET /agents/{agent_id}/memories?scope=&user_id=&session_id=&page=&page_size=`。
- `POST /agents/{agent_id}/memories`：手动添加，user/session 作用域必须提供对应 ID。
- `DELETE /agents/{agent_id}/memories/{memory_id}`。
- `DELETE /agents/{agent_id}/memories?scope=agent|user|session`：按作用域批量清理，返回删除条数。

### 4.10 飞书接入

核心文件：`backend/app/services/feishu.py`、`backend/app/routers/feishu_bots.py`。

#### 4.10.1 客户端能力

`FeishuClient(app_id, app_secret)`：

- `tenant_token()`：带锁缓存 `tenant_access_token`，提前 120 秒过期；失败抛 `FeishuError`。
- `send_text(chat_id, text)`：`POST /im/v1/messages`，`msg_type=text`。
- `upload_file(path, filename)`：`POST /im/v1/files`，返回 `file_key`。
- `send_file(chat_id, file_key)`：`msg_type=file`。
- `download_resource(message_id, file_key, resource_type)`：下载消息中的文件/图片。

#### 4.10.2 会话映射

`_get_or_create_session()` 的匹配条件：

- `agent_id`
- `source="feishu"`
- `external_chat_id=chat_id`
- `chat_type`（`group` / `single`）

规则：

- 单聊（`p2p`）：`user_id = 发送者 open_id`，同一用户在同一 Agent 下复用会话；
- 群聊（`group`）：`user_id=""`，同一群共享上下文；
- 未绑定 Agent 的机器人收到消息：写错误日志并忽略；
- 已关闭的会话：忽略新消息（不自动重开）；
- 删除会话后，该聊天下一条消息会重新创建会话。

#### 4.10.3 消息接入

`handle_incoming_message()`：

1. 校验机器人已绑定 Agent。
2. 提取文本：
   - `text`：去掉 mention key；
   - `post`：递归提取 `text` 节点与标题；
   - 其他类型返回空。
3. 保存附件：
   - `file`：`download_resource(type="file")`；
   - `image`：`download_resource(type="image")`，文件名 `<image_key>.png`；
   - 写入 `data/uploads/feishu/<message_id>_<safe_name>`。
4. 空文本且无附件 → 忽略。
5. 获取/创建会话；关闭状态 → 忽略。
6. 写用户 `Message`，更新 `last_message_at`、`status=running`，commit。
7. `runtime.run_manager.start(session_id)`。
8. 运行结束后 `_notify_feishu()`：如果 `session.source == "feishu"` 且有内容，调用 `send_reply_for_session()`，按 `agent_id` 找到机器人，向 `external_chat_id` 发送文本（截断 8000）。

#### 4.10.4 长连接

`LongConnectionManager`：

- 每个 bot 一个 daemon 线程 + 停止事件；`start()` 若已有存活线程则跳过。
- 依赖 `lark-oapi`：
  - 未安装 → 状态 `unsupported`，`last_error` 提示安装依赖或改用 Webhook；
  - 已安装 → 构建 `EventDispatcherHandler` 注册 `P2ImMessageReceiveV1`，`lark.ws.Client` 阻塞运行；
  - SDK 内部自动重连；外层异常按 `FEISHU_WS_RECONNECT_INTERVAL * attempt`（最多 60s）退避并更新状态。
- 状态写入 `FeishuBot.status`：`connected / error / unsupported / disconnected`。
- 启动时 `start_bound_bots()` 只为 `long_polling` 且 `agent_id` 非空的机器人建连。

#### 4.10.5 Webhook

- `POST /api/v1/feishu/webhook/{bot_id}` 是公开路由（无 Bearer 鉴权），供飞书事件订阅回调。
- `type=url_verification` 或包含 `challenge` → 原样返回 challenge。
- 其他事件 → 加载 bot，`handle_event_payload()` 解析 `header.event_type`（`im.message.receive_v1` / `im.message.receive`），取 `event.message` 与 sender，交给 `handle_incoming_message()`。
- 返回 `{code:0, msg:"success"}`。

> 安全提示：Webhook 路由没有签名校验，生产环境应通过反向代理/网关限制来源，或按飞书规范补充签名验证。

#### 4.10.6 管理接口

- `GET/POST /feishu-bots`、`PUT/DELETE /feishu-bots/{bot_id}`；
- `PUT /feishu-bots/{bot_id}/agent`：绑定/解绑 Agent（`agent_id` 唯一，1:1）；
- `GET /feishu-bots/{bot_id}/status`：状态 + `long_connection_alive`；
- `POST /feishu-bots/{bot_id}/connect` / `disconnect`；
- `POST /feishu-bots/{bot_id}/messages`：指定 `chat_id` 发送文本/附件（测试用）；
- `GET /feishu-bots/{bot_id}/sessions`：查看该 Agent 的飞书会话概况。

### 4.11 模型供应商与凭据

核心文件：`backend/app/routers/model_providers.py`、`backend/app/services/llm.py`、`backend/app/crypto.py`。

- `ModelProvider`：`name / provider_type(ark|openai) / api_key_encrypted / base_url / available_models / embedding_models / status / last_error`。
- API Key 创建/更新时 `encrypt_secret()`：
  - `ENCRYPTION_KEY` SHA-256 → 32 字节；
  - 12 字节随机 nonce + AES-GCM；
  - 存储 `v1:` + base64(nonce + ciphertext)；
  - 历史明文（不带 `v1:`）读取时直接返回，兼容旧数据，但不再写回明文。
- 接口只返回 `api_key_masked`（`****` + 后四位）。
- `POST /model-providers/{id}/test`：
  - 必须有 API Key；
  - 必须声明至少一个对话模型（`available_models`），否则 400；
  - 用第一个对话模型发 `ping`，`temperature=0, max_tokens=8, timeout=30s`；
  - 成功 → `verified`；失败 → `error` + `last_error`；失败返回 409。
- `POST /model-providers/{id}/test-embedding`：
  - 必须声明 Embedding 模型；
  - 真实调用一次 `/embeddings`；
  - 失败仍返回 200 + `success=false`，**不修改**供应商整体状态，避免污染对话测试结果。
- Agent 模型绑定：
  - `PUT /agents/{agent_id}/model`，`provider_id + model_name + temperature(0~2) + max_tokens(1~32768) + top_p(0~1]`；
  - 不强制 `model_name` 在 `available_models` 中（允许 ARK 推理接入点 ID 等自定义名）；
  - `GET /agents/{agent_id}/model`。
- `llm.chat_completion()`：
  - 流式 `stream: true`；
  - 逐行解析 `data:`，处理 `[DONE]`；
  - 支持 `delta.content`、`delta.reasoning_content` / `delta.reasoning`、`delta.tool_calls`、`usage`；
  - HTTP 错误映射：401/403/invalid api key → `auth`；429/quota/rate limit → `quota`；404 + model → `unknown`（模型不存在）；其他 → `unknown`；
  - `httpx.TimeoutException` → `timeout`；`httpx.HTTPError` → `unknown`（网络失败）；
  - 中断时保留内容并追加“（已中断）”；
  - 无 usage 时用 `estimate_tokens()` 估算。

### 4.12 审计、指标与日志

- 审计：`audit.record()` 写 `audit_logs`，字段 `operator / action / target_type / target_id / detail(JSON)`。关键操作包括登录/登出、Agent CRUD/状态/复制/彻底删除、角色文件保存/回溯、模型绑定、Skill 安装/绑定/启停/升级、知识库绑定、会话创建/发送/中断/续跑/关闭/删除、机器人创建/绑定/连接。
- 指标：
  - `GET /metrics/overview`：Agent 状态计数、Session 状态计数、消息数、Token 总量、错误数、飞书机器人状态。
  - `GET /metrics/token-usage?group_by=day|agent|model`：按维度聚合 `ExecutionTrace` 的输入/输出 Token 与调用次数。
  - `GET /metrics/errors`：按 `error_type` 聚合错误，返回最近错误明细。
- 审计查询：`GET /audit-logs?action=&operator=&target_type=&start=&end=&page=&page_size=`。
- 日志：见 4.1.2；请求、Agent 运行、知识库检索/索引共用 `req`，运行线程补 `session/agent/run`，索引线程补 `kb/doc`。

---

## 5. 前端结构

### 5.1 路由与页面

`frontend/src/App.tsx`：

| 路由 | 页面 | 职责 |
|------|------|------|
| `/login` | `Login.tsx` | 用户名/密码登录；已登录跳转工作台 |
| `/dashboard` | `Dashboard.tsx` | 总览：Agent/Session 状态、Token、错误、最近审计、Agent 快捷入口 |
| `/chat` | `Chat.tsx` | 选择已启用 Agent、会话列表、消息流、附件、中断/续跑/关闭、SSE |
| `/agents` | `Agents.tsx` | Agent 列表、搜索/筛选、创建、启停、复制、删除 |
| `/agents/:agentId` | `AgentDetail.tsx` | 七个 Tab：概览/角色文件/模型/Skill/知识库/记忆/飞书 |
| `/models` | `Models.tsx` | 供应商 CRUD、对话/Embedding 连接测试、模型列表维护 |
| `/skills` | `Skills.tsx` | 本机 Skill 库扫描、详情、安装申请审批 |
| `/knowledge` | `Knowledge.tsx` | 知识库 CRUD、文档上传/重试/删除、Embedding 配置、重建索引、试检索 |
| `/memory` | `Memory.tsx` | 按 Agent 进入记忆管理入口 |
| `/feishu` | `Feishu.tsx` | 机器人 CRUD、绑定 Agent、连接/断开、Webhook 地址、会话概况 |
| `/sessions` | `Sessions.tsx` | 按 Agent 浏览 Session 列表 |
| `/sessions/:sessionId` | `SessionDetail.tsx` | 消息历史、执行轨迹、中断/续跑/关闭、删除 |
| `/audit` | `Audit.tsx` | 审计日志、Token 用量、错误统计 |

`RequireAuth` 只检查本地 `token` 是否存在；无 token 重定向 `/login`。真正的鉴权由后端 401 触发前端清理并跳转。

### 5.2 状态与数据流

- 没有 Redux/Zustand；页面使用局部 `useState` + `useCallback`，跨页共享仅 `AuthContext`。
- `Toast` 是页面级轻提示，通过 `useToast()` 使用。
- 详情页采用“父组件 `load()` 拉全量 → Tab 通过 `onChanged` 通知父组件刷新”的模式，避免每个 Tab 维护重复的 Agent 详情。
- 列表分页参数统一 `page/page_size`；前端多数页面一次拉 100 条（小规模假设）。

### 5.3 API 客户端

`frontend/src/api/client.ts`：

- `API_BASE = import.meta.env.VITE_API_BASE ?? '/api/v1'`。
- Token 与用户信息存 `localStorage`：
  - `agent_platform_token`
  - `agent_platform_user`
- `request()`：
  - 自动加 `Authorization: Bearer`；
  - 非 `FormData` 自动加 `Content-Type: application/json`；
  - 网络失败 → `ApiError('无法连接后端服务...')`；
  - 401 → 清空本地会话并跳 `/login`；
  - 业务 `code != 0` 或 HTTP 非 2xx → `ApiError(message, code)`；
  - 成功返回 `payload.data`。
- `api.get/post/put/patch/delete/upload` 是唯一出口；`upload` 使用 `FormData`。
- 工具函数：`formatTime`、`formatNumber`、`formatSize`。

### 5.4 SSE 客户端

`frontend/src/api/stream.ts`：

- `SSEParser`：增量解析，处理多行 data、event、id、retry、CRLF、注释。
- `consumeEventStream(path, { signal, onOpen, onEvent })`：
  - 使用 `fetch` + `ReadableStream`；
  - 携带 Bearer Token；
  - 401 抛 `ApiError(1002)`；
  - 非 2xx 尝试解析 JSON 错误；
  - 结束后 `reader.cancel()` 并释放锁。

`frontend/src/hooks/useSessionStream.ts`：

- 入参 `sessionId`、回调集合、`enabled`。
- 回调：`onSnapshot / onMessage / onStatus / onStreamStart / onDelta / onReasoningDelta / onToolCall / onDeleted / onError`。
- 状态机与重连策略见 4.3.5。
- 关键常量：`MAX_FAILURES=3`、`HEARTBEAT_TIMEOUT=35s`、`FALLBACK_RETRY=15s`、`BACKOFF=[1,2,4,8,15]s`。

### 5.5 对话页数据合并

`Chat.tsx` 是前端最复杂的页面，核心状态：

- `sessions`：当前 Agent 的会话列表；
- `session`：当前会话；
- `messages`：当前消息数组；
- `liveToolCalls: Record<messageId, ToolCall[]>`：SSE 实时工具调用；
- `streamState`：SSE 状态，用于顶部徽标与轮询回退。

合并规则：

1. `snapshot`：直接替换 `session` 与 `messages`，清空 `liveToolCalls`，合并会话列表。
2. `stream_start`：按消息 ID 插入或覆盖。
3. `delta`：找 `message_id`，追加 `content`；找不到时创建临时 assistant 消息（防止流先于草稿事件到达）。
4. `reasoning_delta`：追加 `token_usage.reasoning`；timeline 末段是 reasoning 就合并，否则新起一段。
5. `tool_call`：按 `call.id` 合并到 `liveToolCalls`；同时在 timeline 插入 `{type:'tool', id}`（已存在则不动）。
6. `message`：按 ID 覆盖；若消息带持久化 `tool_calls`，删除该消息的实时工具列表，避免重复。
7. `status`：合并会话列表与当前会话。
8. `deleted`：清空当前会话与消息，从列表移除，提示“当前会话已被删除”。
9. `polling` 状态：每 2.5s 重新拉取 session + messages。

滚动策略：发送/快照/最终消息滚动到底部；增量滚动节流 120ms，避免每个 token 都触发滚动。

### 5.6 组件

- `Layout.tsx`：固定左侧 240px 深色侧边栏，三组导航（运营/构建/运维），底部用户信息与退出。
- `ui.tsx`：`Button / Card / Badge / StatusBadge / Tabs / Modal / Field / Input / Textarea / Select / Spinner / EmptyState / PageHeader` 等基础组件。
- `MessageBubble.tsx`：用户/助手气泡、Markdown、思考过程、工具时间线、附件、Token 用量、详情弹窗。
- `ToolCallList.tsx`：工具调用折叠列表；`statusStyles` 定义六种状态颜色与图标。
- `DeleteAgentModal.tsx`：软删除 vs 彻底删除；彻底删除需要输入确认，展示将清理的关联数据。
- `DeleteSessionModal.tsx`：展示将删除的消息/轨迹/记忆/附件数量。
- `DetailPopover.tsx`：知识库诊断等详情浮层。
- `Toast.tsx`：成功/错误/信息提示。

### 5.7 样式与构建

- Tailwind `content` 覆盖 `index.html` 与 `src/**/*.{ts,tsx}`。
- 自定义 `brand` 色板（indigo 系）、字体栈（PingFang SC 等）、`shadow-card`。
- `index.css` 定义 `scrollbar-thin` 与 `.markdown-body` 的标题、列表、代码、表格、引用样式。
- `npm run build` = `tsc -b && vite build`；类型错误会阻断构建。
- Vite dev server：`5173`，`/api` 与 `/uploads` 代理到 `127.0.0.1:8000`。
- 单进程部署时，后端检测 `frontend/dist/index.html` 与 `assets/` 后直接托管；SPA 兜底路由排除 `api/`、`uploads/`、`docs`、`openapi.json`。

---

## 6. 数据模型与关键接口

### 6.1 表总览

共 20 张表，全部定义在 `backend/app/models.py`。主键统一为 32 位 UUID hex（`new_id()`），时间统一 UTC（`datetime.now(UTC)`）。

| # | 表 | 作用 | 关键字段 / 关系 |
|---|----|------|-----------------|
| 1 | `users` | 平台用户 | `username` 唯一、`password_hash`、`is_admin` |
| 2 | `revoked_tokens` | 登出后的 JWT 黑名单 | `jti` 主键、`expires_at` |
| 3 | `agents` | Agent 主表 | `name`、`description`、`status`、`avatar` |
| 4 | `role_file_versions` | 角色文件版本 | `agent_id` FK、`file_type`、`content`、`version`、`operator`；唯一约束 `(agent_id,file_type,version)` |
| 5 | `model_providers` | 模型供应商 | `provider_type`、`api_key_encrypted`、`base_url`、`available_models` JSON、`embedding_models` JSON、`status` |
| 6 | `agent_model_bindings` | Agent ↔ 模型（1:1） | `agent_id` 唯一 FK、`provider_id` FK、`model_name`、`temperature`、`max_tokens`、`top_p` |
| 7 | `skills` | 平台 Skill 库 | `name` 唯一、`description`、`version`、`source`、`instructions` |
| 8 | `agent_skill_bindings` | Agent ↔ Skill | `agent_id` FK、`skill_id` FK、`enabled`、`bound_version`；唯一 `(agent_id,skill_id)` |
| 9 | `skill_install_requests` | 安装申请 / 审批 | `agent_id`、`session_id`、`skill_slug`、`skill_url`、`status`、`requested_by`、`reviewed_by` |
| 10 | `knowledge_bases` | 知识库 | `name`、`description`、`embedding_provider_id`、`embedding_model` |
| 11 | `documents` | 知识库文档 | `kb_id` FK、`filename`、`file_path`、`status`、`chunk_count`、`embedding_backend/provider_id/model/error` |
| 12 | `document_chunks` | 文档分块 | `document_id` FK、`kb_id`、`seq`、`content`、`embedding` JSON |
| 13 | `agent_kb_bindings` | Agent ↔ 知识库 | `agent_id` FK、`kb_id` FK、`top_k`、`similarity_threshold`；唯一 `(agent_id,kb_id)` |
| 14 | `memory_configs` | Agent 记忆配置 | `agent_id` 唯一 FK、三个 scope 开关、`write_strategy` |
| 15 | `memory_entries` | 记忆条目 | `agent_id`、`scope`、`user_id`、`session_id`、`content`、`source` |
| 16 | `feishu_bots` | 飞书机器人 | `app_id` 唯一、`app_secret_encrypted`、`agent_id` 唯一、`connection_mode`、`status`、`last_error` |
| 17 | `sessions` | 对话会话 | `agent_id`、`user_id`、`title`、`source(web/feishu)`、`chat_type(single/group)`、`external_chat_id`、`status`、`last_message_at` |
| 18 | `messages` | 消息 | `session_id` FK、`role`、`content`、`attachments` JSON、`token_usage` JSON |
| 19 | `execution_traces` | 执行轨迹 / Token | `session_id` 索引（无 FK）、`agent_id`、模型、tokens、`tool_calls` JSON、耗时、状态、错误 |
| 20 | `audit_logs` | 审计 | `operator`、`action`、`target_type`、`target_id`、`detail` JSON |

### 6.2 关系与删除语义

```
agents 1 ── n role_file_versions
agents 1 ── 1 agent_model_bindings ── 1 model_providers
agents 1 ── n agent_skill_bindings ── 1 skills
agents 1 ── n agent_kb_bindings ── 1 knowledge_bases
knowledge_bases 1 ── n documents 1 ── n document_chunks
agents 1 ── 1 memory_configs
agents 1 ── n memory_entries
agents 1 ── 0..1 feishu_bots
agents 1 ── n sessions 1 ── n messages
sessions 1 ── n execution_traces（无 FK，按 session_id 逻辑关联）
```

删除语义：

- **Agent 软删除**：`DELETE /agents/{id}` → `status=deleted`；可在“已删除”中恢复（`restore → draft`）。要求先停用，且没有 `running/interrupted` 会话。
- **Agent 彻底删除**：`DELETE /agents/{id}?purge=true`：
  - 存在执行中的会话 → 409；
  - 清理角色文件版本、模型/Skill/知识库绑定、记忆配置与条目、全部 Session/Message/ExecutionTrace、`skill_install_requests`、会话附件文件、`data/workspaces/<agent_id>`；
  - 平台级 Skill、知识库与文档、飞书机器人配置保留；机器人解绑并置为 `disconnected`；
  - 审计只保留删除操作与计数快照。
- **Session 删除**：物理删除，不提供软删除。显式清理 Message、ExecutionTrace、MemoryEntry（session 级）、SkillInstallRequest，删除附件文件，然后删除 Session；commit 后 publish `deleted`。
- **文档删除**：删除 Document（级联删除 chunk 由 ORM 处理），删除磁盘文件。
- **知识库删除**：显式删除分块，ORM 级联删除文档，删除磁盘文件。**当前接口不检查 Agent 绑定，也不显式删除 `agent_kb_bindings`**；SQLite 外键级联不生效时会留下指向已删除知识库的孤立绑定，建议删除前先在 Agent 知识库 Tab 解绑，或在路由中补显式清理（见 10.1 坑 28）。

### 6.3 状态机

#### Agent

```
draft ──activate（需绑定模型）──► active ──deactivate──► inactive
  │                                                        │
  └────────────── delete ──────────────┐                   │
                                       ▼                   │
                                    deleted ◄── delete ────┘
                                       │
                                       └── restore ──► draft
```

- `active` 不能直接删除，必须先停用；
- `draft` / `inactive` 可以软删除；
- `deleted` 只能恢复为 `draft`；
- 存在 `running` / `interrupted` 会话时软删除返回 409。

#### Session

```
idle ──send──► running ──成功──► idle
  │                │
  │                └──interrupt──► interrupted ──resume──► running
  │                                     │
  ├──────────────close──────────────────┤
  ▼                                     ▼
closed ◄───────────────────────────────┘
```

- `running` 时拒绝再次发送、关闭、删除；
- `closed` 时拒绝发送；飞书消息忽略；
- 进程重启后残留 `running` → `interrupted`。

#### Document

```
uploading ──► parsing ──► indexing ──► ready
     │            │            │
     └────────────┴────────────┴──► failed（error_reason / embedding_error）
```

#### SkillInstallRequest

```
pending ──approve──► approved
   └─────reject───► rejected
```

#### FeishuBot

`disconnected / connected / error / unsupported`；`connect` 只对 `long_polling` 且已绑定 Agent 生效。

#### ModelProvider

`unconfigured（无 Key）/ unverified（有 Key 未测试）/ verified / error`。

### 6.4 API 约定

- Base URL：`/api/v1`（`API_PREFIX` 可改）。
- 鉴权：除登录与飞书 Webhook 外，全部要求 `Authorization: Bearer <JWT>`。
- 响应：`{code, message, data}`；分页 `data = {items, total, page, page_size}`。
- 错误：HTTP 状态码 + 业务 `code`；前端以 `code != 0` 视为失败。
- 时间：ISO 8601 UTC 字符串（`serializers.iso()`）。
- 密钥：只返回掩码，不返回明文。
- SSE：`GET /sessions/{id}/events`，`text/event-stream`，事件格式见 6.6。

### 6.5 接口清单

#### 认证

| 方法 | 路径 | 说明 |
|------|------|------|
| POST | `/auth/login` | 用户名/密码登录，返回 `access_token / token_type / expires_in / user` |
| POST | `/auth/logout` | 将当前 JWT `jti` 写入黑名单 |
| GET | `/auth/me` | 当前用户 |

#### Agent

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/agents` | 分页；`status`（含 `all`）、`name` 模糊搜索 |
| POST | `/agents` | 创建，初始 `draft`，同时创建默认记忆配置 |
| GET | `/agents/{agent_id}` | 详情：角色文件最新版、模型、Skill、知识库、记忆配置、飞书、会话数 |
| PUT | `/agents/{agent_id}` | 更新名称/描述/头像 |
| DELETE | `/agents/{agent_id}` | 软删除；`?purge=true` 物理删除 |
| PATCH | `/agents/{agent_id}/status` | `activate / deactivate / restore` |
| POST | `/agents/{agent_id}/duplicate` | 复制配置（不含会话与记忆条目） |

#### 角色文件

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/agents/{agent_id}/role-files` | 四类文件当前版本 |
| PUT | `/agents/{agent_id}/role-files/{file_type}` | 保存新版本（版本号自增） |
| GET | `/agents/{agent_id}/role-files/{file_type}/versions` | 版本历史（倒序） |
| POST | `/agents/{agent_id}/role-files/{file_type}/versions/{version}/restore` | 基于旧版本生成新版本 |

`file_type` 支持大小写与 `.md` 后缀的宽松匹配，内部归一化为 `Agent.md / USER.md / IDENTITY.md / SOUL.md`。

#### 模型供应商与绑定

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/model-providers` | 列表 + 全局默认 Embedding 模型 |
| POST | `/model-providers` | 创建；API Key 加密 |
| GET | `/model-providers/{provider_id}` | 详情 |
| PUT | `/model-providers/{provider_id}` | 更新（只有传了非空 `api_key` 才重新加密） |
| POST | `/model-providers/{provider_id}/test` | 对话连接测试 |
| POST | `/model-providers/{provider_id}/test-embedding` | Embedding 连接测试 |
| GET | `/model-providers/{provider_id}/models` | 可用对话/Embedding 模型 + 默认 Base URL |
| PUT | `/agents/{agent_id}/model` | 绑定/更新 Agent 模型 |
| GET | `/agents/{agent_id}/model` | 查询绑定 |

#### Skill

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/skills` | 平台 Skill 列表（含绑定 Agent 数） |
| POST | `/skills` | 创建平台 Skill 并写受管目录 |
| PUT | `/skills/{skill_id}` | 更新并重写受管目录 |
| DELETE | `/skills/{skill_id}` | 卸载；仍被 Agent 绑定时 409 |
| GET | `/skills/discovered` | 扫描本机 Skill 库 |
| GET | `/skills/discovered/detail?path=` | 单个技能正文与文件列表 |
| GET | `/skills/presets` | 预置清单 + `install_enabled` |
| GET | `/skills/install-requests?status=` | 安装申请列表 |
| POST | `/skills/install-requests/url` | 管理员提交 URL 安装申请 |
| POST | `/skills/install-requests/{request_id}/approve` | 审批通过并绑定 |
| POST | `/skills/install-requests/{request_id}/reject` | 拒绝 |
| GET | `/agents/{agent_id}/skills` | Agent 已绑定 Skill |
| POST | `/agents/{agent_id}/skills` | 用 `skill_id` 或 `skill_path` 绑定 |
| POST | `/agents/{agent_id}/skills/presets/{slug}` | 管理员直接安装预置技能 |
| PATCH | `/agents/{agent_id}/skills/{skill_id}` | 启停 |
| DELETE | `/agents/{agent_id}/skills/{skill_id}` | 解绑 |
| POST | `/agents/{agent_id}/skills/{skill_id}/upgrade` | 升级绑定版本到当前版本 |

#### 知识库

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/knowledge-bases` | 列表（含文档数、Embedding 生效配置） |
| POST | `/knowledge-bases` | 创建 |
| GET | `/knowledge-bases/{kb_id}` | 详情 |
| PUT | `/knowledge-bases/{kb_id}` | 更新名称/描述/Embedding 配置 |
| DELETE | `/knowledge-bases/{kb_id}` | 删除；需无 Agent 绑定 |
| POST | `/knowledge-bases/search` | 独立试检索 |
| POST | `/knowledge-bases/{kb_id}/reindex` | 用当前配置重建全部文档索引 |
| POST | `/knowledge-bases/{kb_id}/documents` | 上传文档（multipart） |
| GET | `/knowledge-bases/{kb_id}/documents?status=` | 文档列表 |
| DELETE | `/knowledge-bases/{kb_id}/documents/{document_id}` | 删除文档 |
| POST | `/knowledge-bases/{kb_id}/documents/{document_id}/retry` | 重新解析/索引 |
| GET | `/agents/{agent_id}/knowledge-bases` | Agent 已绑定知识库 |
| POST | `/agents/{agent_id}/knowledge-bases` | 绑定/更新 `top_k` 与阈值 |
| DELETE | `/agents/{agent_id}/knowledge-bases/{kb_id}` | 解绑 |

#### 记忆

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/agents/{agent_id}/memory-config` | 记忆配置 |
| PUT | `/agents/{agent_id}/memory-config` | 更新作用域与写入策略 |
| GET | `/agents/{agent_id}/memories` | 分页；按 `scope/user_id/session_id` 过滤 |
| POST | `/agents/{agent_id}/memories` | 手动添加 |
| DELETE | `/agents/{agent_id}/memories/{memory_id}` | 删除单条 |
| DELETE | `/agents/{agent_id}/memories?scope=` | 按作用域批量清理 |

#### 飞书

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/feishu-bots` | 列表 |
| POST | `/feishu-bots` | 创建（App Secret 加密） |
| PUT | `/feishu-bots/{bot_id}` | 更新名称/Secret/连接方式 |
| DELETE | `/feishu-bots/{bot_id}` | 删除并停止长连接 |
| PUT | `/feishu-bots/{bot_id}/agent` | 绑定/解绑 Agent |
| GET | `/feishu-bots/{bot_id}/status` | 状态 + 长连接线程存活 |
| POST | `/feishu-bots/{bot_id}/connect` | 建立长连接 |
| POST | `/feishu-bots/{bot_id}/disconnect` | 断开长连接 |
| POST | `/feishu-bots/{bot_id}/messages` | 主动发送文本/附件 |
| GET | `/feishu-bots/{bot_id}/sessions` | 该 Agent 的飞书会话概况 |
| POST | `/feishu/webhook/{bot_id}` | 飞书事件回调（公开） |

#### 会话

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/agents/{agent_id}/sessions?status=` | 某 Agent 的会话列表 |
| POST | `/agents/{agent_id}/sessions` | 创建 Web 会话 |
| GET | `/sessions/{session_id}` | 会话详情（含 Agent 摘要） |
| GET | `/sessions/{session_id}/messages` | 消息分页（升序） |
| POST | `/sessions/{session_id}/messages` | 发送消息并启动运行 |
| POST | `/sessions/{session_id}/interrupt` | 中断运行 |
| POST | `/sessions/{session_id}/resume` | 续跑 |
| PATCH | `/sessions/{session_id}/status` | `{action:"close"}` 关闭 |
| DELETE | `/sessions/{session_id}` | 物理删除 |
| GET | `/sessions/{session_id}/traces` | 执行轨迹分页 |
| GET | `/sessions/{session_id}/events` | SSE 实时事件 |

#### 运维与上传

| 方法 | 路径 | 说明 |
|------|------|------|
| GET | `/audit-logs` | 审计分页查询 |
| GET | `/metrics/token-usage?group_by=day\|agent\|model` | Token 用量 |
| GET | `/metrics/errors` | 错误统计 |
| GET | `/metrics/overview` | 平台总览 |
| POST | `/uploads` | 对话附件上传（multipart，字段名 `file`） |
| GET | `/health` | 健康检查（不在 `/api/v1` 下） |

### 6.6 关键 JSON 结构

#### 6.6.1 Message.token_usage

```json
{
  "input_tokens": 1820,
  "output_tokens": 436,
  "streaming": true,
  "run_id": "run_ab12cd34ef56",
  "reasoning": "用户问的是 E81 控制台地址，先检索知识库……",
  "timeline": [
    { "type": "reasoning", "text": "用户问的是 E81 控制台地址，先检索知识库……" },
    { "type": "tool", "id": "call-abc123" }
  ],
  "knowledge": {
    "bound_kbs": 1,
    "returned": 2,
    "reason": "ok",
    "max_score": 0.8342,
    "tool_calls": 1
  },
  "knowledge_sources": [
    { "filename": "环境清单.md", "kb_name": "运维知识库", "score": 0.8342 }
  ],
  "tool_calls": [
    {
      "id": "call-abc123",
      "name": "search_knowledge_base",
      "arguments": { "query": "E81 控制台地址", "top_k": 3, "kb_name": "" },
      "status": "success",
      "duration_ms": 42,
      "hits": 2,
      "error": "",
      "result": "{\"query\":\"E81 控制台地址\",\"count\":2,...}",
      "max_score": 0.8342,
      "below_threshold": false,
      "sources": [
        { "filename": "环境清单.md", "kb_name": "运维知识库", "score": 0.8342 }
      ],
      "started_at": "2026-12-08T02:15:01.123456+00:00"
    }
  ]
}
```

#### 6.6.2 SSE 事件示例

```
retry: 3000

event: snapshot
data: {"session":{"id":"...","status":"running",...},"messages":[...]}

event: stream_start
data: {"type":"stream_start","session_id":"...","message":{"id":"...","role":"assistant","content":"","token_usage":{"streaming":true,"run_id":"run_..."},"created_at":"..."}}

event: reasoning_delta
data: {"type":"reasoning_delta","session_id":"...","message_id":"...","delta":"先确认用户问的是","seq":1}

event: tool_call
data: {"type":"tool_call","session_id":"...","message_id":"...","call":{"id":"call-abc","name":"search_knowledge_base","arguments":{"query":"E81"},"status":"running","duration_ms":0,"hits":0,"error":"","result":"","sources":[],"started_at":"..."},"seq":1}

event: delta
data: {"type":"delta","session_id":"...","message_id":"...","delta":"E81 的","seq":1}

event: message
data: {"type":"message","session_id":"...","message":{"id":"...","role":"assistant","content":"完整回答……","token_usage":{...},"created_at":"..."}}

event: status
data: {"type":"status","session_id":"...","session":{"id":"...","status":"idle",...}}

event: ping
data: {"ts":1765150500000}

event: error
data: {"type":"error","code":"slow_client","message":"客户端处理过慢，请重新连接获取快照"}

event: deleted
data: {"type":"deleted","session_id":"..."}
```

### 6.7 核心流程示例

#### 6.7.1 登录

```http
POST /api/v1/auth/login
Content-Type: application/json

{ "username": "admin", "password": "admin123" }
```

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "access_token": "eyJhbGciOi...",
    "token_type": "bearer",
    "expires_in": 43200,
    "user": { "id": "...", "username": "admin", "display_name": "平台管理员", "is_admin": true }
  }
}
```

#### 6.7.2 从零配置一个可用 Agent

```http
# 1. 创建 Agent
POST /api/v1/agents
{ "name": "运维助手", "description": "回答环境与故障问题" }

# 2. 保存角色文件（版本 1）
PUT /api/v1/agents/{agent_id}/role-files/Agent.md
{ "content": "你是运维助手，回答前先检索知识库。" }

# 3. 创建模型供应商（API Key 加密入库）
POST /api/v1/model-providers
{
  "name": "ARK 生产",
  "provider_type": "ark",
  "api_key": "sk-...",
  "base_url": "",
  "available_models": ["doubao-pro-32k"],
  "embedding_models": ["text-embedding-3-small"]
}

# 4. 测试连接
POST /api/v1/model-providers/{provider_id}/test

# 5. 绑定模型
PUT /api/v1/agents/{agent_id}/model
{
  "provider_id": "{provider_id}",
  "model_name": "doubao-pro-32k",
  "temperature": 0.5,
  "max_tokens": 2048,
  "top_p": 0.9
}

# 6. 启用（未绑定模型会 409）
PATCH /api/v1/agents/{agent_id}/status
{ "action": "activate" }
```

#### 6.7.3 创建会话并发送消息

```http
POST /api/v1/agents/{agent_id}/sessions
{ "title": "E81 环境排查" }
```

```json
{ "code": 0, "message": "会话已创建", "data": { "id": "session-id", "status": "idle", ... } }
```

```http
POST /api/v1/sessions/{session_id}/messages
{
  "content": "E81 环境的控制台地址是什么？",
  "attachments": [
    { "filename": "拓扑.png", "size": 20480, "url": "/uploads/chat/ab12cd34ef56_拓扑.png" }
  ]
}
```

```json
{
  "code": 0,
  "message": "消息已发送，Agent 正在执行",
  "data": {
    "message": { "id": "msg-id", "role": "user", "content": "...", "attachments": [...] },
    "session": { "id": "session-id", "status": "running", ... }
  }
}
```

随后前端通过 SSE 接收增量；也可以轮询 `GET /sessions/{id}/messages`。

#### 6.7.4 试检索

```http
POST /api/v1/knowledge-bases/search
{
  "query": "E81 控制台",
  "kb_ids": ["{kb_id}"],
  "document_ids": [],
  "top_k": 5,
  "similarity_threshold": 0.1
}
```

```json
{
  "code": 0,
  "message": "success",
  "data": {
    "query": "E81 控制台",
    "hits": [
      {
        "chunk_id": "...",
        "kb_id": "...",
        "kb_name": "运维知识库",
        "document_id": "...",
        "filename": "环境清单.md",
        "content": "E81 控制台地址：https://...",
        "score": 0.8342,
        "vector_score": 0.512,
        "lexical_score": 0.834,
        "embedding_backend": "api",
        "embedding_model": "text-embedding-3-small",
        "embedding_provider_id": "...",
        "embedding_provider_name": "ARK 生产",
        "query_embedding_used": true
      }
    ],
    "total": 1,
    "top_k": 5,
    "similarity_threshold": 0.1,
    "below_threshold": false,
    "vector_backends": [
      {
        "backend": "api",
        "model": "text-embedding-3-small",
        "provider_id": "...",
        "provider_name": "ARK 生产",
        "query_embedding": "ok",
        "query_error": "",
        "documents": 1,
        "chunks": 24,
        "hits": 1
      }
    ],
    "diagnostics": {
      "bound_kbs": 1,
      "ready_documents": 1,
      "candidate_chunks": 24,
      "returned": 1,
      "max_score": 0.8342,
      "threshold_min": 0.1,
      "threshold_max": 0.1,
      "reason": "ok",
      "below_threshold": false
    }
  }
}
```

#### 6.7.5 附件上传

```http
POST /api/v1/uploads
Authorization: Bearer ...
Content-Type: multipart/form-data

file=@./拓扑.png
```

```json
{
  "code": 0,
  "message": "文件已上传",
  "data": {
    "filename": "拓扑.png",
    "size": 20480,
    "url": "/uploads/chat/ab12cd34ef56_拓扑.png",
    "uploaded_by": "admin"
  }
}
```

把返回对象原样放入消息的 `attachments` 数组即可；运行前平台会把它复制到 Agent workspace。

---

## 7. 从零搭建的开发顺序与里程碑

推荐**先做纵向切片，再横向扩展**：先让“创建 Agent → 绑定模型 → 发消息 → SSE 流式返回”跑通，再逐步加 Skill、知识库、记忆、飞书。不要先做完所有 CRUD 再碰运行时，否则最难的部分会积压到最后。

### 7.1 依赖关系

```
M0 工程骨架
  └─► M1 认证与用户
        └─► M2 Agent 配置域（角色文件/模型/凭据）
              └─► M3 会话运行时 + SSE（最关键）
                    ├─► M4 veadk 适配 + 工具可观测
                    ├─► M5 Skill
                    ├─► M6 知识库
                    ├─► M7 长期记忆
                    └─► M8 飞书
                          └─► M9 运维与治理
                                └─► M10 前端完善与私有化交付
```

### 7.2 里程碑与验收标准

#### M0 工程骨架

交付：

- `backend/` + `frontend/` 目录；`requirements.txt`、`package.json`、`vite.config.ts`、Tailwind。
- `config.py`、`database.py`、`errors.py`、`logging_setup.py`、`middleware.py`、`main.py`。
- `/health`；`/docs`；统一响应；`RequestContextMiddleware`。
- Dockerfile / docker-compose 初版。

验收：

- `uvicorn app.main:app --reload` 启动，`GET /health` 返回 `{"status":"ok",...}`。
- 任意未处理异常返回 `{code:1500,...}`，日志有 `req` 与堆栈。
- `npm run build` 通过。

#### M1 认证与用户

交付：

- `users`、`revoked_tokens` 表；`security.py`；`deps.py`；`auth.py`；`seed()` 创建管理员。
- 前端 `Login`、`AuthContext`、`api/client.ts` 401 处理。

验收：

- 默认管理员可登录；错误密码 401；无 Token 访问业务接口 401；登出后旧 Token 失效。
- 密码哈希不是明文；JWT 过期时间符合 `JWT_EXPIRE_MINUTES`。

#### M2 Agent 配置域

交付：

- `agents`、`role_file_versions`、`model_providers`、`agent_model_bindings`。
- Agent CRUD/状态/复制；角色文件版本与回溯；供应商 CRUD、AES-GCM 加密、掩码、连接测试；模型绑定。
- 前端 Agent 列表/详情、角色文件 Tab、模型 Tab、模型配置页。

验收：

- 创建 → 保存角色文件 → 绑定模型 → 启用成功；未绑定模型启用 409。
- API 响应不出现明文 Key；数据库中是 `v1:` 密文。
- 角色文件每次保存版本 +1；回溯生成新版本而不是覆盖历史。
- 复制 Agent 会复制最新角色文件、模型、Skill/知识库绑定与记忆配置，不复制会话。

#### M3 会话运行时 + SSE（最关键）

交付：

- `sessions`、`messages`、`execution_traces`。
- `sessions` 路由：创建、列表、消息、中断、续跑、关闭、删除、轨迹、SSE。
- `llm.py` 流式调用；`runtime.generate_reply()` 先实现 `fake` 与 `native`；`RunManager`；`session_events`。
- 前端 `Chat`、`useSessionStream`、`MessageBubble`（先不做工具/思考）。

验收：

- `fake` 模式端到端：发送消息 → SSE `stream_start` → 多个 `delta` → `message` → `status=idle`。
- 直接访问 `/sessions/{id}/messages` 能看到最终内容；`execution_traces` 有 Token 与耗时。
- 中断：状态 `interrupted`，已生成内容保留；续跑能继续。
- 断线重连：快照包含草稿已落库内容；前端按 ID 覆盖，不重复。
- 删除：消息/轨迹/会话级记忆/附件显式清理；在线客户端收到 `deleted`。

> 此阶段先不做 veadk，避免同时调试“框架 + 流式 + 前端”三件事。先用 native 把协议和状态机跑通。

#### M4 veadk 适配 + 工具可观测

交付：

- `_run_veadk()`；`veadk` / `auto` 模式；`ToolCallRecorder`；工具回调；`_merge_tool_calls`；timeline 持久化。
- 前端 `ToolCallList` 与思考过程展示。
- `RUNTIME_ENGINE=veadk` 失败即报错；`auto` 降级并 `on_reset()`。

验收：

- veadk 路径能流式输出；没有 usage 时 Token 估算合理。
- 工具调用产生 `running → success/error` 两次 SSE；最终消息 `tool_calls` 与 `timeline` 完整。
- 中文 Agent 名不导致 ADK 校验失败（内部使用 ASCII 节点名）。
- `auto` 下 veadk 异常时前端不会出现“重复内容”：旧增量被清空后重新推送。

#### M5 Skill

交付：

- `skills`、`agent_skill_bindings`、`skill_install_requests`。
- 预置技能、受管目录、扫描、绑定、启停、升级；`SkillToolset(LAZY)`；`install_skill` 审批；URL 安装；SkillHub 工具。
- 前端 `Skills` 页、Agent Skill Tab。

验收：

- 平台 Skill 会写 `SKILLS_DIR/library/<code>/SKILL.md`；目录技能不改原文件。
- 未绑定的本机技能不进入运行时；绑定后 `load_skill` 可用。
- `install_skill` 默认关闭；开启后只接受预置 slug，审批前不绑定。
- URL 安装：非白名单域名/非 https/非 SKILL.md/带脚本声明全部拒绝。
- native 模式下外部技能不进入 system prompt。

#### M6 知识库

交付：

- `knowledge_bases`、`documents`、`document_chunks`、`agent_kb_bindings`。
- 上传/解析/分块/Embedding/索引/重建；混合检索；独立试检索；`search_knowledge_base` 工具；预检索注入与 footer。
- 前端 `Knowledge` 页、Agent 知识库 Tab、对话页“未绑定知识库”提示。

验收：

- 上传 MD/PDF/DOCX 后状态最终 `ready`，`chunk_count > 0`。
- 绑定后 veadk 路径能调用工具并命中；native 路径能注入片段并在回复末尾标注来源。
- 未命中时回复末尾有“知识库未命中”，消息详情有最高相关度与阈值。
- 显式 Embedding 配置失败时文档 `failed`，不静默换供应商。
- 修改 Embedding 配置后，未重建的旧分块仍按文档记录检索；重建后切换。

#### M7 长期记忆

交付：

- `memory_configs`、`memory_entries`；`memory.py` 注入与自动写入；记忆路由；前端记忆 Tab。
- 自动写入失败不影响回复。

验收：

- 用户说“我是 XX 部门的 YY”，下一轮能注入该记忆。
- user/session 作用域隔离正确；清理某作用域不影响其他作用域。
- 重复事实不会无限追加。
- `write_strategy=manual` 时不自动写。

#### M8 飞书

交付：

- `feishu_bots`；机器人 CRUD/绑定/连接；长连接与 Webhook；消息接入、附件、会话映射、回复。
- 前端飞书页面与 Agent 飞书 Tab。

验收：

- 单聊首次消息创建会话，后续复用；群聊共享会话。
- 文本、文件、图片能进入消息；Agent 回复能发回原聊天。
- 未绑定 Agent 的机器人消息被忽略并记录错误。
- 未安装 `lark-oapi` 时长连接状态为 `unsupported`，Webhook 仍可用。

#### M9 运维与治理

交付：

- 审计、Token 统计、错误统计、总览；日志关联与脱敏；删除/彻底删除；安全边界（Shell/URL/外部技能）。
- 前端 Dashboard、Session 管理、审计页。

验收：

- 关键操作都有审计；Token/错误按 day/agent/model 聚合。
- 彻底删除后无残留消息/轨迹/记忆/附件/workspace。
- `SHELL_ENABLED=false` 默认不注册 `run_shell`；`readonly` 拒绝危险命令与路径逃逸；`full` 启动告警。

#### M10 前端完善与私有化交付

交付：

- 所有页面联调；SSE 重连/轮询回退徽标；删除确认；表单校验；空状态；错误提示。
- `npm run build`；后端托管 `dist`；Docker 镜像；部署文档；测试补齐。

验收：

- 单端口可访问完整应用；刷新任意前端路由不 404。
- 断网/后端重启时前端能降级轮询并恢复。
- `docker compose up -d --build` 后健康检查通过，数据落在 `./data`。
- `pytest` 全绿；`npm run build` 通过。

### 7.3 建议的数据库演进策略

当前是 `create_all` + `_ensure_column` 的轻量迁移：

- 新增表：直接加模型，`create_all` 会创建。
- 新增列：`create_all` **不会**修改已存在的表，必须在 `init_db()` 里加 `_ensure_column(table, column, ddl)`，并在新库上验证 DDL 与 ORM 一致。
- 修改/删除列：当前没有自动处理，需要手写迁移或重建表。

如果项目要继续长期演进，建议在 M9/M10 引入 Alembic：

1. 以当前 `Base.metadata` 生成初始 revision；
2. 后续 schema 变更走 `alembic revision --autogenerate`；
3. 保留启动时的数据修正逻辑（如阈值迁移），但移出 `create_all`。

---

## 8. 部署运行方式

### 8.1 本地开发

后端：

```bash
cd backend
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
# 修改 JWT_SECRET / ENCRYPTION_KEY / ADMIN_PASSWORD
uvicorn app.main:app --reload --port 8000
```

- API 文档：`http://127.0.0.1:8000/docs`
- 健康检查：`http://127.0.0.1:8000/health`
- 首次启动自动建表并创建管理员：`admin / admin123`（由 `ADMIN_USERNAME` / `ADMIN_PASSWORD` 控制）。
- 默认数据目录：`backend/data/`（SQLite、上传、workspace、skills、logs）。

前端：

```bash
cd frontend
npm install
npm run dev
```

访问 `http://127.0.0.1:5173`，Vite 将 `/api` 与 `/uploads` 代理到 8000。

### 8.2 一体化运行（单端口）

```bash
cd frontend && npm run build
cd ../backend && uvicorn app.main:app --host 0.0.0.0 --port 8000
```

后端检测到 `frontend/dist/index.html` 与 `frontend/dist/assets` 后会托管静态资源；SPA 兜底路由排除 `api/`、`uploads/`、`docs`、`openapi.json`。

### 8.3 Docker / Docker Compose

```bash
cp backend/.env.example .env
# 修改 JWT_SECRET / ENCRYPTION_KEY / ADMIN_PASSWORD
docker compose up -d --build
```

- `Dockerfile` 多阶段：`node:20-alpine` 构建前端 → `python:3.11-slim` 运行后端，复制 `frontend/dist`。
- 默认环境：`DATABASE_URL=sqlite:////data/platform.db`、`UPLOAD_DIR=/data/uploads`、`LOG_DIR=/data/logs`。
- 卷：`./data:/data`。
- 端口：`8000`。
- 健康检查：`curl -fsS http://127.0.0.1:8000/health`。
- CMD：`uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1 --app-dir backend`。

> **必须单 worker**：SSE 事件总线、`RunManager` 线程、飞书长连接都是进程内组件；多 worker 会导致 SSE 漏事件、同一会话可能被不同进程同时执行、飞书重复回复。

### 8.4 PostgreSQL

在 `.env` 设置：

```bash
DATABASE_URL=postgresql+psycopg2://agent:strong-password@postgres:5432/agent_platform
```

`docker-compose.yml` 增加 `postgres` 服务并让 `app` 依赖其健康检查（示例见 `docs/DEPLOYMENT.md`）。首次启动 `create_all` 建表；正式环境建议引入 Alembic。

### 8.5 裸机 systemd + Nginx

```ini
[Unit]
Description=Agent Enterprise Platform
After=network.target

[Service]
Type=simple
User=agent
WorkingDirectory=/opt/agent-ent/backend
EnvironmentFile=/opt/agent-ent/backend/.env
ExecStart=/opt/agent-ent/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
Restart=always
RestartSec=3

[Install]
WantedBy=multi-user.target
```

Nginx 关键配置：

```nginx
client_max_body_size 50m;

location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_read_timeout 300s;
}
```

SSE 需要关闭代理缓冲（后端已返回 `X-Accel-Buffering: no`），并保证 `proxy_read_timeout` 大于心跳间隔。

### 8.6 配置项分组

完整样例见 `backend/.env.example`。按用途分组：

| 分组 | 关键项 | 说明 |
|------|--------|------|
| 基础 | `DEBUG`、`API_PREFIX` | 默认 `/api/v1` |
| 数据库 | `DATABASE_URL` | SQLite 或 PostgreSQL |
| 鉴权 | `JWT_SECRET`、`JWT_EXPIRE_MINUTES`、`ADMIN_USERNAME/PASSWORD/DISPLAY_NAME` | 生产必须替换密钥与默认密码 |
| 加密 | `ENCRYPTION_KEY` | 变更后旧密文不可解密 |
| 运行时 | `RUNTIME_ENGINE`、`REQUEST_TIMEOUT_SECONDS`、`MAX_CONTEXT_MESSAGES` | 默认 `veadk` |
| 文件 | `MAX_UPLOAD_MB`、`CHUNK_SIZE`、`CHUNK_OVERLAP` | 知识库分块 |
| 模型地址 | `ARK_BASE_URL`、`OPENAI_BASE_URL`、`DEFAULT_EMBEDDING_MODEL` | 可指向私有网关 |
| 日志 | `LOG_TO_FILE`、`LOG_CONSOLE`、`LOG_DIR`、`LOG_FILE`、`LOG_LEVEL`、`LOG_MAX_MB`、`LOG_BACKUP_COUNT` | 轮转与保留 |
| Skill | `SKILLS_DIR`、`SKILL_INSTALL_ENABLED`、`SKILL_URL_*` | URL 白名单默认空=禁用 |
| 外部 Skill | `EXTERNAL_SKILLS_ENABLED`、`EXTERNAL_SKILL_DIRS`、`SKILL_LIBRARY_DIRS`、`EXTERNAL_SKILL_MAX_*` | 本机扫描与限制 |
| SkillHub | `SKILLHUB_INSTALL_ENABLED`、`SKILLHUB_COMMAND`、`SKILLHUB_INSTALL_DIRS`、`SKILLHUB_INSTALL_AGENTS`、`SKILLHUB_INSTALL_TIMEOUT_SECONDS` | 聊天内安装 |
| 内置工具 | `VEADK_BUILTIN_TOOLS_ENABLED`、`VEADK_BUILTIN_TOOLS`、`TOOL_HTTP_ALLOWLIST` | 默认 5 个无需云凭证的工具 |
| Shell | `SHELL_ENABLED`、`SHELL_MODE`、`SHELL_TIMEOUT_SECONDS`、`SHELL_MAX_TIMEOUT_SECONDS`、`SHELL_MAX_OUTPUT_BYTES` | 默认关闭，非沙箱 |
| SSE | `SSE_ENABLED`、`SSE_HEARTBEAT_SECONDS`、`SSE_QUEUE_SIZE`、`SSE_RETRY_MS`、`SSE_SNAPSHOT_MESSAGE_LIMIT` | 仅单 worker |
| 飞书 | `FEISHU_LONG_CONNECTION_ENABLED`、`FEISHU_WS_RECONNECT_INTERVAL` | 长连接开关 |
| 记忆 | `MEMORY_RETRIEVAL_LIMIT`、`MEMORY_AUTO_WRITE` | 注入条数与自动写入 |

### 8.7 数据目录与备份

| 路径 | 内容 | 是否必须备份 |
|------|------|--------------|
| `data/platform.db` | SQLite 数据库 | 是 |
| `data/uploads/` | 对话附件、知识库文档、飞书附件 | 是 |
| `data/workspaces/` | 工具工作目录、附件副本 | 可重建（附件会重新同步），但建议保留 |
| `data/skills/` | 受管 Skill 目录 | 可重建（平台 Skill 来自数据库；URL 技能正文存在数据库） |
| `data/logs/` | 日志 | 按需归档 |

SQLite 在线备份：

```bash
sqlite3 data/platform.db ".backup 'backup.db'"
```

升级流程：

```bash
git pull
cd frontend && npm ci && npm run build
cd ../backend && .venv/bin/pip install -r requirements.txt
systemctl restart agent-enterprise
```

升级后残留 `running` 会话会自动标记为 `interrupted`，用户可在界面续跑。

---

## 9. 测试策略

### 9.1 当前测试结构

`backend/tests/` 下有 19 个 `test_*.py` 模块 + `conftest.py`，共约 123 个 `test_` 函数（README 中的“47 项”是早期统计，已过期）。测试框架是 `pytest` + FastAPI `TestClient`，默认不访问真实模型。

| 测试文件 | 覆盖点 |
|----------|--------|
| `test_auth.py` | 登录、错误密码、JWT、登出黑名单、未认证 |
| `test_agents.py` | Agent CRUD、状态流转、复制、软删除/恢复、删除约束 |
| `test_skill_presets.py` | 预置技能初始化、审批安装、绑定 |
| `test_skills.py` | Skill CRUD、绑定/启停/升级、受管目录 |
| `test_external_skills.py` | 本机目录扫描、名称校验、软链接/大小限制 |
| `test_skill_url.py` | URL 白名单、https、路径、内容校验、脚本声明拒绝 |
| `test_knowledge.py` | 上传、解析、索引、检索、绑定、重建 |
| `test_embedding_config.py` | Embedding 优先级、显式配置失败、文档记录 |
| `test_memory_metrics.py` | 三级记忆、自动写入、指标聚合 |
| `test_sessions.py` | 会话创建、消息、中断/续跑/关闭、轨迹 |
| `test_session_delete.py` | 物理删除与关联清理、执行中拒绝 |
| `test_session_events.py` | 事件总线、快照、删除事件 |
| `test_streaming.py` | native 流式增量、思考内容分离、中断 |
| `test_tool_events.py` | `ToolCallRecorder`、事件结构、collector 合并 |
| `test_shell_tool.py` | readonly 白名单、路径逃逸、元字符、超时/截断 |
| `test_veadk_builtin_tools.py` | 内置工具名单、`document_parse` workspace 限制 |
| `test_feishu.py` | 机器人 CRUD、绑定、消息映射、Webhook |
| `test_model_provider_test.py` | 连接测试、Embedding 测试、状态 |
| `test_logging.py` | 日志上下文、轮转、脱敏、请求 ID |
| `conftest.py` | 临时目录、测试 DB、`fake` 运行时、登录头、`ready_agent()` |

### 9.2 测试夹具

`conftest.py` 在**导入应用之前**设置环境变量：

```python
os.environ.update({
    "DATABASE_URL": f"sqlite:///{_TMP / 'test.db'}",
    "UPLOAD_DIR": str(_TMP / "uploads"),
    "WORKSPACES_DIR": str(_TMP / "workspaces"),
    "SKILLS_DIR": str(_TMP / "skills"),
    "SKILL_INSTALL_ENABLED": "true",
    "RUNTIME_ENGINE": "fake",
    "JWT_SECRET": "test-secret-...",
    "ENCRYPTION_KEY": "test-encryption-key",
    "ADMIN_USERNAME": "admin",
    "ADMIN_PASSWORD": "admin123",
    "FEISHU_LONG_CONNECTION_ENABLED": "false",
    "MEMORY_AUTO_WRITE": "true",
    "LOG_DIR": str(_TMP / "logs"),
    ...
})
```

注意：`config.settings` 是模块级单例，**必须在 import `app.main` 之前设置环境变量**，否则会读到真实的 `.env`。

夹具：

- `client`：session 级 `TestClient(app)`，触发 lifespan（建表、seed、恢复会话）。
- `headers`：管理员登录后的 Bearer 头。
- `db`：函数级 `SessionLocal()`，用于直接查库断言。
- 辅助函数：`create_agent`、`create_provider`、`bind_model`、`ready_agent`（创建 → 供应商 → 绑定 → 启用）。

### 9.3 分层测试建议

| 层 | 做法 | 示例 |
|----|------|------|
| 纯函数/单元 | 不启动 FastAPI，直接调用 service | `ToolCallRecorder`、`_merge_tool_calls`、`chunk_text`、`local_embed`、`_lexical_terms` |
| API 集成 | `TestClient` + `fake` 运行时 + 临时 DB | 登录、CRUD、绑定、会话流程 |
| 流式 | monkeypatch `llm.httpx.Client` 返回假流 | `test_streaming.py` 的 `_FakeStream` |
| 安全边界 | 构造恶意输入断言拒绝 | Shell 元字符/路径逃逸、Skill URL 非白名单、软链接逃逸 |
| 前端 | `npm run build`（`tsc -b` + vite） | 类型错误阻断构建 |
| 手工 E2E | 启动服务，浏览器操作 | 尚未自动化；可后续引入 Playwright |

### 9.4 如何新增一个后端测试

以“知识库绑定阈值校验”为例：

```python
from tests.conftest import ready_agent


def test_kb_binding_threshold_is_persisted(client, headers, db):
    agent, _ = ready_agent(client, headers, name="阈值测试")

    kb = client.post(
        "/api/v1/knowledge-bases",
        headers=headers,
        json={"name": "KB", "description": ""},
    ).json()["data"]

    response = client.post(
        f"/api/v1/agents/{agent['id']}/knowledge-bases",
        headers=headers,
        json={"kb_id": kb["id"], "top_k": 5, "similarity_threshold": 0.25},
    )
    assert response.status_code == 200

    detail = client.get(
        f"/api/v1/agents/{agent['id']}", headers=headers
    ).json()["data"]
    binding = detail["knowledge_bases"][0]
    assert binding["top_k"] == 5
    assert binding["similarity_threshold"] == 0.25
```

原则：

- 不依赖真实模型；需要流式时 monkeypatch HTTP 客户端。
- 用临时目录，不写仓库 `data/`。
- 断言“数据库状态 + API 响应 + 事件”三者一致。
- 涉及后台线程时，用轮询等待状态（现有测试里有 `time.sleep` / 轮询模式），避免固定 sleep 过长。

### 9.5 当前测试缺口

- 没有浏览器级 E2E（登录 → 对话 → 工具卡片渲染）。
- 没有真实 veadk + 真实模型的集成测试（CI 不装 veadk 依赖时只测 native/fake）。
- 没有多 worker / 多实例场景测试（当前架构明确不支持）。
- 没有性能/压力测试（大量分块检索、长会话）。
- 飞书只测了消息映射与 Webhook 逻辑，没有测真实长连接。

---

## 10. 已知坑与设计取舍

### 10.1 已知坑（按症状索引）

#### 坑 1：多 worker 下 SSE 只收到部分事件

- 症状：部分增量/最终消息丢失；同一会话偶发“状态一直 running”。
- 原因：`SessionEventBus` 是进程内字典，`RunManager` 线程也在进程内；多 worker 各自独立。
- 规避：`--workers 1`；Dockerfile 已固定。要横向扩展必须把事件总线换成 Redis pub/sub、把运行队列换成共享队列/独立执行服务。
- 相关：`backend/app/services/session_events.py:1-6`、`Dockerfile:39`。

#### 坑 2：删除会话后仍有孤立消息/轨迹

- 症状：数据库中 `messages` / `execution_traces` / `memory_entries` 残留；知识库/指标统计异常。
- 原因：SQLite 默认不启用 `PRAGMA foreign_keys`，`ondelete=CASCADE` 不生效；`execution_traces` 和 `memory_entries` 本身没有 FK。
- 规避：删除会话必须显式 `delete(Message/ExecutionTrace/MemoryEntry/SkillInstallRequest/ChatSession)`；删除 Agent 的 purge 同理。相关实现见 `backend/app/routers/sessions.py:401-477`、`backend/app/routers/agents.py:203-316`。
- 若要依赖级联，可在 SQLite 连接上开启 `PRAGMA foreign_keys=ON`，但仍需处理无 FK 的表。

#### 坑 3：新增数据库列后老库启动报错

- 症状：`no such column: model_providers.embedding_models`。
- 原因：`Base.metadata.create_all()` 不会修改已存在的表。
- 规避：在 `init_db()` 中调用 `_ensure_column()`；新库与老库都要测。见 `backend/app/database.py:47-67`。
- 长期方案：引入 Alembic。

#### 坑 4：veadk Agent 名称含中文导致静默失败/降级

- 症状：`veadk` 模式报错或 `auto` 模式总是降级 native。
- 原因：ADK 要求节点名是合法 Python identifier；中文 `name` 校验失败。
- 规避：`VeadkAgent(name=f"agent_{agent.id[:8]}")`，展示名放 `description`。见 `backend/app/services/runtime.py:568-575`。

#### 坑 5：`Runner.run_async` 报“session 不存在”

- 原因：`Runner.run_async` 不像 `Runner.run` 那样自动创建 ADK 会话。
- 规避：先 `runner.short_term_memory.create_session(app_name, user_id, session_id=f"platform-{session_id}")`。见 `runtime.py:617-624`。
- 注意：平台侧历史是拼进 prompt 的，ADK 会话只承担当前轮上下文，不依赖它保存长期历史。

#### 坑 6：回答被重复追加（partial + final 事件）

- 症状：同一段文本出现两遍，或最后多出一截。
- 原因：ADK 同时发 partial 增量事件和完整事件，完整事件包含整轮文本。
- 规避：partial 累积；完整事件用 `text.startswith(streamed)` 校准，只推送 `text[len(streamed):]`；若没有 partial 才整段推送。见 `runtime.py:657-670`。

#### 坑 7：思考过程重复或混入回答

- 原因：ADK 完整思考事件会重复整段 thought；部分网关把 reasoning 放在 delta 的不同字段。
- 规避：thought 单独累积，完整事件只补尾部；native 同时识别 `reasoning_content` 与 `reasoning`；`content` 永远不拼 reasoning。见 `runtime.py:644-656`、`llm.py:154-160`。

#### 坑 8：在工具回调里操作数据库导致 `This session is bound to a different thread`

- 原因：ADK 的 before/after/error 回调可能在线程池执行，SQLAlchemy Session 不是线程安全的。
- 规避：回调只调用 `ToolCallRecorder`（内部加锁）并通过 `session_events` 发事件；不碰 `RunManager._run` 的 DB Session。见 `runtime.py:120-221`、`runtime.py:1227-1236`。

#### 坑 9：工具回调没有 `function_call_id`

- 症状：工具调用一直 running，或结束后无法匹配。
- 规避：`_finish()` 在 id 缺失时按工具名回退到最近一次 running 调用。见 `runtime.py:180-196`。

#### 坑 10：前端 `EventSource` 无法带 Token

- 症状：SSE 连接 401。
- 规避：使用 `fetch` + `ReadableStream` 手写 SSE 解析；`consumeEventStream()` 带 `Authorization`。见 `frontend/src/api/stream.ts`。
- 代价：需要自己处理重连、心跳、解析；项目已在 `useSessionStream` 中实现。

#### 坑 11：草稿与最终消息重复展示

- 症状：一条回答出现两个气泡，或工具卡片出现两份。
- 规避：
  - 草稿 ID 全程稳定；最终 `message` 事件按 ID 覆盖；
  - 最终消息带持久化 `tool_calls` 时，前端删除该消息的 `liveToolCalls`；
  - timeline 中工具按 id 去重，只插入一次。见 `Chat.tsx:166-190`、`MessageBubble.tsx:100-139`。

#### 坑 12：知识库“已绑定但永远不命中”

- 原因：
  - 旧默认阈值 `0.7` 过严；
  - 本地哈希向量对短中文查询区分度低；
  - 文档未就绪；
  - 只在下拉框选择但没点“绑定”。
- 规避：
  - 默认阈值 `0.1`；启动时把历史 `0.7` 迁移为 `0.1`（`database.py:69-84`）；
  - 混合关键词召回（中文二元组/英文词/编号/IP）；
  - 对话页显示“未绑定知识库”；消息详情显示最高相关度与阈值；
  - 文档状态必须 `ready`。

#### 坑 13：修改 Embedding 配置后旧文档检索异常

- 原因：分块向量是旧模型生成的，查询向量用新模型，维度/语义不一致。
- 规避：修改配置后点击「重建索引」；未重建的文档仍按自身记录的 `embedding_backend/model` 检索，诊断中会展示混合 backend。见 `rag.py:148-231`、`rag.py:480-559`。

#### 坑 14：显式 Embedding 配置失败却悄悄用了本地向量

- 设计上**不允许**：`resolve_embedding_target()` 显式配置（`kb_*`）失败会抛 `EmbeddingConfigError`，文档 `failed` 并记录原因；只有全局默认路径失败才回退本地哈希并写 `embedding_error`。见 `rag.py:234-271`。
- 如果你要改这种行为，务必保留可见的失败原因，避免“看起来能用但效果很差”。

#### 坑 15：附件在对话中“文件不存在”

- 原因：上传目录是 `data/uploads/`，但 `document_parse` / `run_shell` 只允许 `data/workspaces/<agent_id>/`。
- 规避：运行前 `attachments.materialize_session_attachments()` 复制到 workspace/attachments，并在提示词中给出相对路径。见 `attachments.py`、`runtime.py:835-852`。
- 注意：文件名大小一致视为已同步；如果同名文件内容变了但大小相同，不会重新复制（上传文件名带随机前缀，正常不会发生）。

#### 坑 16：Shell 被当成沙箱

- `SHELL_MODE=readonly` 只是命令白名单 + 路径/元字符限制，不是安全沙箱；`full` 直通 `bash -c`，继承宿主机环境（含 API Key/AK/SK），可读写任意文件。
- 默认 `SHELL_ENABLED=false`；启动时对 `full` 有明确告警。见 `shell_tool.py:1-7`、`main.py:47-58`。
- 不要把 `full` 用于多租户或不可信模型。

#### 坑 17：外部 Skill 内容进入 system prompt

- 设计上**不会**：`build_instruction()` 对 `source` 以 `dir:` / `url:` 开头的技能只列名称；正文只在 `load_skill` 工具结果中出现。native 无法加载外部技能。
- 但外部技能仍可能包含提示注入，诱导模型调用已有工具；审批前必须人工审阅。见 `runtime.py:286-311`。

#### 坑 18：URL 技能安装失败原因不直观

- 常见原因：域名为空（默认禁用）、非 https、非 443、带 query/fragment、路径不是 `SKILL.md`、内容非 UTF-8、frontmatter 缺 name/description、声明了 scripts。
- 逐项检查 `skill_url.validate_skill_url()` 与 `fetch_skill_md()` 的报错。

#### 坑 19：飞书长连接状态 `unsupported`

- 原因：未安装 `lark-oapi`。
- 规避：`pip install -r requirements-optional.txt`，或把机器人改为 Webhook 模式并用公网回调地址。

#### 坑 20：飞书会话不回复

- 检查：
  - 机器人是否绑定 Agent；
  - 会话是否 `closed`（关闭后忽略新消息）；
  - `session.source` 是否为 `feishu`、`external_chat_id` 是否为空；
  - 运行是否报错（错误消息也会尝试发送友好提示）。
- 相关：`feishu.py:122-129`、`runtime.py:1444-1460`。

#### 坑 21：进程重启后会话一直 running

- 原因：线程随进程退出，数据库中状态未回写。
- 规避：启动时 `recover_stale_sessions()` 把 `running` 改为 `interrupted`。见 `runtime.py:1466-1478`。

#### 坑 22：并发发送导致状态错乱

- 发送接口在 `session.status == running` 或 `run_manager.is_running()` 时返回 409；`RunManager.start()` 返回 `False` 时也不能把状态改回 idle（说明确有运行）。见 `sessions.py:278-310`。
- `RunManager.finish()` 只释放当前线程的记录，避免旧线程清掉新运行的槽位。

#### 坑 23：配置修改后不生效

- `settings` 是 `@lru_cache` 单例，进程启动时读取；修改 `.env` 后必须重启。
- `ENCRYPTION_KEY` 变更后旧密文无法解密，需要重新录入模型 Key / 飞书 Secret。

#### 坑 24：日志重复或缺失

- 访问日志由 `RequestContextMiddleware` 统一记录；`uvicorn.access` 为避免双写只保留 WARNING。
- 多 worker 共用文件时靠 `flock` 与 inode 校验；如果网络文件系统不支持 `flock`，可能失效。
- 日志不记录请求体、提示词、文档正文；排查时用 `req/session/run/kb/doc` 关联。

#### 坑 25：前端刷新子路由 404

- 后端只在检测到 `frontend/dist/index.html` 与 `assets/` 时挂载 SPA 兜底；开发模式由 Vite 处理。
- 反向代理需要把未知路径转发到后端，而不是直接返回 404。

#### 坑 26：构建产物路径

- `frontend/dist` 必须位于仓库根下的 `frontend/dist`；Dockerfile 会复制过去。
- 后端用 `BASE_DIR.parent / "frontend" / "dist"` 定位，移动目录会失效。

#### 坑 27：README 与代码统计不一致

- README 写“pytest 集成测试（47 项）”，当前实际是 19 个测试模块、约 123 个 `test_` 函数；以代码为准。
- 新增功能后同步更新 README 的能力表与配置表，避免文档漂移。

#### 坑 28：删除知识库后留下孤立 Agent 绑定

- 症状：Agent 详情接口 500（`kb_binding_obj.knowledge_base` 为 `None`，序列化时访问 `kb.name`）；或前端显示已不存在的知识库。
- 原因：`DELETE /knowledge-bases/{kb_id}` 只删除 chunk、KnowledgeBase（ORM 级联 Document）和文件，没有检查/删除 `agent_kb_bindings`；SQLite 默认不启用外键，`ondelete=CASCADE` 不生效。
- 规避：删除知识库前先在 Agent 知识库 Tab 解绑；或修改 `delete_kb()`，显式 `delete(AgentKBBinding).where(AgentKBBinding.kb_id == kb_id)`，并在删除前返回绑定数提示。
- 相关：`backend/app/routers/knowledge_bases.py:322-341`、`backend/app/routers/agents.py:74-80`。

### 10.2 设计取舍

| 决策 | 选择 | 放弃了什么 | 何时需要改 |
|------|------|------------|------------|
| 执行模型 | 每会话一个后台线程（`RunManager`） | 无法跨进程调度、无法公平排队、进程退出即中断 | 多实例/多 worker、需要任务队列与重试时，换 Celery/RQ/自建队列 |
| 实时事件 | 进程内事件总线 + SSE | 多 worker 不可用、无持久化事件日志 | 横向扩展时换 Redis pub/sub 或 DB outbox |
| 实时协议 | SSE（单向） | 不能客户端推送、不能复用 WebSocket 双向通道 | 需要打断生成以外的双向交互时再评估 WebSocket |
| 会话历史 | 平台拼文本历史 + 当前轮 prompt | 不能利用 ADK 的会话持久化/裁剪 | 需要长对话自动摘要、跨轮工具状态时，接 ADK SessionService |
| 运行时默认 | `veadk` 失败即报错 | 可用性降低（依赖重、异常多） | 私有化环境不稳定时可显式 `auto`，但需接受“能力退化” |
| 知识库检索 | JSON 向量 + 内存余弦 + 关键词混合 | 无 ANN、大数据量性能差 | 文档/分块上万时换 pgvector/Milvus + BM25 |
| 本地向量 | 哈希向量兜底 | 语义效果弱 | 无 Embedding 服务时保证可离线；有服务时应配置 API Embedding |
| Skill 形态 | 说明型技能（无脚本执行） | 不能真正运行技能代码 | 需要代码执行时，另建沙箱执行服务，不要把 bash 暴露给 Skill |
| 外部 Skill | 不进入 system prompt、只按需 `load_skill` | native 模式不可用 | 安全优先；native 用户需要自行把技能说明复制到角色文件 |
| Shell | readonly 白名单 / full 直通，非沙箱 | 不能安全多租户 | 需要多租户时上容器/gVisor/Firecracker 沙箱 |
| Agent 删除 | 软删除 + 可选 purge | 软删除会保留配置与关联数据 | 合规要求“立即彻底删除”时直接 purge |
| Session 删除 | 物理删除 | 无法恢复 | 对话内容没有配置价值，且保留会污染统计与快照 |
| 数据库迁移 | `create_all` + 补列 | 无版本管理、无法回滚 | 多人长期开发/生产升级时上 Alembic |
| 记忆写入 | LLM 抽取 + 规则兜底 | 抽取有额外模型调用成本与延迟 | 可在 `auto_write` 中改为纯规则，或异步队列 |
| 凭据存储 | AES-GCM，密钥来自环境变量 | 密钥轮换困难 | 需要 KMS/Vault 时替换 `crypto.py` |
| 前端状态 | 局部 state + Context | 无全局缓存/请求去重 | 页面复杂度上升时可引入 TanStack Query |
| 前端形态 | 桌面端管理台 | 移动端体验差 | 需要移动端时单独设计，不要硬套 |

### 10.3 安全清单（上线前）

- [ ] `JWT_SECRET`、`ENCRYPTION_KEY`、`ADMIN_PASSWORD` 已替换为随机强值。
- [ ] 服务仅通过 HTTPS 暴露；8000 端口不直接对公网开放。
- [ ] `CORS allow_origins=["*"]` 按部署环境收紧（当前默认全开、`allow_credentials=False`）。
- [ ] 飞书 Webhook 通过网关限制来源，或补充签名校验。
- [ ] `SHELL_ENABLED=false`，除非明确需要且已隔离宿主机。
- [ ] `SKILL_URL_ALLOWED_DOMAINS` 仅在需要时配置，且审批前人工审阅技能正文。
- [ ] 外部技能来源可信；`SKILLHUB_INSTALL_ENABLED` 按需关闭。
- [ ] `TOOL_HTTP_ALLOWLIST` 收紧 `http_request` 目标域名，降低提示注入外发风险。
- [ ] 数据库与 `data/uploads` 有定时备份与恢复演练。
- [ ] 定期检查审计日志、错误统计与 Token 用量异常。

---

## 11. 附录：二次开发入口清单

### 11.1 常见改动落点

| 想做什么 | 改哪里 |
|----------|--------|
| 新增一个业务配置项 | `backend/app/config.py` + `.env.example` + README 配置表 |
| 新增一张表 | `backend/app/models.py` + `database.init_db()`（新库自动建；老库补列/迁移）+ `serializers.py` |
| 新增一个 API | `backend/app/routers/` 新文件或现有路由 + `main.py` 注册 + `schemas.py` + 前端 `api/client.ts` 调用 |
| 新增一个工具给模型 | 新建 `services/xxx_tool.py`，返回闭包函数（带类型注解与 docstring），在 `runtime.generate_reply()` 的 tools 列表注册；用 collector 记录可观测字段 |
| 新增运行时引擎 | 在 `runtime.generate_reply()` 加分支，返回统一 `RunOutput`；不要改路由/消息模型 |
| 改系统提示拼装 | `runtime.build_instruction()`；注意 native 与 tool 两种 skill/kb 模式 |
| 改知识库打分 | `rag._score_chunk()`、`_lexical_terms()`、`_term_weights()`；同步更新诊断与测试 |
| 改 SSE 事件 | `session_events.build_*_event()` + `sessions.stream_session_events()` + 前端 `useSessionStream` + `Chat.tsx` |
| 改对话页渲染 | `frontend/src/components/MessageBubble.tsx`、`ToolCallList.tsx` |
| 改前端导航 | `frontend/src/components/Layout.tsx` + `App.tsx` |
| 改部署 | `Dockerfile`、`docker-compose.yml`、`docs/DEPLOYMENT.md` |

### 11.2 关键文件速查

| 关注点 | 文件 |
|--------|------|
| 全部数据模型 | `backend/app/models.py` |
| 请求模型 | `backend/app/schemas.py` |
| 响应序列化 | `backend/app/serializers.py` |
| 运行时核心 | `backend/app/services/runtime.py` |
| 模型调用 | `backend/app/services/llm.py` |
| SSE 事件 | `backend/app/services/session_events.py` |
| 知识库 | `backend/app/services/rag.py`、`knowledge_tool.py` |
| 记忆 | `backend/app/services/memory.py` |
| 附件 | `backend/app/services/attachments.py` |
| Skill | `backend/app/services/skill_files.py`、`skill_presets.py`、`skill_install.py`、`skill_url.py`、`external_skills.py` |
| Shell | `backend/app/services/shell_tool.py` |
| 飞书 | `backend/app/services/feishu.py` |
| 日志 | `backend/app/logging_setup.py`、`middleware.py` |
| 前端 SSE | `frontend/src/api/stream.ts`、`hooks/useSessionStream.ts` |
| 对话页 | `frontend/src/pages/Chat.tsx`、`components/MessageBubble.tsx`、`components/ToolCallList.tsx` |
| 类型定义 | `frontend/src/types.ts` |

### 11.3 新增工具的最小模板

```python
"""示例工具：查询当前 Agent 的 workspace 信息。"""
from __future__ import annotations

import time
from datetime import UTC, datetime
from collections.abc import Callable

from app.services.shell_tool import agent_workspace


def build_workspace_tools(
    agent_id: str,
    collector: list[dict],
) -> list[Callable[..., dict]]:
    def workspace_info() -> dict:
        """Return the current agent workspace path and whether it exists.

        Returns:
            dict: path / exists / error.
        """
        started = time.monotonic()
        entry = {
            "name": "workspace_info",
            "arguments": {},
            "status": "success",
            "hits": 0,
            "duration_ms": 0,
            "error": "",
            "sources": [],
            "started_at": datetime.now(UTC).isoformat(),
        }
        collector.append(entry)
        try:
            workspace = agent_workspace(agent_id)
            return {"path": str(workspace), "exists": workspace.is_dir()}
        except Exception as exc:
            entry.update(status="error", error=str(exc)[:300])
            return {"error": str(exc)}
        finally:
            entry["duration_ms"] = int((time.monotonic() - started) * 1000)

    return [workspace_info]
```

然后在 `runtime.generate_reply()` 的 veadk 分支：

```python
tools = [*tools, *build_workspace_tools(agent.id, skill_collector)]
```

注意：

- 工具函数必须有类型注解与 docstring，ADK 会据此生成 schema。
- 不要在工具里直接使用请求级 DB Session；需要查库时用 `SessionLocal()` 并在 `finally` 关闭。
- 所有可失败路径返回 `{"error": ...}`，不要抛未捕获异常给模型。
- 用 collector 记录 `status / duration_ms / error`，最终会合并进 `ExecutionTrace.tool_calls`。

### 11.4 新增页面的最小步骤

1. `frontend/src/pages/Xxx.tsx`：使用 `api.get/post`、`PageHeader`、`Card`、`Spinner`、`EmptyState`。
2. `frontend/src/App.tsx`：在受保护布局下加 `<Route path="/xxx" element={<Xxx />} />`。
3. `frontend/src/components/Layout.tsx`：在对应分组加导航项与 `lucide-react` 图标。
4. `frontend/src/types.ts`：补响应类型。
5. `npm run build` 校验类型。

### 11.5 文档维护约定

- 能力/配置/接口变更时，同步更新 `README.md` 与本文档对应章节。
- README 是“用户视角的功能与配置说明”，本文档是“实现视角的开发指南”；两者冲突时以代码为准，并修文档。
- 新增“已知坑”时，按“症状 / 原因 / 规避 / 代码位置”四段式补充，便于后来者检索。

---

_文档结束。若用于指导其他 Agent 开发，建议把第 7 章的里程碑作为任务拆解模板，把第 10 章的坑作为代码评审检查项。_

