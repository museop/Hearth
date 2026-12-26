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
from app.schemas import (
    AttachmentData,
    FileCheckpointResponse,
    McpServerCreate,
    McpServerUpdate,
    MessageResponse,
    PromptPresetCreate,
    PromptPresetResponse,
    PromptPresetUpdate,
    ProviderProfileCreate,
    ProviderProfileResponse,
    ProviderProfileUpdate,
    SessionResponse,
    Settings,
    SettingsUpdate,
    ToolCallData,
)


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
                    system_prompt TEXT NOT NULL DEFAULT '',
                    prompt_tokens INTEGER NOT NULL DEFAULT 0,
                    completion_tokens INTEGER NOT NULL DEFAULT 0,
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
                    attachments_json TEXT NOT NULL DEFAULT '[]',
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

                CREATE TABLE IF NOT EXISTS provider_profiles (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    base_url TEXT NOT NULL,
                    api_key TEXT NOT NULL DEFAULT '',
                    default_model TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS prompt_presets (
                    id TEXT PRIMARY KEY,
                    command TEXT NOT NULL UNIQUE,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS file_checkpoints (
                    tool_call_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    existed INTEGER NOT NULL,
                    original_content TEXT NOT NULL DEFAULT '',
                    reverted INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES sessions(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS rag_chunks (
                    id TEXT PRIMARY KEY,
                    workspace_dir TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    chunk_index INTEGER NOT NULL,
                    content TEXT NOT NULL,
                    vector_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_rag_chunks_workspace
                    ON rag_chunks(workspace_dir);
                """
            )
            for key, value in DEFAULT_SETTINGS.items():
                conn.execute(
                    "INSERT OR IGNORE INTO settings (key, value) VALUES (?, ?)",
                    (key, json.dumps(value)),
                )

            # Lightweight migration for existing databases
            session_cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(sessions)").fetchall()
            }
            if "system_prompt" not in session_cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN system_prompt TEXT NOT NULL DEFAULT ''")
            if "prompt_tokens" not in session_cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN prompt_tokens INTEGER NOT NULL DEFAULT 0")
            if "completion_tokens" not in session_cols:
                conn.execute("ALTER TABLE sessions ADD COLUMN completion_tokens INTEGER NOT NULL DEFAULT 0")

            msg_cols = {
                row["name"]
                for row in conn.execute("PRAGMA table_info(messages)").fetchall()
            }
            if "attachments_json" not in msg_cols:
                conn.execute("ALTER TABLE messages ADD COLUMN attachments_json TEXT NOT NULL DEFAULT '[]'")

            # Seed default prompt presets if empty
            preset_count = conn.execute("SELECT COUNT(*) FROM prompt_presets").fetchone()[0]
            if preset_count == 0:
                now_p = _utc_now()
                defaults = [
                    ("review", "코드 리뷰", "지정한 파일이나 변경 사항에서 버그, 엣지 케이스, 보안·성능 이슈를 우선순위별로 리뷰해줘.\n\n"),
                    ("summarize", "문서 요약", "핵심 내용, 주요 결정 사항, 후속 액션 아이템을 간결한 불릿으로 요약해줘.\n\n"),
                    ("translate", "자연스러운 번역", "문맥과 기술 용어를 살려 자연스럽게 한국어/영어로 번역해줘.\n\n"),
                ]
                for cmd, title, content in defaults:
                    conn.execute(
                        "INSERT INTO prompt_presets (id, command, title, content, created_at) VALUES (?, ?, ?, ?, ?)",
                        (str(uuid.uuid4()), cmd, title, content, now_p),
                    )

            # Seed an initial profile from existing settings if none exist yet
            count = conn.execute("SELECT COUNT(*) FROM provider_profiles").fetchone()[0]
            if count == 0:
                rows = conn.execute("SELECT key, value FROM settings").fetchall()
                cfg = dict(DEFAULT_SETTINGS)
                for row in rows:
                    try:
                        cfg[row["key"]] = json.loads(row["value"])
                    except json.JSONDecodeError:
                        cfg[row["key"]] = row["value"]
                profile_id = str(uuid.uuid4())
                now = _utc_now()
                conn.execute(
                    """
                    INSERT INTO provider_profiles (id, name, base_url, api_key, default_model, created_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        profile_id,
                        "Ollama (로컬)",
                        str(cfg.get("base_url") or DEFAULT_SETTINGS["base_url"]),
                        str(cfg.get("api_key") or DEFAULT_SETTINGS["api_key"]),
                        str(cfg.get("model") or DEFAULT_SETTINGS["model"]),
                        now,
                    ),
                )
                conn.execute(
                    "INSERT INTO settings (key, value) VALUES ('active_profile_id', ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (json.dumps(profile_id),),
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
        if "active_profile_id" in update.model_fields_set and update.active_profile_id is None:
            patch["active_profile_id"] = None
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
    def list_sessions(self, query: str | None = None) -> list[SessionResponse]:
        q = (query or "").strip()
        with self._connect() as conn:
            if q:
                escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
                like = f"%{escaped}%"
                rows = conn.execute(
                    """
                    SELECT s.id, s.title, s.system_prompt, s.prompt_tokens, s.completion_tokens, s.created_at, s.updated_at
                    FROM sessions s
                    WHERE s.title LIKE ? ESCAPE '\\'
                       OR EXISTS (
                           SELECT 1 FROM messages m
                           WHERE m.session_id = s.id
                             AND m.content LIKE ? ESCAPE '\\'
                       )
                    ORDER BY s.updated_at DESC
                    """,
                    (like, like),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT id, title, system_prompt, prompt_tokens, completion_tokens, created_at, updated_at "
                    "FROM sessions ORDER BY updated_at DESC"
                ).fetchall()
        return [SessionResponse(**dict(r)) for r in rows]

    def get_session(self, session_id: str) -> SessionResponse | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, title, system_prompt, prompt_tokens, completion_tokens, created_at, updated_at "
                "FROM sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
        return SessionResponse(**dict(row)) if row else None

    def create_session(self, title: str = "새 대화") -> SessionResponse:
        now = _utc_now()
        session_id = str(uuid.uuid4())
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO sessions (id, title, system_prompt, prompt_tokens, completion_tokens, created_at, updated_at) "
                "VALUES (?, ?, '', 0, 0, ?, ?)",
                (session_id, title, now, now),
            )
        return SessionResponse(
            id=session_id,
            title=title,
            system_prompt="",
            prompt_tokens=0,
            completion_tokens=0,
            created_at=now,
            updated_at=now,
        )

    def update_session(
        self,
        session_id: str,
        title: str | None = None,
        system_prompt: str | None = None,
    ) -> SessionResponse | None:
        existing = self.get_session(session_id)
        if existing is None:
            return None
        new_title = title if title is not None else existing.title
        new_sp = system_prompt if system_prompt is not None else existing.system_prompt
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                "UPDATE sessions SET title = ?, system_prompt = ?, updated_at = ? WHERE id = ?",
                (new_title, new_sp, now, session_id),
            )
            row = conn.execute(
                "SELECT id, title, system_prompt, prompt_tokens, completion_tokens, created_at, updated_at "
                "FROM sessions WHERE id = ?",
                (session_id,),
            ).fetchone()
        return SessionResponse(**dict(row)) if row else None

    def update_session_tokens(
        self,
        session_id: str,
        prompt_tokens: int,
        completion_tokens: int,
    ) -> None:
        with self._connect() as conn:
            conn.execute(
                "UPDATE sessions SET prompt_tokens = ?, completion_tokens = ?, updated_at = ? WHERE id = ?",
                (prompt_tokens, completion_tokens, _utc_now(), session_id),
            )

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
                       attachments_json, tool_call_id, tool_name, status, created_at
                FROM messages
                WHERE session_id = ?
                ORDER BY created_at ASC, rowid ASC
                """,
                (session_id,),
            ).fetchall()
        result: list[MessageResponse] = []
        for r in rows:
            raw_calls = json.loads(r["tool_calls_json"] or "[]")
            raw_attachments = json.loads(r["attachments_json"] or "[]")
            result.append(
                MessageResponse(
                    id=r["id"],
                    session_id=r["session_id"],
                    role=r["role"],
                    content=r["content"],
                    thinking=r["thinking"],
                    tool_calls=[ToolCallData(**tc) for tc in raw_calls],
                    attachments=[AttachmentData(**a) for a in raw_attachments],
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
        attachments: list[dict[str, Any]] | None = None,
        tool_call_id: str | None = None,
        tool_name: str | None = None,
        status: str = "done",
    ) -> MessageResponse:
        msg_id = str(uuid.uuid4())
        now = _utc_now()
        tc_list = tool_calls or []
        att_list = attachments or []
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO messages (
                    id, session_id, role, content, thinking, tool_calls_json,
                    attachments_json, tool_call_id, tool_name, status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    msg_id,
                    session_id,
                    role,
                    content,
                    thinking,
                    json.dumps(tc_list, ensure_ascii=False),
                    json.dumps(att_list, ensure_ascii=False),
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
            attachments=[AttachmentData(**a) for a in att_list],
            tool_call_id=tool_call_id,
            tool_name=tool_name,
            status=status,
            created_at=now,
        )

    def replace_messages_with_summary(
        self,
        session_id: str,
        remove_ids: list[str],
        summary_text: str,
        first_created_at: str,
    ) -> MessageResponse:
        summary_id = str(uuid.uuid4())
        with self._connect() as conn:
            if remove_ids:
                placeholders = ",".join("?" for _ in remove_ids)
                conn.execute(
                    f"DELETE FROM messages WHERE session_id = ? AND id IN ({placeholders})",
                    [session_id, *remove_ids],
                )
            conn.execute(
                """
                INSERT INTO messages (
                    id, session_id, role, content, thinking, tool_calls_json,
                    tool_call_id, tool_name, status, created_at
                ) VALUES (?, ?, 'system', ?, '', '[]', NULL, NULL, 'compacted', ?)
                """,
                (summary_id, session_id, summary_text, first_created_at),
            )
            conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (_utc_now(), session_id))
        return MessageResponse(
            id=summary_id,
            session_id=session_id,
            role="system",
            content=summary_text,
            thinking="",
            tool_calls=[],
            tool_call_id=None,
            tool_name=None,
            status="compacted",
            created_at=first_created_at,
        )

    def delete_messages_from(
        self,
        session_id: str,
        message_id: str,
        inclusive: bool = True,
    ) -> int:
        op = ">=" if inclusive else ">"
        with self._connect() as conn:
            row = conn.execute(
                "SELECT rowid FROM messages WHERE session_id = ? AND id = ?",
                (session_id, message_id),
            ).fetchone()
            if row is None:
                return -1
            cur = conn.execute(
                f"DELETE FROM messages WHERE session_id = ? AND rowid {op} ?",
                (session_id, row["rowid"]),
            )
            conn.execute("UPDATE sessions SET updated_at = ? WHERE id = ?", (_utc_now(), session_id))
        return cur.rowcount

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

    def update_mcp_server(self, server_id: str, payload: McpServerUpdate) -> dict[str, Any] | None:
        existing = self.get_mcp_server(server_id)
        if existing is None:
            return None
        name = payload.name if payload.name is not None else existing["name"]
        transport = payload.transport if payload.transport is not None else existing["transport"]
        command = payload.command if payload.command is not None else existing["command"]
        args = payload.args if payload.args is not None else existing["args"]
        env = payload.env if payload.env is not None else existing["env"]
        url = payload.url if payload.url is not None else existing["url"]
        headers = payload.headers if payload.headers is not None else existing["headers"]
        enabled = payload.enabled if payload.enabled is not None else existing["enabled"]
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE mcp_servers
                SET name = ?, transport = ?, command = ?, args_json = ?, env_json = ?,
                    url = ?, headers_json = ?, enabled = ?
                WHERE id = ?
                """,
                (
                    name,
                    transport,
                    command,
                    json.dumps(args, ensure_ascii=False),
                    json.dumps(env, ensure_ascii=False),
                    url,
                    json.dumps(headers, ensure_ascii=False),
                    1 if enabled else 0,
                    server_id,
                ),
            )
            row = conn.execute("SELECT * FROM mcp_servers WHERE id = ?", (server_id,)).fetchone()
        return self._row_to_mcp(row) if row else None

    def delete_mcp_server(self, server_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM mcp_servers WHERE id = ?", (server_id,))
        return cur.rowcount > 0

    # ---- Provider Profiles ----
    def list_profiles(self) -> list[ProviderProfileResponse]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, name, base_url, api_key, default_model, created_at "
                "FROM provider_profiles ORDER BY created_at ASC"
            ).fetchall()
        return [ProviderProfileResponse(**dict(r)) for r in rows]

    def get_profile(self, profile_id: str) -> ProviderProfileResponse | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, name, base_url, api_key, default_model, created_at "
                "FROM provider_profiles WHERE id = ?",
                (profile_id,),
            ).fetchone()
        return ProviderProfileResponse(**dict(row)) if row else None

    def create_profile(self, payload: ProviderProfileCreate) -> ProviderProfileResponse:
        profile_id = str(uuid.uuid4())
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO provider_profiles (id, name, base_url, api_key, default_model, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    profile_id,
                    payload.name.strip(),
                    payload.base_url.strip(),
                    payload.api_key,
                    payload.default_model.strip(),
                    now,
                ),
            )
            row = conn.execute(
                "SELECT id, name, base_url, api_key, default_model, created_at "
                "FROM provider_profiles WHERE id = ?",
                (profile_id,),
            ).fetchone()
        return ProviderProfileResponse(**dict(row))

    def update_profile(
        self,
        profile_id: str,
        payload: ProviderProfileUpdate,
    ) -> ProviderProfileResponse | None:
        existing = self.get_profile(profile_id)
        if existing is None:
            return None
        name = payload.name.strip() if payload.name is not None else existing.name
        base_url = payload.base_url.strip() if payload.base_url is not None else existing.base_url
        api_key = payload.api_key if payload.api_key is not None else existing.api_key
        default_model = (
            payload.default_model.strip()
            if payload.default_model is not None
            else existing.default_model
        )
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE provider_profiles
                SET name = ?, base_url = ?, api_key = ?, default_model = ?
                WHERE id = ?
                """,
                (name, base_url, api_key, default_model, profile_id),
            )
            active_row = conn.execute(
                "SELECT value FROM settings WHERE key = 'active_profile_id'"
            ).fetchone()
            if active_row and json.loads(active_row["value"]) == profile_id:
                for k, v in (
                    ("base_url", base_url),
                    ("api_key", api_key),
                    ("model", default_model),
                ):
                    conn.execute(
                        "INSERT INTO settings (key, value) VALUES (?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (k, json.dumps(v)),
                    )
        return self.get_profile(profile_id)

    def delete_profile(self, profile_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM provider_profiles WHERE id = ?", (profile_id,))
            if cur.rowcount > 0:
                active_row = conn.execute(
                    "SELECT value FROM settings WHERE key = 'active_profile_id'"
                ).fetchone()
                if active_row and json.loads(active_row["value"]) == profile_id:
                    conn.execute(
                        "UPDATE settings SET value = 'null' WHERE key = 'active_profile_id'"
                    )
        return cur.rowcount > 0

    def activate_profile(self, profile_id: str, model_override: str | None = None) -> Settings | None:
        profile = self.get_profile(profile_id)
        if profile is None:
            return None
        chosen_model = (model_override or "").strip() or profile.default_model
        return self.update_settings(
            SettingsUpdate(
                base_url=profile.base_url,
                api_key=profile.api_key,
                model=chosen_model,
                active_profile_id=profile.id,
            )
        )

    # ---- Prompt Presets ----
    def list_presets(self) -> list[PromptPresetResponse]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, command, title, content, created_at FROM prompt_presets ORDER BY command ASC"
            ).fetchall()
        return [PromptPresetResponse(**dict(r)) for r in rows]

    def create_preset(self, payload: PromptPresetCreate) -> PromptPresetResponse:
        preset_id = str(uuid.uuid4())
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                "INSERT INTO prompt_presets (id, command, title, content, created_at) VALUES (?, ?, ?, ?, ?)",
                (preset_id, payload.command.strip(), payload.title.strip(), payload.content, now),
            )
            row = conn.execute(
                "SELECT id, command, title, content, created_at FROM prompt_presets WHERE id = ?",
                (preset_id,),
            ).fetchone()
        return PromptPresetResponse(**dict(row))

    def update_preset(
        self,
        preset_id: str,
        payload: PromptPresetUpdate,
    ) -> PromptPresetResponse | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT id, command, title, content, created_at FROM prompt_presets WHERE id = ?",
                (preset_id,),
            ).fetchone()
            if row is None:
                return None
            command = payload.command.strip() if payload.command is not None else row["command"]
            title = payload.title.strip() if payload.title is not None else row["title"]
            content = payload.content if payload.content is not None else row["content"]
            conn.execute(
                "UPDATE prompt_presets SET command = ?, title = ?, content = ? WHERE id = ?",
                (command, title, content, preset_id),
            )
            updated = conn.execute(
                "SELECT id, command, title, content, created_at FROM prompt_presets WHERE id = ?",
                (preset_id,),
            ).fetchone()
        return PromptPresetResponse(**dict(updated))

    def delete_preset(self, preset_id: str) -> bool:
        with self._connect() as conn:
            cur = conn.execute("DELETE FROM prompt_presets WHERE id = ?", (preset_id,))
        return cur.rowcount > 0

    # ---- File Checkpoints ----
    def add_checkpoint(
        self,
        tool_call_id: str,
        session_id: str,
        file_path: str,
        existed: bool,
        original_content: str,
    ) -> FileCheckpointResponse:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO file_checkpoints (
                    tool_call_id, session_id, file_path, existed, original_content, reverted, created_at
                ) VALUES (?, ?, ?, ?, ?, 0, ?)
                """,
                (tool_call_id, session_id, file_path, 1 if existed else 0, original_content, now),
            )
        return FileCheckpointResponse(
            tool_call_id=tool_call_id,
            session_id=session_id,
            file_path=file_path,
            existed=existed,
            reverted=False,
            created_at=now,
        )

    def list_checkpoints(self, session_id: str) -> list[FileCheckpointResponse]:
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT tool_call_id, session_id, file_path, existed, reverted, created_at
                FROM file_checkpoints
                WHERE session_id = ?
                ORDER BY created_at ASC
                """,
                (session_id,),
            ).fetchall()
        return [
            FileCheckpointResponse(
                tool_call_id=r["tool_call_id"],
                session_id=r["session_id"],
                file_path=r["file_path"],
                existed=bool(r["existed"]),
                reverted=bool(r["reverted"]),
                created_at=r["created_at"],
            )
            for r in rows
        ]

    def get_checkpoint_raw(self, tool_call_id: str) -> dict[str, Any] | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM file_checkpoints WHERE tool_call_id = ?",
                (tool_call_id,),
            ).fetchone()
        if row is None:
            return None
        return {
            "tool_call_id": row["tool_call_id"],
            "session_id": row["session_id"],
            "file_path": row["file_path"],
            "existed": bool(row["existed"]),
            "original_content": row["original_content"],
            "reverted": bool(row["reverted"]),
            "created_at": row["created_at"],
        }

    def mark_checkpoint_reverted(self, tool_call_id: str) -> FileCheckpointResponse | None:
        with self._connect() as conn:
            cur = conn.execute(
                "UPDATE file_checkpoints SET reverted = 1 WHERE tool_call_id = ?",
                (tool_call_id,),
            )
            if cur.rowcount == 0:
                return None
            row = conn.execute(
                "SELECT tool_call_id, session_id, file_path, existed, reverted, created_at "
                "FROM file_checkpoints WHERE tool_call_id = ?",
                (tool_call_id,),
            ).fetchone()
        return (
            FileCheckpointResponse(
                tool_call_id=row["tool_call_id"],
                session_id=row["session_id"],
                file_path=row["file_path"],
                existed=bool(row["existed"]),
                reverted=bool(row["reverted"]),
                created_at=row["created_at"],
            )
            if row
            else None
        )

    # ---- RAG Chunks ----
    def replace_rag_chunks(
        self,
        workspace_dir: str,
        chunks: list[dict[str, Any]],
    ) -> str:
        now = _utc_now()
        with self._connect() as conn:
            conn.execute("DELETE FROM rag_chunks WHERE workspace_dir = ?", (workspace_dir,))
            for ch in chunks:
                conn.execute(
                    """
                    INSERT INTO rag_chunks (
                        id, workspace_dir, file_path, chunk_index, content, vector_json, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(uuid.uuid4()),
                        workspace_dir,
                        ch["file_path"],
                        int(ch["chunk_index"]),
                        ch["content"],
                        json.dumps(ch["vector"]),
                        now,
                    ),
                )
        return now

    def list_rag_chunks(self, workspace_dir: str) -> list[dict[str, Any]]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT file_path, chunk_index, content, vector_json FROM rag_chunks WHERE workspace_dir = ?",
                (workspace_dir,),
            ).fetchall()
        return [
            {
                "file_path": r["file_path"],
                "chunk_index": r["chunk_index"],
                "content": r["content"],
                "vector": json.loads(r["vector_json"]),
            }
            for r in rows
        ]

    def get_rag_stats(self, workspace_dir: str) -> tuple[int, int, str | None]:
        with self._connect() as conn:
            row = conn.execute(
                """
                SELECT COUNT(DISTINCT file_path) AS file_count,
                       COUNT(*) AS chunk_count,
                       MAX(updated_at) AS updated_at
                FROM rag_chunks
                WHERE workspace_dir = ?
                """,
                (workspace_dir,),
            ).fetchone()
        if row is None:
            return 0, 0, None
        return int(row["file_count"] or 0), int(row["chunk_count"] or 0), row["updated_at"]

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
