# agent-ent 企业级 Agent 管理平台

agent-ent 是面向小团队私有化部署的单租户 Agent 管理平台，统一纳管 Agent 角色文件、模型、Skill、知识库、长期记忆、飞书机器人、会话、执行轨迹与审计数据。

## 架构

- **平台层**：FastAPI + SQLAlchemy 2.0 + Pydantic，默认 SQLite，可通过 `AGENT_ENT_DATABASE_URL` 切换 PostgreSQL。
- **前端**：React 18 + TypeScript 5 + Vite 5 + Tailwind CSS 3，采用 240px 深色侧栏、浅灰主区与 Indigo 品牌色的 B 端管理台视觉。
- **运行时**：唯一推理引擎为 `veadk-python==1.1.28`，`app/runtime.py` 构建 veadk `Agent + Runner`；失败显式返回 `RUNTIME_ERROR`，不做 fake/native/auto 降级。
- **实时通信**：FastAPI `StreamingResponse` SSE，事件类型为 `message`、`message_draft`、`message_final`、`status`、`error`；草稿与最终消息使用同一个 `message_id`，前端替换展示。
- **部署**：Docker Compose 后端单 worker，前端 Nginx 静态托管并反代 `/api/`。

```
backend/
  app/
    models.py       # 20 张业务表 + users 系统表
    schemas.py      # API request/response 契约
    runtime.py      # veadk Agent/Runner 适配器
    routers/        # auth、Agent、模型、Skill、知识库、记忆、飞书、Session、审计
  tests/            # 20 个测试模块，182 个测试函数
frontend/
  src/              # React 管理台、对话页、Session 详情、审计页面
```

## 功能

1. **多 Agent 管理**：创建、编辑、启停、软删除、恢复、复制、purge 物理删除。
2. **角色文件**：`Agent.md`、`USER.md`、`IDENTITY.md`、`SOUL.md`，修改自动版本快照，支持历史回溯。
3. **模型配置**：ARK/OpenAI、AES-256-GCM 凭据加密、掩码返回、按 Agent 绑定参数；LLM 与 Embedding 可独立或组合配置，按已配置能力显示对应测试，删除前检查 Agent 绑定与知识库引用。
4. **Skill 库**：按顺序扫描本机 Skill 目录、全局同名去重、返回每个目录“发现 / 计入”；支持上传 SKILL.md 或 ZIP 包并进入待审批，支持审批通过 / 拒绝与详情查看；外部和上传 Skill 正文不进入 system prompt。
5. **知识库**：PDF/DOCX/TXT/MD/CSV 上传、分块、本地哈希或 API Embedding、混合检索、Top-K/阈值绑定、试检索、重建索引。
6. **长期记忆**：Agent/用户/会话三级作用域，自动或手动写入，按查询相关性注入，可按作用域清理。
7. **飞书机器人**：通过 `lark-oapi 1.9.0 register_app` 官方 OAuth Device Flow 扫码创建应用，`create_only=True`，预置最小机器人基座、单聊/群聊@接收、发送和资源读取权限；真实授权 URL 使用标准 QR 编码，App Secret 加密，1:1 Agent 绑定；Webhook 与长连接共用持久化、推理和发送 helper，每条消息只回复一次；lark 回调在独立线程的新 event loop 中处理，扫码后首次连接按配置延迟启动，避免陈旧事件路由。独立的“用户授权”二维码通过飞书 OAuth Device Flow 自动获取并加密保存用户 Token，绑定 Agent 执行 Shell 时注入 `LARKSUITE_CLI_USER_ACCESS_TOKEN`、`LARKSUITE_CLI_APP_ID` 和 `LARKSUITE_CLI_BRAND=feishu`。
8. **Runtime Tools**：通过 veadk `Agent(tools=[...])` 原生工具循环提供 `run_shell`、`load_skill`、`install_skill`、`search_knowledge`；其中 `search_knowledge` 复用原生 `LoadKnowledgebaseTool`，以只读平台 Backend 适配 SQLAlchemy 检索；已移除旧的预检索 `kb_search` 人工记录。知识库和 Skill 仅限当前 Agent 的启用绑定；URL 安装只进入待审批；Shell 使用独立 Session 工作目录、默认 120 秒超时（可配置 1–120 秒）和输出截断（并非 OS 沙箱），`AGENT_ENT_SHELL_ENABLED` 默认为 `true`，允许执行任意命令；命令继承后端服务 OS 账号权限，设为 `false` 可完全关闭。
9. **对话与 Session**：多会话、上下文隔离、消息历史、SSE、中断/续跑/关闭、附件、执行轨迹；使用持久化随机 `sess_<hex>` 与 `trace_<hex>` 公开 ID，点击新建立即创建，首条消息提交后立即通过 SSE 更新标题；全局 Agent 选择器仅筛选 Session 并决定新建归属，不修改历史会话；独立 Session 列表和详情展示输入/输出/总 Token，支持搜索筛选、统计及确认后删除关联数据；思考过程与工具调用按实际顺序展示，Input/Output 使用上下布局，ToolCall 使用运行内序号。
10. **运维审计**：操作审计、Token 用量、错误统计、请求日志、执行轨迹与工具调用；`/api/audit/conversations` 提供 Agent 对话审计，关联用户/Assistant 消息、Session/Trace/Message ID、Token、运行事件及完整工具输入输出。

## Skill 扫描规则

默认按以下顺序扫描：

1. `~/.agents/skills`
2. `~/.claude/skills`
3. `~/.cursor/skills`
4. `~/.trae/skills`
5. `~/.codex/skills`

