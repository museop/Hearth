from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fastapi import Request

from app.agent.approvals import ApprovalManager
from app.agent.loop import AgentRunner, ClientFactory
from app.db import Database
from app.mcp.manager import McpManager
from app.rag.index import RagService
from app.tools.registry import ToolDef, ToolRegistry


@dataclass
class AppContext:
    db: Database
    registry: ToolRegistry
    approvals: ApprovalManager
    mcp: McpManager
    rag: RagService
    agent: AgentRunner


def build_context(
    db_path: Path | None = None,
    client_factory: ClientFactory | None = None,
) -> AppContext:
    db = Database(db_path=db_path)
    registry = ToolRegistry()
    approvals = ApprovalManager()
    mcp = McpManager(db=db, registry=registry)
    rag = RagService(db=db, client_factory=client_factory)

    async def _semantic_search_handler(args: dict, workspace_dir: str) -> str:
        return await rag.search(
            query=str(args.get("query", "")),
            top_k=int(args.get("top_k", 5)),
            workspace_dir=workspace_dir,
        )

    registry.register_builtin(
        ToolDef(
            name="semantic_search",
            description="Search indexed workspace documents and code semantically using local embeddings.",
            parameters={
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Natural language search query."},
                    "top_k": {"type": "integer", "description": "Number of chunks to return (1-15, default 5)."},
                },
                "required": ["query"],
            },
            risk_level="safe",
            source="builtin",
            handler=_semantic_search_handler,
        )
    )

    agent = AgentRunner(
        db=db,
        registry=registry,
        approvals=approvals,
        client_factory=client_factory,
    )
    return AppContext(db=db, registry=registry, approvals=approvals, mcp=mcp, rag=rag, agent=agent)


def get_ctx(request: Request) -> AppContext:
    return request.app.state.ctx
