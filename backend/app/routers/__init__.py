from app.routers import (
    agents,
    audit,
    auth,
    feishu,
    knowledge,
    memories,
    models,
    sessions,
    skills,
)

api_routers = (
    auth.router,
    agents.router,
    agents.roles_router,
    models.router,
    skills.router,
    knowledge.router,
    memories.router,
    feishu.router,
    sessions.router,
    audit.router,
)
