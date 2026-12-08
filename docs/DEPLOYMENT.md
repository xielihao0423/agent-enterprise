# 部署文档 — agent-ent 企业级 Agent 平台

## 1. 环境要求

- Python 3.11+
- Node.js 18+（构建前端）
- SQLite（默认）或 PostgreSQL
- 单实例 / 单 worker 部署

## 2. 本地运行

```bash
cd backend
python3.11 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
cp .env.example .env
# 修改 JWT_SECRET / ENCRYPTION_KEY / ADMIN_PASSWORD
uvicorn app.main:app --reload --port 8000
```

- API 文档：`http://127.0.0.1:8000/docs`
- 健康检查：`http://127.0.0.1:8000/health`
- 首次启动自动建表并创建管理员（默认 admin/admin123）。

前端开发：

```bash
cd frontend && npm install && npm run dev   # 5173，代理 /api 与 /uploads 到 8000
```

## 3. 一体化单端口

```bash
cd frontend && npm run build
cd ../backend && uvicorn app.main:app --host 0.0.0.0 --port 8000 --workers 1
```

后端检测到 `frontend/dist/index.html` 后托管静态资源，SPA 路由兜底（排除 `api/`、`uploads/`、`docs`、`openapi.json`）。

## 4. Docker Compose

```bash
cp backend/.env.example backend/.env
# 修改密钥
docker compose up -d --build
curl -fsS http://127.0.0.1:8000/health
```

- 卷：`./data:/data`（DB、上传、workspace、skills）
- 端口：8000
- 固定 `--workers 1`（SSE/运行线程/飞书长连接为进程内组件）

## 5. PostgreSQL

`.env`：

```env
DATABASE_URL=postgresql+psycopg2://agent:password@postgres:5432/agent_platform
```

`pip install psycopg2-binary`，并在 compose 增加 postgres 服务。

## 6. 反向代理（Nginx）

```nginx
client_max_body_size 50m;
location / {
    proxy_pass http://127.0.0.1:8000;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_read_timeout 300s;
    proxy_buffering off;   # SSE
}
```

SSE 依赖 `X-Accel-Buffering: no` 与 `proxy_read_timeout > SSE_HEARTBEAT_SECONDS`。

## 7. 关键配置

| 分组 | 项 | 说明 |
|------|----|------|
| 鉴权 | `JWT_SECRET` `JWT_EXPIRE_MINUTES` `ADMIN_*` | 生产必须替换 |
| 加密 | `ENCRYPTION_KEY` | 变更后旧密文不可解密 |
| 运行时 | `RUNTIME_ENGINE` `REQUEST_TIMEOUT_SECONDS` `MAX_CONTEXT_MESSAGES` | 默认 veadk |
| 模型 | `ARK_BASE_URL` `OPENAI_BASE_URL` `DEFAULT_EMBEDDING_MODEL` | 可指向私有网关 |
| 文件 | `MAX_UPLOAD_MB` `CHUNK_SIZE` `CHUNK_OVERLAP` | |
| SSE | `SSE_ENABLED` `SSE_HEARTBEAT_SECONDS` `SSE_QUEUE_SIZE` | 仅单 worker |
| Skill | `SKILL_INSTALL_ENABLED` `SKILL_URL_ALLOWED_DOMAINS` `SKILL_LIBRARY_DIRS` | URL 白名单默认空=禁用 |
| 飞书 | 安装 `requirements-optional.txt` 启用长连接 | 未安装时长连接 `unsupported`，可用 Webhook |
| 记忆 | `MEMORY_RETRIEVAL_LIMIT` `MEMORY_AUTO_WRITE` | |

## 8. 数据与备份

| 路径 | 内容 | 备份 |
|------|------|------|
| `data/platform.db` | SQLite | 是 |
| `data/uploads/` | 附件、知识库文档、飞书附件 | 是 |
| `data/workspaces/` | 工具工作目录 | 建议 |
| `data/skills/` | 受管 Skill | 可重建 |

```bash
sqlite3 data/platform.db ".backup 'backup.db'"
```

升级：`git pull` → 重建前端 → `pip install -r requirements.txt` → 重启。启动时残留 `running` 会话自动置为 `interrupted`。

## 9. 上线检查清单

- [ ] `JWT_SECRET` / `ENCRYPTION_KEY` / `ADMIN_PASSWORD` 已替换
- [ ] 仅经 HTTPS 暴露
- [ ] CORS 按环境收紧
- [ ] 飞书 Webhook 通过网关限制来源或补充签名校验
- [ ] `SKILL_URL_ALLOWED_DOMAINS` 仅在需要时配置，审批前人工审阅
- [ ] 数据库与 uploads 定时备份
- [ ] 定期检查审计、错误统计与 Token 用量
