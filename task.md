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

- [x] 2.1 编写 19 个 pytest 测试模块、143 个测试函数。
- [x] 2.2 执行后端 pytest 与 Python 编译验证。
- [x] 2.3 执行前端 TypeScript 与 Vite 构建验证。
- [x] 2.4 使用 Python 3.11 解析 `veadk-python==1.1.28` 完整依赖树，修正 FastAPI/Starlette/Uvicorn/cryptography 版本冲突。
