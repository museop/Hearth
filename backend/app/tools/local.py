from __future__ import annotations

import asyncio
import difflib
import os
import re
from pathlib import Path
from typing import Any, Awaitable, Callable

MAX_OUTPUT_CHARS = 16000
MAX_INSTRUCTIONS_CHARS = 12000
INSTRUCTION_FILENAMES = (".hearth.md", "AGENTS.md")
IGNORED_DIRS = {".git", "node_modules", ".venv", "__pycache__", "dist", ".pytest_cache"}


def load_workspace_instructions(
    workspace_dir: str,
    max_chars: int = MAX_INSTRUCTIONS_CHARS,
) -> tuple[str | None, str]:
    """Loads .hearth.md or AGENTS.md from workspace root if present."""
    if not workspace_dir:
        return None, ""
    root = Path(workspace_dir).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        return None, ""
    for fname in INSTRUCTION_FILENAMES:
        candidate = root / fname
        if candidate.exists() and candidate.is_file():
            try:
                text = candidate.read_text(encoding="utf-8", errors="replace").strip()
            except OSError:
                continue
            if text:
                return fname, _truncate(text, limit=max_chars)
    return None, ""


def _resolve_path(
    raw_path: str,
    workspace_dir: str,
    restrict_to_workspace: bool = False,
) -> Path:
    base = Path(workspace_dir).expanduser().resolve()
    expanded = Path(raw_path).expanduser()
    resolved = expanded.resolve() if expanded.is_absolute() else (base / expanded).resolve()
    if restrict_to_workspace and not resolved.is_relative_to(base):
        raise PermissionError(
            f"Access denied: path '{raw_path}' is outside workspace_dir '{base}'."
        )
    return resolved


def _truncate(text: str, limit: int = MAX_OUTPUT_CHARS) -> str:
    if len(text) <= limit:
        return text
    return text[:limit] + f"\n\n... [truncated {len(text) - limit} chars]"


async def read_file(
    args: dict[str, Any],
    workspace_dir: str,
    restrict_to_workspace: bool = False,
) -> str:
    path_str = str(args.get("path", "")).strip()
    if not path_str:
        return "Error: 'path' is required."
    target = _resolve_path(path_str, workspace_dir, restrict_to_workspace)
    if not target.exists():
        return f"Error: File not found: {target}"
    if target.is_dir():
        return f"Error: Path is a directory, not a file: {target}"

    text = target.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    start_line = int(args.get("start_line") or 1)
    end_line = int(args.get("end_line") or len(lines))
    start_idx = max(0, start_line - 1)
    end_idx = min(len(lines), end_line)

    numbered = [f"{i + 1}: {lines[i]}" for i in range(start_idx, end_idx)]
    header = f"File: {target} (lines {start_idx + 1}-{end_idx} of {len(lines)})\n"
    return _truncate(header + "\n".join(numbered))


async def list_directory(
    args: dict[str, Any],
    workspace_dir: str,
    restrict_to_workspace: bool = False,
) -> str:
    path_str = str(args.get("path", ".")).strip() or "."
    max_depth = max(1, min(int(args.get("max_depth", 2)), 4))
    root = _resolve_path(path_str, workspace_dir, restrict_to_workspace)
    if not root.exists():
        return f"Error: Directory not found: {root}"
    if not root.is_dir():
        return f"Error: Not a directory: {root}"

    lines: list[str] = [f"Directory: {root}"]

    def walk(current: Path, depth: int, prefix: str) -> None:
        if depth > max_depth or len(lines) > 300:
            return
        try:
            entries = sorted(current.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except PermissionError:
            lines.append(f"{prefix}[permission denied]")
            return
        for entry in entries:
            if entry.name in IGNORED_DIRS:
                continue
            marker = "/" if entry.is_dir() else ""
            lines.append(f"{prefix}{entry.name}{marker}")
            if entry.is_dir() and depth < max_depth:
                walk(entry, depth + 1, prefix + "  ")
            if len(lines) > 300:
                lines.append("... [listing truncated]")
                return

    walk(root, 1, "  ")
    return "\n".join(lines)


async def search_files(
    args: dict[str, Any],
    workspace_dir: str,
    restrict_to_workspace: bool = False,
) -> str:
    pattern = str(args.get("pattern", "")).strip()
    if not pattern:
        return "Error: 'pattern' is required."
    path_str = str(args.get("path", ".")).strip() or "."
    root = _resolve_path(path_str, workspace_dir, restrict_to_workspace)
    if not root.exists():
        return f"Error: Path not found: {root}"

    try:
        regex = re.compile(pattern, re.IGNORECASE)
    except re.error:
        regex = re.compile(re.escape(pattern), re.IGNORECASE)

    matches: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in IGNORED_DIRS]
        for fname in filenames:
            fpath = Path(dirpath) / fname
            try:
                if fpath.stat().st_size > 1_000_000:
                    continue
                content = fpath.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            for idx, line in enumerate(content.splitlines(), start=1):
                if regex.search(line):
                    rel = fpath.relative_to(root)
                    matches.append(f"{rel}:{idx}: {line.strip()[:200]}")
                    if len(matches) >= 80:
                        matches.append("... [results truncated at 80 matches]")
                        return "\n".join(matches)

    if not matches:
        return f"No matches found for '{pattern}' in {root}."
    return "\n".join(matches)


