# 企业级 Agent 平台（agent-ent）

单租户私有化部署的 Agent 管理平台：统一纳管 Agent 角色文件、模型、Skill、知识库、长期记忆与飞书机器人，
提供管理台、对话界面、SSE 流式输出、执行轨迹与审计。推理运行时优先委托
[veadk-python](https://github.com/volcengine/veadk-python) 的 `Agent` / `Runner`。

## 功能

| 模块 | 能力 |
|------|------|
| 多 Agent 管理 | 创建、编辑、启停、软删除、恢复、复制、彻底删除（purge） |
| 角色文件 | `Agent.md` / `USER.md` / `IDENTITY.md` / `SOUL.md`，版本快照与回溯 |
| 模型配置 | ARK / OpenAI 供应商，AES-256-GCM 加密凭据、掩码、连接测试、Embedding 测试、按 Agent 绑定 |
| Skill | 平台技能、7 个预置技能、本机目录扫描、URL 白名单安装、审批安装、启停/升级 |
| 知识库 | PDF/DOCX/TXT/MD/CSV 上传解析分块、API/本地哈希向量、混合检索、试检索、重建索引 |
| 长期记忆 | agent/user/session 三级作用域、自动/手动写入、相关性注入、按作用域清理 |
| 飞书 | 机器人 CRUD、1:1 绑定、长连接/Webhook、单聊/群聊会话映射、自动回复 |
| 对话与 Session | 多会话、上下文隔离、SSE 流式、中断/续跑/关闭、删除、执行轨迹 |
| 运维 | 审计日志、Token 用量、错误统计、总览、请求日志与脱敏 |

## 快速开始

```bash
# 后端
cd backend
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env   # 修改 JWT_SECRET / ENCRYPTION_KEY / ADMIN_PASSWORD
uvicorn app.main:app --reload --port 8000

# 前端（开发）
cd frontend && npm install && npm run dev   # http://127.0.0.1:5173，/api 与 /uploads 代理到 8000
```

一体化单端口：

```bash
cd frontend && npm run build
cd ../backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

默认管理员 `admin / admin123`（由 `ADMIN_USERNAME` / `ADMIN_PASSWORD` 控制）。

## 运行时模式

`RUNTIME_ENGINE`：

- `veadk`（默认）：强制走 veadk `Agent` + `Runner`，失败直接报错，不降级。
- `auto`：优先 veadk，异常时降级原生 OpenAI 兼容调用。
- `native`：直接调用 ARK / OpenAI `/chat/completions`（流式）。
- `fake`：不调用模型，固定演示回复（仅本地体验与测试）。

> **必须单 worker**：SSE 事件总线、运行线程、飞书长连接均为进程内组件。

## 测试

```bash
cd backend && pytest -q        # 默认 RUNTIME_ENGINE=fake，不访问真实模型
cd frontend && npm run build   # tsc -b + vite build
```

## 部署

详见 [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)；开发指南见 [docs/agent-ent-development-guide.md](docs/agent-ent-development-guide.md)。

```bash
docker compose up -d --build
curl -fsS http://127.0.0.1:8000/health
```

## 安全

- 凭据 AES-256-GCM 加密存储，接口只返回掩码。
- 登录 JWT + 登出黑名单；未认证接口仅登录与飞书 Webhook。
- 上传禁止可执行后缀；URL 技能安装需白名单并审批。
- 上线前请替换 `JWT_SECRET` / `ENCRYPTION_KEY` / `ADMIN_PASSWORD`，并收紧 CORS 与飞书 Webhook 来源。
