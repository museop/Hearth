from __future__ import annotations

import inspect
from dataclasses import dataclass
from typing import Any, Awaitable, Callable, Literal

from app.schemas import ApprovalMode, ToolInfo
from app.tools import local, web

ToolHandler = Callable[[dict[str, Any], str], Awaitable[str]]


@dataclass
class ToolDef:
    name: str
    description: str
    parameters: dict[str, Any]
    risk_level: Literal["safe", "risky"]
    source: str
    handler: ToolHandler

    def to_openai_schema(self) -> dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": self.parameters,
            },
        }


class ToolRegistry:
    def __init__(self) -> None:
        self._builtin: dict[str, ToolDef] = {}
        self._mcp: dict[str, ToolDef] = {}
        self._register_builtins()

    def _register_builtins(self) -> None:
        builtins = [
            ToolDef(
                name="read_file",
                description="Read a text file from the local filesystem with optional 1-based line range.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "File path (relative to workspace or absolute)."},
                        "start_line": {"type": "integer", "description": "Optional 1-based starting line."},
                        "end_line": {"type": "integer", "description": "Optional 1-based ending line (inclusive)."},
                    },
                    "required": ["path"],
                },
                risk_level="safe",
                source="builtin",
                handler=local.read_file,
            ),
            ToolDef(
                name="list_directory",
                description="List files and subdirectories in a directory.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Directory path (defaults to workspace root)."},
                        "max_depth": {"type": "integer", "description": "Depth limit (1-4, default 2)."},
                    },
                },
                risk_level="safe",
                source="builtin",
                handler=local.list_directory,
            ),
            ToolDef(
                name="search_files",
                description="Search for a regex or text pattern across files in a directory.",
                parameters={
                    "type": "object",
                    "properties": {
                        "pattern": {"type": "string", "description": "Regex or substring to search for."},
                        "path": {"type": "string", "description": "Directory to search in (defaults to workspace root)."},
                    },
                    "required": ["pattern"],
                },
                risk_level="safe",
                source="builtin",
                handler=local.search_files,
            ),
            ToolDef(
                name="write_file",
                description="Create or overwrite a file with the given content.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Target file path."},
                        "content": {"type": "string", "description": "Full text content to write."},
                    },
                    "required": ["path", "content"],
                },
                risk_level="risky",
                source="builtin",
                handler=local.write_file,
            ),
            ToolDef(
                name="edit_file",
                description="Replace an exact text block in an existing file.",
                parameters={
                    "type": "object",
                    "properties": {
                        "path": {"type": "string", "description": "Target file path."},
                        "target": {"type": "string", "description": "Exact existing text to replace."},
                        "replacement": {"type": "string", "description": "Replacement text."},
                    },
                    "required": ["path", "target", "replacement"],
                },
                risk_level="risky",
                source="builtin",
                handler=local.edit_file,
            ),
            ToolDef(
                name="run_shell",
                description="Execute a shell command in the workspace directory and return stdout/stderr.",
                parameters={
                    "type": "object",
                    "properties": {
                        "command": {"type": "string", "description": "Shell command to run."},
                        "cwd": {"type": "string", "description": "Optional working directory."},
                        "timeout": {"type": "integer", "description": "Timeout in seconds (default 30, max 120)."},
                    },
                    "required": ["command"],
                },
                risk_level="risky",
                source="builtin",
                handler=local.run_shell,
            ),
            ToolDef(
                name="web_search",
                description="Search the web using DuckDuckGo and return titles, URLs, and snippets.",
                parameters={
                    "type": "object",
                    "properties": {
                        "query": {"type": "string", "description": "Search query."},
                        "max_results": {"type": "integer", "description": "Number of results (1-10, default 5)."},
                    },
                    "required": ["query"],
                },
                risk_level="safe",
                source="builtin",
                handler=web.web_search,
            ),
            ToolDef(
                name="fetch_url",
                description="Fetch a web page and extract readable text content.",
                parameters={
                    "type": "object",
                    "properties": {
                        "url": {"type": "string", "description": "HTTP/HTTPS URL to fetch."},
                        "max_chars": {"type": "integer", "description": "Max characters to return (default 12000)."},
                    },
                    "required": ["url"],
                },
                risk_level="safe",
                source="builtin",
                handler=web.fetch_url,
            ),
        ]
        for tool in builtins:
            self._builtin[tool.name] = tool

    def register_builtin(self, tool: ToolDef) -> None:
        self._builtin[tool.name] = tool

    def set_mcp_tools(self, tools: list[ToolDef]) -> None:
        self._mcp = {t.name: t for t in tools}

    def get(self, name: str) -> ToolDef | None:
        return self._builtin.get(name) or self._mcp.get(name)

    def all_tools(self) -> list[ToolDef]:
        return [*self._builtin.values(), *self._mcp.values()]

    def list_info(self, disabled_tools: set[str] | None = None) -> list[ToolInfo]:
        disabled = disabled_tools or set()
        return [
            ToolInfo(
                name=t.name,
                description=t.description,
                risk_level=t.risk_level,
                source=t.source,
                enabled=t.name not in disabled,
            )
            for t in self.all_tools()
        ]

    def to_openai_tools(self, disabled_tools: set[str] | None = None) -> list[dict[str, Any]]:
        disabled = disabled_tools or set()
        return [t.to_openai_schema() for t in self.all_tools() if t.name not in disabled]

    def requires_approval(self, tool_name: str, mode: ApprovalMode) -> bool:
        if mode == "never":
            return False
        if mode == "always":
            return True
        tool = self.get(tool_name)
        if tool is None:
            return True
        return tool.risk_level == "risky"

    async def execute(
        self,
        tool_name: str,
        arguments: dict[str, Any],
        workspace_dir: str,
        restrict_to_workspace: bool = False,
        disabled_tools: set[str] | None = None,
        on_output: Callable[[str], Awaitable[None]] | None = None,
    ) -> str:
        if disabled_tools and tool_name in disabled_tools:
            return f"Error: Tool '{tool_name}' is currently disabled."
        tool = self.get(tool_name)
        if tool is None:
            return f"Error: Unknown tool '{tool_name}'."
        try:
            sig = inspect.signature(tool.handler)
            extra_kwargs: dict[str, Any] = {}
            if "restrict_to_workspace" in sig.parameters:
                extra_kwargs["restrict_to_workspace"] = restrict_to_workspace
            if "on_output" in sig.parameters and on_output is not None:
                extra_kwargs["on_output"] = on_output
            return await tool.handler(arguments, workspace_dir, **extra_kwargs)  # type: ignore[call-arg]
        except PermissionError as exc:
            return f"Error: {exc}"
        except Exception as exc:
            return f"Error executing '{tool_name}': {exc}"