async def write_file(
    args: dict[str, Any],
    workspace_dir: str,
    restrict_to_workspace: bool = False,
) -> str:
    path_str = str(args.get("path", "")).strip()
    if not path_str:
        return "Error: 'path' is required."
    content = str(args.get("content", ""))
    target = _resolve_path(path_str, workspace_dir, restrict_to_workspace)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    return f"Successfully wrote {len(content)} chars to {target}."


async def edit_file(
    args: dict[str, Any],
    workspace_dir: str,
    restrict_to_workspace: bool = False,
) -> str:
    path_str = str(args.get("path", "")).strip()
    target_text = str(args.get("target", ""))
    replacement = str(args.get("replacement", ""))
    if not path_str or not target_text:
        return "Error: 'path' and 'target' are required."
    file_path = _resolve_path(path_str, workspace_dir, restrict_to_workspace)
    if not file_path.exists():
        return f"Error: File not found: {file_path}"

    original = file_path.read_text(encoding="utf-8")
    count = original.count(target_text)
    if count == 0:
        return f"Error: Target text not found in {file_path}."
    updated = original.replace(target_text, replacement)
    file_path.write_text(updated, encoding="utf-8")
    return f"Successfully replaced {count} occurrence(s) in {file_path}."


def capture_file_snapshot(
    tool_name: str,
    args: dict[str, Any],
    workspace_dir: str,
    restrict_to_workspace: bool = False,
) -> tuple[str, bool, str] | None:
    """Captures (resolved_path, existed, original_content) before write_file / edit_file."""
    if tool_name not in ("write_file", "edit_file"):
        return None
    path_str = str(args.get("path", "")).strip()
    if not path_str:
        return None
    try:
        target = _resolve_path(path_str, workspace_dir, restrict_to_workspace)
    except Exception:
        return None
    if target.exists() and target.is_file():
        try:
            content = target.read_text(encoding="utf-8", errors="replace")
        except OSError:
            return None
        return (str(target), True, content)
    return (str(target), False, "")


def revert_file_snapshot(
    file_path: str,
    existed: bool,
    original_content: str,
    workspace_dir: str,
    restrict_to_workspace: bool = False,
) -> None:
    target = _resolve_path(file_path, workspace_dir, restrict_to_workspace)
    if existed:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(original_content, encoding="utf-8")
    else:
        if target.exists() and target.is_file():
            target.unlink()


def preview_file_diff(
    tool_name: str,
    args: dict[str, Any],
    workspace_dir: str,
    restrict_to_workspace: bool = False,
) -> str | None:
    """Computes a unified diff preview for write_file / edit_file before approval."""
    if tool_name not in ("write_file", "edit_file"):
        return None
    path_str = str(args.get("path", "")).strip()
    if not path_str:
        return None
    try:
        target = _resolve_path(path_str, workspace_dir, restrict_to_workspace)
    except Exception:
        return None

    old_text = ""
    if target.exists() and target.is_file():
        try:
            old_text = target.read_text(encoding="utf-8", errors="replace")
        except OSError:
            old_text = ""

    if tool_name == "write_file":
        new_text = str(args.get("content", ""))
    else:
        find_text = str(args.get("target", ""))
        repl_text = str(args.get("replacement", ""))
        if not find_text or find_text not in old_text:
            return None
        new_text = old_text.replace(find_text, repl_text)

    diff_lines = list(
        difflib.unified_diff(
            old_text.splitlines(),
            new_text.splitlines(),
            fromfile=f"a/{path_str}",
            tofile=f"b/{path_str}",
            lineterm="",
            n=3,
        )
    )
    if not diff_lines:
        return "(변경 사항 없음)"
    if len(diff_lines) > 300:
        diff_lines = diff_lines[:300] + [f"... ({len(diff_lines) - 300} more lines truncated)"]
    return _truncate("\n".join(diff_lines), limit=12000)


async def run_shell(
    args: dict[str, Any],
    workspace_dir: str,
    restrict_to_workspace: bool = False,
    on_output: Callable[[str], Awaitable[None]] | None = None,
) -> str:
    command = str(args.get("command", "")).strip()
    if not command:
        return "Error: 'command' is required."
    cwd_arg = args.get("cwd")
    cwd = (
        _resolve_path(str(cwd_arg), workspace_dir, restrict_to_workspace)
        if cwd_arg
        else Path(workspace_dir).expanduser().resolve()
    )
    timeout = max(1, min(int(args.get("timeout", 30)), 120))

    proc = await asyncio.create_subprocess_shell(
        command,
        cwd=str(cwd),
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )

    stdout_chunks: list[str] = []
    stderr_chunks: list[str] = []

    async def _drain(stream: asyncio.StreamReader | None, bucket: list[str]) -> None:
        if stream is None:
            return
        while True:
            data = await stream.read(1024)
            if not data:
                break
            text = data.decode("utf-8", errors="replace")
            bucket.append(text)
            if on_output is not None:
                await on_output(text)

    try:
        await asyncio.wait_for(
            asyncio.gather(
                _drain(proc.stdout, stdout_chunks),
                _drain(proc.stderr, stderr_chunks),
                proc.wait(),
            ),
            timeout=timeout,
        )
    except asyncio.TimeoutError:
        proc.kill()
        await proc.wait()
        return f"Error: Command timed out after {timeout}s."

    stdout = "".join(stdout_chunks).strip()
    stderr = "".join(stderr_chunks).strip()
    parts = [f"Exit code: {proc.returncode}"]
    if stdout:
        parts.append(f"STDOUT:\n{stdout}")
    if stderr:
        parts.append(f"STDERR:\n{stderr}")
    return _truncate("\n\n".join(parts))
