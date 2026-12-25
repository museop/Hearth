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
   │     ├── ApprovalManager   ──▶ 대기 중 승인 Future + 세션별 허용 도구 맵
   │     └── AgentRunner       ──▶ 세션별 asyncio.Lock + OpenAICompatClient ──▶ Ollama / OpenAI 등
```

백엔드 의존성 조립은 `backend/app/state.py`의 `build_context()`에서 한 번에 이루어집니다. `create_app(db_path=..., client_factory=...)` 형태로 진입점을 열어 두어 테스트에서는 임시 SQLite 파일과 가짜 LLM 클라이언트를 그대로 주입할 수 있습니다.

## 에이전트 루프 동작 (`backend/app/agent/loop.py`)

채팅 전송(`POST /api/sessions/{session_id}/chat`)과 마지막 응답 재생성(`POST /api/sessions/{session_id}/regenerate`)은 모두 세션별 `asyncio.Lock`을 획득한 뒤 공통 `_run_assistant_loop()`를 실행합니다. 이미 실행 중인 세션에 중복 요청이 들어오면 라우터에서 `409 Conflict`를 반환합니다.

1. 채팅 전송 시 사용자 메시지(텍스트 및 `attachments`)를 DB에 저장하고 `user_message` 이벤트를 보냅니다. 재생성 시에는 마지막 `user` 메시지 이후의 응답/도구 메시지만 삭제하고 루프를 시작합니다.
2. 세션의 첫 메시지이고 제목이 기본값(`새 대화`)이면 메시지(또는 첫 첨부 파일명) 앞 42자를 따서 세션 제목을 자동 갱신합니다(`session_updated`).
3. 최대 `settings.max_steps`회까지 아래 루프를 반복합니다.
   - DB에서 해당 세션의 전체 메시지를 읽어 OpenAI `messages` 배열로 직렬화합니다.
     - 세션별 `system_prompt`가 있으면 전역 설정보다 우선 적용하고, 끝에 `workspace_dir` 경로를 덧붙입니다.
     - `enable_thinking=False`이고 모델명에 `qwen3`가 포함되면 시스템 프롬프트에 `/no_think` 힌트를 추가합니다.
     - 압축 요약 메시지(`role="system", status="compacted"`)는 `"Summary of earlier conversation:\n..."` 형태로 포함합니다.
     - 텍스트 첨부만 있는 `user` 메시지는 `<attached_file name="...">` 블록이 합쳐진 문자열로, 이미지 첨부가 포함된 경우에는 OpenAI 멀티모달 `content` 배열(`text` + `image_url` data URI)로 직렬화합니다.
   - `OpenAICompatClient.stream_chat()`으로 스트리밍 응답을 받으면서 `thinking_delta`와 `content_delta`를 즉시 전송합니다.
   - 스트림 종료 시 토큰 사용량(`usage`가 없으면 문자 수 기반 추정치)을 `sessions` 테이블에 기록하고 `usage` SSE 이벤트를 발행합니다.
   - 누적된 `content`, `thinking`, `tool_calls`를 `assistant` 메시지로 저장하고 `assistant_done`을 보냅니다.
   - `tool_calls`가 비어 있으면 `done` 이벤트를 보내고 턴을 종료합니다.
   - `tool_calls`가 있으면 각 도구를 순서대로 실행하고 결과를 `tool` 역할 메시지로 저장한 뒤 다음 루프로 넘깁니다.

## 추론(Thinking) 스트림 분리 및 제어 (`backend/app/llm/client.py`)

OpenAI 호환 서버마다 추론 텍스트를 내려주는 방식이 다릅니다.

- Ollama의 `qwen3:8b`, DeepSeek, vLLM 일부 설정은 `delta.reasoning` 또는 `delta.reasoning_content`(또는 Pydantic `model_extra`) 필드에 추론 토큰을 담아 보냅니다.
- 일부 프록시나 구버전 서버는 일반 `delta.content` 안에 `<think>...</think>` 태그를 섞어 보냅니다.

`OpenAICompatClient.stream_chat()`은 두 경우를 모두 처리합니다. `delta.content`는 `ThinkStreamParser`를 통과시키며, `<th` / `ink>`처럼 태그가 청크 경계에서 잘려 들어오는 경우 태그 접두사와 일치하는 꼬리 문자열은 버퍼에 보류했다가 다음 청크와 합쳐 판별합니다.

스트림 호출 시 `stream_options={"include_usage": True}`와(추론 비활성화 시) `extra_body={"think": False}`를 함께 전달하며, 이를 지원하지 않는 호환 서버에서 오류가 나면 해당 필드를 제거해 한 번 더 폴백 호출합니다.

## 사용자 승인(HITL), Diff 미리보기, 상태 복원

위험도가 `risky`로 분류된 도구(또는 `approval_mode == "always"`일 때 모든 도구) 중 해당 세션에서 아직 "항상 허용"되지 않은 도구는 실행 전에 멈춥니다.

1. `write_file`/`edit_file`의 경우 `preview_file_diff()`로 실행 전 unified diff(최대 300줄 / 12KB)를 계산합니다.
2. `ApprovalManager.create()`가 메타데이터(`tool_call_id`, `tool_name`, `arguments`, `diff_preview`)와 `asyncio.Future`를 등록합니다.
3. SSE로 `approval_required`를 보내고 `await future`로 대기합니다. 브라우저가 새로고침되더라도 `GET /api/sessions/{session_id}/pending`을 통해 실행 여부와 대기 중인 승인 목록을 그대로 복원할 수 있습니다.
4. 사용자가 `POST /api/approvals/{approval_id}`로 결정을 제출하면 `ApprovalManager.resolve()`가 `Future`를 풀어 루프를 재개합니다.
   - 승인 + `allow_for_session: true`: 해당 세션의 허용 도구 집합에 기록해 이후 같은 도구는 재질문 없이 실행합니다.
   - 거절: 도구를 실행하지 않고 거절 사유가 담긴 `tool` 메시지(`status="rejected"`)를 저장해 모델에 넘깁니다.

`POST /api/sessions/{session_id}/stop`이 호출되면 세션의 취소 `asyncio.Event`가 설정되고 대기 중인 승인 `Future`도 모두 거절 상태로 풀려 정리됩니다.

## 대화 요약(Compaction)

`POST /api/sessions/{session_id}/compact`는 최근 `keep_recent`(기본 4)개 메시지를 제외한 앞부분을 현재 활성 모델(`complete_text()`)로 요약합니다. 경계 지점이 `tool` 메시지에 걸리면 `assistant(tool_calls)`와 `tool` 결과 쌍이 분리되지 않도록 경계를 앞으로 보정한 뒤, 요약된 메시지들을 삭제하고 첫 메시지 타임스탬프 위치에 `role="system", status="compacted"` 요약 메시지를 삽입합니다.

## SQLite 스키마 (`backend/app/db.py`)

`sqlite3` 표준 라이브러리만 사용하며, 연결마다 `PRAGMA foreign_keys = ON`, `PRAGMA journal_mode = WAL`을 켜고 `threading.Lock`으로 쓰기 충돌을 막습니다. 기존 DB 파일에 새 컬럼이 없을 때는 기동 시 `PRAGMA table_info`를 확인해 `ALTER TABLE` 마이그레이션을 자동 수행합니다.

- `sessions`: `id`, `title`, `system_prompt`, `prompt_tokens`, `completion_tokens`, `created_at`, `updated_at`
- `messages`: `id`, `session_id` (FK, cascade delete), `role`, `content`, `thinking`, `tool_calls_json`, `attachments_json`, `tool_call_id`, `tool_name`, `status` (`done` | `error` | `rejected` | `cancelled` | `compacted`), `created_at`
- `settings`: `key`, `value` (JSON 문자열로 직렬화)
- `provider_profiles`: `id`, `name` (UNIQUE), `base_url`, `api_key`, `default_model`, `created_at`
- `prompt_presets`: `id`, `command` (UNIQUE), `title`, `content`, `created_at`
- `mcp_servers`: `id`, `name` (UNIQUE), `transport`, `command`, `args_json`, `env_json`, `url`, `headers_json`, `enabled`, `created_at`

## 현재 제약 사항

- `ApprovalManager`, 세션 락, 취소 이벤트는 프로세스 메모리에만 존재하므로 백엔드 프로세스가 재시작되면 진행 중이던 승인 요청과 세션 허용 목록은 초기화됩니다.
- 단일 사용자 로컬 도구 기준이라 별도 로그인 인증이나 CORS 제한을 두지 않았습니다. 외부 네트워크에 직접 노출할 용도는 아닙니다.
- 설정 및 MCP 조회 API는 현재 `api_key`, `env`, `headers` 값을 그대로 반환합니다.
