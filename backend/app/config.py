from __future__ import annotations

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
DEFAULT_DB_PATH = Path(os.environ.get("HEARTH_DB_PATH", str(DATA_DIR / "agent.db")))

DEFAULT_SYSTEM_PROMPT = """You are Hearth, a helpful, capable local AI assistant running with tool access.
- Use available tools when you need to inspect files, modify code, run commands, search the web, or interact with connected MCP servers.
- Be concise, accurate, and clear. Respond in the same language as the user.
- If a tool call is rejected by the user, respect the decision and explain alternatives or ask how they want to proceed."""

DEFAULT_SETTINGS: dict[str, object] = {
    "base_url": os.environ.get("HEARTH_BASE_URL", "http://127.0.0.1:11434/v1"),
    "api_key": os.environ.get("HEARTH_API_KEY", "ollama"),
    "model": os.environ.get("HEARTH_MODEL", "qwen3:8b"),
    "embedding_model": os.environ.get("HEARTH_EMBEDDING_MODEL", "nomic-embed-text"),
    "active_profile_id": None,
    "system_prompt": DEFAULT_SYSTEM_PROMPT,
    "workspace_dir": str(PROJECT_ROOT),
    "restrict_to_workspace": True,
    "load_workspace_instructions": True,
    "approval_mode": "risky_only",  # risky_only | always | never
    "disabled_tools": [],
    "max_steps": 15,
    "temperature": 0.7,
}
