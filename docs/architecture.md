# 아키텍처

## 전체 구성

```text
Browser (React / Vite :5173)
   │  REST + POST SSE (/api/*)
   ▼
FastAPI Backend (:8000)
   ├── AppContext (app.state.ctx)
   │     ├── Database          ──▶ data/agent.db (SQLite, WAL)
   │     ├── ToolRegistry      ──▶ 내장 도구(local, web) + MCP 도구
   │     ├── McpManager        ──▶ 외부 MCP 서버 (stdio / http / sse)
   │     ├── ApprovalManager   ──▶ 승인 대기 중인 asyncio.Future 맵
   │     └── AgentRunner       ──▶ OpenAICompatClient ──▶ Ollama / OpenAI 등
```

백엔드 의존성 조립은 `backend/app/state.py`의 `build_context()`에서 한 번에 이루어집니다. `create_app(db_path=..., client_factory=...)` 형태로 진입점을 열어 두어 테스트에서는 임시 SQLite 파일과 가짜 LLM 클라이언트를 그대로 주입할 수 있습니다.

## 에이전트 루프 동작 (`backend/app/agent/loop.py`)

사용자가 채팅 메시지를 보내면 `POST /api/sessions/{session_id}/chat`이 `AgentRunner.run_turn()` 제너레이터를 SSE 응답으로 흘려보냅니다.

1. 사용자 메시지를 DB에 저장하고 `user_message` 이벤트를 보냅니다.
2. 세션의 첫 메시지이고 제목이 기본값(`새 대화`)이면 메시지 앞 42자를 따서 세션 제목을 자동 갱신합니다(`session_updated`).
3. 최대 `settings.max_steps`회까지 아래 루프를 반복합니다.
   - DB에서 해당 세션의 전체 메시지를 읽어 OpenAI `messages` 배열로 직렬화합니다. 시스템 프롬프트 끝에는 현재 `workspace_dir` 경로를 덧붙입니다.
   - `OpenAICompatClient.stream_chat()`으로 스트리밍 응답을 받으면서 `thinking_delta`와 `content_delta`를 즉시 클라이언트로 보냅니다.
   - 스트림이 끝나면 누적된 `content`, `thinking`, `tool_calls`를 `assistant` 메시지로 DB에 저장하고 `assistant_done`을 보냅니다.
   - `tool_calls`가 비어 있으면 `done` 이벤트를 보내고 턴을 종료합니다.
   - `tool_calls`가 있으면 각 도구를 순서대로 실행하고, 결과를 `tool` 역할 메시지로 DB에 저장한 뒤 다음 루프로 넘어가 모델에게 결과를 전달합니다.

## 추론(Thinking) 스트림 분리 (`backend/app/llm/client.py`)

OpenAI 호환 서버마다 추론 텍스트를 내려주는 방식이 다릅니다.

- Ollama의 `qwen3:8b`, DeepSeek, vLLM 일부 설정은 `delta.reasoning` 또는 `delta.reasoning_content`(때로는 Pydantic `model_extra`) 필드에 추론 토큰을 담아 보냅니다.
- 일부 프록시나 구버전 서버는 일반 `delta.content` 안에 `<think>...</think>` 태그를 섞어 보냅니다.

`OpenAICompatClient.stream_chat()`은 두 경우를 모두 처리합니다. `delta.content`는 `ThinkStreamParser`를 통과시키며, `<th` / `ink>`처럼 태그가 청크 경계에서 잘려 들어오는 경우를 대비해 태그 접두사와 일치하는 꼬리 문자열은 버퍼에 잠시 보류했다가 다음 청크와 합쳐 판별합니다.

## 사용자 승인(HITL)과 중단 흐름

위험도가 `risky`로 분류된 도구(또는 `approval_mode == "always"`일 때 모든 도구)는 실행 전에 멈춰서 사용자 결정을 기다립니다.

1. `AgentRunner`가 `ApprovalManager.create(session_id)`로 `approval_id`와 `asyncio.Future`를 만듭니다.
2. SSE로 `approval_required` 이벤트를 보낸 뒤 `await future`로 코루틴을 일시 정지합니다.
3. 브라우저의 `ToolCallCard`에서 사용자가 승인/거절 버튼을 누르면 `POST /api/approvals/{approval_id}`가 호출됩니다.
4. 라우터가 `ApprovalManager.resolve()`로 `Future`에 결과를 채워 넣으면 루프가 재개됩니다.
   - 승인 시: `tool_start` -> 도구 실행 -> `tool_result` 순으로 진행합니다.
   - 거절 시: 도구를 실행하지 않고 거절 사유가 담긴 `tool` 메시지(`status="rejected"`)를 DB에 저장해 모델에 넘깁니다. 모델은 거절 사실을 보고 대안을 제시하거나 중단할 수 있습니다.

생성 중 사용자가 중지 버튼을 눌러 `POST /api/sessions/{session_id}/stop`을 호출하면, 세션의 `asyncio.Event` 취소 플래그가 설정되고 대기 중인 승인 `Future`도 모두 거절 상태로 풀려 코루틴이 걸리지 않고 정리됩니다.

## SQLite 스키마 (`backend/app/db.py`)

로컬 단일 프로세스 사용을 전제로 `sqlite3` 표준 라이브러리만 사용합니다. 연결마다 `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`을 켜고 `threading.Lock`으로 쓰기 충돌을 막습니다.

- `sessions`: `id`, `title`, `created_at`, `updated_at`
- `messages`: `id`, `session_id` (FK, cascade delete), `role` (`system` | `user` | `assistant` | `tool`), `content`, `thinking`, `tool_calls_json`, `tool_call_id`, `tool_name`, `status` (`done` | `error` | `rejected` | `cancelled`), `created_at`
- `settings`: `key`, `value` (JSON 문자열로 직렬화)
- `mcp_servers`: `id`, `name` (UNIQUE), `transport`, `command`, `args_json`, `env_json`, `url`, `headers_json`, `enabled`, `created_at`

## 현재 프로토타입의 제약

- `ApprovalManager`와 취소 이벤트는 프로세스 메모리에만 존재하므로 백엔드가 재시작되면 진행 중이던 승인 요청은 사라집니다.
- 단일 사용자 로컬 도구 기준이라 인증이나 CORS 제한을 두지 않았습니다. 외부 네트워크에 노출할 용도는 아닙니다.
- 같은 세션에 동시에 두 개의 채팅 요청을 보내는 동시성 제어(세션별 락)는 아직 들어가 있지 않습니다. 프론트엔드에서 스트리밍 중 입력을 비활성화하는 수준으로만 막고 있습니다.
