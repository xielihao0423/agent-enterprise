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

- [x] 2.1 编写 19 个 pytest 测试模块、147 个测试函数。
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
