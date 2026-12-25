from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from fastapi import Request

from app.agent.approvals import ApprovalManager
from app.agent.loop import AgentRunner, ClientFactory
from app.db import Database
from app.mcp.manager import McpManager
from app.tools.registry import ToolRegistry


@dataclass
class AppContext:
    db: Database
    registry: ToolRegistry
    approvals: ApprovalManager
    mcp: McpManager
    agent: AgentRunner


def build_context(
    db_path: Path | None = None,
    client_factory: ClientFactory | None = None,
) -> AppContext:
    db = Database(db_path=db_path)
    registry = ToolRegistry()
    approvals = ApprovalManager()
    mcp = McpManager(db=db, registry=registry)
    agent = AgentRunner(
        db=db,
        registry=registry,
        approvals=approvals,
        client_factory=client_factory,
    )
    return AppContext(db=db, registry=registry, approvals=approvals, mcp=mcp, agent=agent)


def get_ctx(request: Request) -> AppContext:
    return request.app.state.ctx
