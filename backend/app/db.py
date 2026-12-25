from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.config import DEFAULT_DB_PATH, DEFAULT_SETTINGS
from app.schemas import McpServerCreate, MessageResponse, SessionResponse, Settings, SettingsUpdate, ToolCallData


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or DEFAULT_DB_PATH
        self._lock = threading.Lock()
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        with self._lock:
            conn = sqlite3.connect(self.db_path, check_same_thread=False)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            conn.execute("PRAGMA journal_mode = WAL;")
            try:
                yield conn
                conn.commit()
            finally:
                conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS messages (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL DEFAULT '',
                    thinking TEXT NOT NULL DEFAULT '',
                    tool_calls_json TEXT NOT NULL DEFAULT '[]',
                    tool_call_id TEXT,
                    tool_name TEXT,
                    status TEXT NOT NULL DEFAULT 'done',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
                );

                CREATE INDEX IF NOT EXISTS idx_messages_session_created
                    ON messages(session_id, created_at);

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS mcp_servers (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    transport TEXT NOT NULL,
                    command TEXT NOT NULL DEFAULT '',
                    args_json TEXT NOT NULL DEFAULT '[]',
                    env_json TEXT NOT NULL DEFAULT '{}',
                    url TEXT NOT NULL DEFAULT '',
                    headers_json TEXT NOT NULL DEFAULT '{}',
                    enabled INTEGER NOT NULL DEFAULT 1,
                    created_at TEXT NOT NULL
                );
                """
            )
            for key, value in DEFAULT_SETTINGS.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                    (key, json.dumps(value)),
                )

    # ---- Settings ----
    def get_settings(self) -> Settings:
        with self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        data = dict(DEFAULT_SETTINGS)
        for row in rows:
            try:
                data[row["key"]] = json.loads(row["value"])
            except json.JSONDecodeError:
                data[row["key"]] = row["value"]
        return Settings(**data)

    def update_settings(self, update: SettingsUpdate) -> Settings:
        patch = update.model_dump(exclude_none=True)
        if patch:
            with self._connect() as conn:
                for key, value in patch.items():
                    conn.execute(
                        "INSERT INTO settings (key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (key, json.dumps(value)),
                    )
        return self.get_settings()

    # ---- Sessions ----
    def list_sessions(self) -> list[SessionResponse]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, title, created_at, updated_at FROM sessions ORDER BY updated_at DESC"
            ).fetchall()
        return [SessionResponse(**dict(r)) for r in rows]

    def get_session(self, session_id: str) -> SessionResponse | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, title, created_at, updated_at FROM sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
        return SessionResponse(**dict(row)) if row else None

    def create_session(self, title: str = "새 대화") -> SessionResponse:
        now = _utc_now()
        session_id = str(uuid.uuid4())
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO sessions (id, title, created_at, updated_at) VALUES (?, ?, ?, ?)",
                (session_id, title, now, now),
            )
        return SessionResponse(id=session_id, title=title, created_at=now, updated_at=now)

    def update_session(self, session_id: str, title: str) -> SessionResponse | None:
        now = _utc_now()
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE sessions SET title = ?, updated_at = ? WHERE id = ?",
                (title, now, session_id),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT id, title, created_at, updated_at FROM sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
        return SessionResponse(**dict(row)) if row else None

    def touch_session(self, session_id: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE sessions SET updated_at = ? WHERE id = ?",
                (_utc_now(), session_id),
            )

    def delete_session(self, session_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM sessions WHERE id = ?", (session_id,))
        return cur.rowcount > 0

    # ---- Messages ----
    def list_messages(self, session_id: str) -> list[MessageResponse]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, session_id, role, content, thinking, tool_calls_json,
                       tool_call_id, tool_name, status, created_at
                FROM messages
                WHERE session_id = ?
                ORDER BY created_at ASC, rowid ASC
                """,
                (session_id,),
            ).fetchall()
        result: list[MessageResponse] = []
        for r in rows:
            raw_calls = json.loads(r["tool_calls_json"] or "[]")
            result.append(
                MessageResponse(
                    id=r["id"],
                    session_id=r["session_id"],
                    role=r["role"],
                    content=r["content"],
                    thinking=r["thinking"],
                    tool_calls=[ToolCallData(**tc) for tc in raw_calls],
                    tool_call_id=r["tool_call_id"],
                    tool_name=r["tool_name"],
                    status=r["status"],
                    created_at=r["created_at"],
                )
            )
        return result

    def add_message(
        self,
        session_id: str,
        role: str,
        content: str = "",
        thinking: str = "",
        tool_calls: list[dict[str, Any]] | None = None,
        tool_call_id: str | None = None,
        tool_name: str | None = None,
        status: str = "done",
    ) -> MessageResponse:
        msg_id = str(uuid.uuid4())
        now = _utc_now()
        tc_list = tool_calls or []
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO messages (
                    id, session_id, role, content, thinking, tool_calls_json,
                    tool_call_id, tool_name, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    msg_id,
                    session_id,
                    role,
                    content,
                    thinking,
                    json.dumps(tc_list, ensure_ascii=False),
                    tool_call_id,
                    tool_name,
                    status,
                    now,
                ),
            )
            conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (now, session_id))
        return MessageResponse(
            id=msg_id,
            session_id=session_id,
            role=role,  # type: ignore[arg-type]
            content=content,
            thinking=thinking,
            tool_calls=[ToolCallData(**tc) for tc in tc_list],
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            status=status,
            created_at=now,
        )

    # ---- MCP Servers ----
    def list_mcp_servers(self) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM mcp_servers ORDER BY created_at ASC"
            ).fetchall()
        return [self._row_to_mcp(r) for r in rows]

    def get_mcp_server(self, server_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM mcp_servers WHERE id = ?",
                (server_id,),
            ).fetchone()
        return self._row_to_mcp(row) if row else None

    def add_mcp_server(self, payload: McpServerCreate) -> dict[str, Any]:
        server_id = str(uuid.uuid4())
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO mcp_servers (
                    id, name, transport, command, args_json, env_json,
                    url, headers_json, enabled, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    server_id,
                    payload.name,
                    payload.transport,
                    payload.command,
                    json.dumps(payload.args, ensure_ascii=False),
                    json.dumps(payload.env, ensure_ascii=False),
                    payload.url,
                    json.dumps(payload.headers, ensure_ascii=False),
                    1 if payload.enabled else 0,
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM mcp_servers WHERE id = ?", (server_id,)).fetchone()
        return self._row_to_mcp(row)

    def delete_mcp_server(self, server_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM mcp_servers WHERE id = ?", (server_id,))
        return cur.rowcount > 0

    @staticmethod
    def _row_to_mcp(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "name": row["name"],
            "transport": row["transport"],
            "command": row["command"],
            "args": json.loads(row["args_json"] or "[]"),
            "env": json.loads(row["env_json"] or "{}"),
            "url": row["url"],
            "headers": json.loads(row["headers_json"] or "{}"),
            "enabled": bool(row["enabled"]),
            "created_at": row["created_at"],
        }
