"""veadk native LoadKnowledgebaseTool backed by agent-ent SQLAlchemy data."""

import time
from typing import Any, Callable

from google.adk.models.llm_request import LlmRequest
from google.adk.tools.function_tool import FunctionTool
from google.adk.tools.tool_context import ToolContext
from veadk.knowledgebase import KnowledgeBase
from veadk.knowledgebase.backends.base_backend import BaseKnowledgebaseBackend
from veadk.knowledgebase.entry import KnowledgebaseEntry
from veadk.tools.builtin_tools.load_knowledgebase import LoadKnowledgebaseTool

from app.config import Settings
from app.database import get_session_factory
from app.services import search_agent_knowledge


class PlatformKnowledgebaseBackend(BaseKnowledgebaseBackend):
    """Read-only veadk backend that enforces Agent/KB bindings per search."""

    agent_id: int
    settings: Any
    recorder: Any

    def precheck_index_naming(self) -> None:
        return None

    def add_from_directory(self, directory: str, *args, **kwargs) -> bool:
        raise NotImplementedError("Platform knowledge documents are managed through the Knowledge API")

    def add_from_files(self, files: list[str], *args, **kwargs) -> bool:
        raise NotImplementedError("Platform knowledge documents are managed through the Knowledge API")

    def add_from_text(self, text: str | list[str], *args, **kwargs) -> bool:
        raise NotImplementedError("Platform knowledge documents are managed through the Knowledge API")

    def search(self, query: str, top_k: int = 5, **kwargs) -> list[KnowledgebaseEntry]:
        started = time.perf_counter()
        try:
            with get_session_factory()() as db:
                records = search_agent_knowledge(db, self.agent_id, query, top_k=top_k, settings=self.settings)
            output = {"success": True, "query": query, "results": records, "count": len(records)}
            self.recorder(query, output, int((time.perf_counter() - started) * 1000))
            return [
                KnowledgebaseEntry(
                    content=item["content"],
                    metadata={key: value for key, value in item.items() if key != "content"},
                )
                for item in records
            ]
        except Exception as exc:
            output = {
                "success": False,
                "query": query,
                "error": {"code": getattr(exc, "code", "KNOWLEDGE_SEARCH_FAILED"), "message": getattr(exc, "message", str(exc))[:500]},
                "results": [],
                "count": 0,
            }
            self.recorder(query, output, int((time.perf_counter() - started) * 1000))
            raise


class PlatformLoadKnowledgebaseTool(LoadKnowledgebaseTool):
    """Use veadk's native tool while exposing the platform-facing tool name."""

    def __init__(self, knowledgebase: KnowledgeBase):
        super().__init__(knowledgebase=knowledgebase)
        self.name = "search_knowledge"

    async def process_llm_request(self, *, tool_context: ToolContext, llm_request: LlmRequest) -> None:
        # Bypass only the parent's hard-coded load_knowledgebase instruction;
        # declaration generation and execution remain veadk native methods.
        await FunctionTool.process_llm_request(self, tool_context=tool_context, llm_request=llm_request)
        llm_request.append_instructions([
            f"Use search_knowledge for questions about the platform knowledge base '{self.knowledgebase.name}'. "
            "The tool searches only knowledge bases explicitly bound to this Agent."
        ])


def build_native_knowledge_tool(
    agent_id: int,
    settings: Settings,
    recorder: Callable[[str, dict[str, Any], int], None],
) -> PlatformLoadKnowledgebaseTool:
    backend = PlatformKnowledgebaseBackend(
        index=f"agent_{agent_id}_knowledge",
        agent_id=agent_id,
        settings=settings,
        recorder=recorder,
    )
    knowledgebase = KnowledgeBase(
        name=f"agent_{agent_id}_knowledge",
        description="Knowledge bases bound to this agent in agent-ent",
        backend=backend,
        top_k=5,
    )
    return PlatformLoadKnowledgebaseTool(knowledgebase=knowledgebase)