扫描接口会返回每个目录的 `discovered` 与 `accepted`。`discovered` 表示该目录内实际发现的 `SKILL.md` 数量；`accepted` 表示去除全局同名重复后计入 Skill 库的数量。同名 Skill 以先扫描到的目录为准。

## 飞书扫码创建说明

官方文档：[一键创建应用（Python）](https://open.feishu.cn/document/mcp_open_tools/scan-to-create-an-app-in-one-click)。平台使用 `register_app` 的后台轮询结果自动保存 App ID/Secret，不需要用户在平台手工填写 Secret。预置权限为 `im:message:send_as_bot`、`im:message.p2p_msg:readonly`、`im:message.group_at_msg:readonly`、`im:message:readonly`，事件为 `im.message.receive_v1`。官方 `addons` 不允许配置事件请求地址、加密 Key 等敏感开发配置，因此 Webhook 模式仍需在开发者后台设置回调地址。

机器人扫码创建只生成 App ID/Secret。需要 `lark-cli --as user` 时，在机器人列表点击“用户授权”，使用飞书 App 扫码或打开官方授权页，确认页面列出的用户权限。后端自动轮询 OAuth Device Flow 并加密保存 `access_token`/`refresh_token`，页面不展示也不接收手工 Token。权限目录来自 [Lark CLI 官方 scopes.json](https://open.feishu.cn/lark-cli/apis/scopes.json)，实际授权范围以飞书确认页为准，部分权限可能需要企业管理员审核。

当前 OAuth 请求使用 Bearer Token，不启用 DPoP。平台记录授权状态、到期时间和飞书返回的审核提示；存在有效 `refresh_token` 时在过期前自动刷新，否则过期后明确提示重新授权。Token 过期不会阻塞与飞书无关的普通 Shell 命令，但 `lark-cli` 命令会返回明确的重新授权错误。

## 本地运行

### 后端

```bash
cd backend
python -m venv .venv
source .venv/bin/activate
pip install uv==0.13.13
uv pip install -r requirements.txt

export AGENT_ENT_ENV=development
export AGENT_ENT_JWT_SECRET=local-only-jwt-secret-32bytes
export AGENT_ENT_ENCRYPTION_KEY=local-only-encryption-key-32bytes
export AGENT_ENT_BOOTSTRAP_ADMIN_PASSWORD=local-admin-password
export AGENT_ENT_BOOTSTRAP_USER_PASSWORD=local-user-password
uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

默认创建：

- 管理员：`admin`
- 普通用户：`user`

密码来自上述环境变量。API 文档：`http://localhost:8000/api/docs`。

### 前端

```bash
cd frontend
npm install
npm run dev
```

访问 `http://localhost:5173`。

### Docker

```bash
cp .env.example .env
# 编辑 .env，替换所有 REPLACE_WITH_* 值
docker compose up --build -d
```

访问 `http://localhost:8080`。后端固定 `--workers 1`，SQLite 挂载在 named volume `agent-ent-data` 中。

## 安全

- 登录使用 JWT；密码使用 PBKDF2-SHA256，迭代 390,000 次。
- 模型 API Key、飞书 App Secret/User Access Token/User Refresh Token/验证 Token/加密 Key 均使用 AES-256-GCM 加密存储。
- 所有管理 API 要求管理员；普通用户仅可访问会话与被分配 Agent。
- CORS 只允许 `AGENT_ENT_CORS_ORIGINS` 白名单。
- `AGENT_ENT_SHELL_ENABLED` 默认为 `true`，Agent 可执行任意 Shell 命令；这不是 OS 沙箱，命令拥有后端服务账号的系统权限。设置为 `false` 后平台拒绝执行 Shell。
- 生产模式启动时检查默认密钥、弱密码和通配 CORS；Shell 默认启用，部署前必须确认服务账号权限与网络隔离满足使用场景。

## 环境变量

| 变量 | 说明 |
| --- | --- |
| `AGENT_ENT_ENV` | `development` / `test` / `production` |
| `AGENT_ENT_DATABASE_URL` | 默认 SQLite，可切换 PostgreSQL |
| `AGENT_ENT_JWT_SECRET` | JWT 签名密钥，生产必须替换 |
| `AGENT_ENT_ENCRYPTION_KEY` | AES-GCM 派生密钥，生产必须替换 |
| `AGENT_ENT_CORS_ORIGINS` | JSON 数组形式的域名白名单 |
| `AGENT_ENT_SHELL_ENABLED` | 默认 `true`，允许全部 Shell 命令；设为 `false` 完全禁用 |
| `AGENT_ENT_BOOTSTRAP_ADMIN_PASSWORD` | 初始管理员密码 |
| `AGENT_ENT_BOOTSTRAP_USER_PASSWORD` | 初始普通用户密码 |
| `AGENT_ENT_SKILL_SCAN_ROOT` | 可选单目录覆盖；设置后优先于多目录配置 |
| `AGENT_ENT_SKILL_SCAN_ROOTS` | JSON 数组形式的有序 Skill 扫描目录，默认 `~/.agents/skills`、`~/.claude/skills`、`~/.cursor/skills`、`~/.trae/skills`、`~/.codex/skills` |
| `AGENT_ENT_SKILLHUB_BASE_URL` | 可选 SkillHub HTTP 服务地址 |
| `AGENT_ENT_FEISHU_WS_START_DELAY_SECONDS` | 扫码创建后首次 WebSocket 启动延迟，默认 30 秒；测试可设为 0 |

## 验证

```bash
cd backend
pytest
python -m compileall app

cd ../frontend
npm run build
```

测试使用 `StubRuntime` 作为 veadk 的协议测试替身；生产运行时没有 fake/native/auto 分支，只有 `VeadkRuntime`。
