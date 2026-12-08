"""Seven built-in preset skills."""
from __future__ import annotations

PRESETS: dict[str, dict[str, str]] = {
    "document-summary": {
        "name": "document-summary",
        "description": "对长文档进行结构化摘要，提炼关键结论、待办与风险。",
        "instructions": "阅读用户提供的文档内容，按【背景】【关键结论】【待办】【风险】四段输出摘要，避免编造原文没有的事实。",
    },
    "translation": {
        "name": "translation",
        "description": "专业中英互译，保持术语一致与语气得体。",
        "instructions": "识别源语言与目标语言，保持专有名词与技术术语一致；只输出译文，必要时附术语表。",
    },
    "log-analysis": {
        "name": "log-analysis",
        "description": "分析日志片段，定位异常根因并给出排查步骤。",
        "instructions": "先归纳错误码与时间线，再给出可能根因排序，最后提供可执行的排查命令与验证方式。",
    },
    "meeting-notes": {
        "name": "meeting-notes",
        "description": "把会议记录整理为决议、行动项与负责人。",
        "instructions": "输出【参会】【议题】【决议】【行动项（负责人/截止）】结构，行动项必须可追踪。",
    },
    "sql-query": {
        "name": "sql-query",
        "description": "根据表结构编写并解释 SQL 查询。",
        "instructions": "先确认表与字段，再给出 SQL 并解释关键条件与索引影响；不臆造不存在的列。",
    },
    "code-review": {
        "name": "code-review",
        "description": "对代码片段做缺陷导向的审查。",
        "instructions": "按严重程度列出问题，每条包含位置、问题、影响与修复建议；避免纯风格挑剔。",
    },
    "data-analysis": {
        "name": "data-analysis",
        "description": "对数据做描述性分析并给出可执行建议。",
        "instructions": "先说明数据口径，再给出关键指标与异常点，最后给出 3 条以内可执行建议。",
    },
}


def preset_by_slug(slug: str) -> dict[str, str] | None:
    return PRESETS.get(slug)
