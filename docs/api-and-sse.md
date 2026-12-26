# REST API 및 SSE 규격

모든 API는 `/api` 접두사 아래에 있으며, 개발 환경에서는 Vite 프록시가 `http://127.0.0.1:5173/api/*` 요청을 백엔드 `http://127.0.0.1:8000`으로 넘깁니다.

## REST 엔드포인트

### 상태, 설정, 모델, 도구 및 RAG

| 메서드 | 경로 | 설명 |
| :--- | :--- | :--- |
| `GET` | `/api/health` | 서버 상태 확인 (`{"status": "ok"}`) |
| `GET` | `/api/settings` | 현재 저장된 설정 조회 (`api_key` 마스킹 + `has_api_key`, `disabled_tools`, `load_workspace_instructions`, `embedding_model` 포함) |
| `PUT` | `/api/settings` | 설정 부분 수정 (`active_profile_id: null` 초기화 지원, 마스킹된 `api_key` 전달 시 기존 키 유지) |
| `GET` | `/api/models` | 업스트림 `/v1/models` 조회. 쿼리 `base_url`, `api_key`로 저장 전 테스트 가능(마스킹 키 전달 시 저장된 키 사용) |
| `GET` | `/api/tools` | 내장 도구 + 연결된 MCP 도구 목록 조회 (`enabled` 상태 포함) |
| `GET` | `/api/workspace/instructions` | 현재 워크스페이스에서 감지된 지침 파일(`.hearth.md` / `HEARTH.md` / `AGENTS.md`) 이름·글자 수·활성 여부 조회 |
| `GET` | `/api/rag/status` | 현재 워크스페이스 RAG 인덱스 상태(임베딩 모델, 인덱싱된 파일/청크 수, 갱신 시각) 조회 |
| `POST` | `/api/rag/index` | 현재 워크스페이스의 텍스트·코드 문서를 청킹·임베딩하여 SQLite `rag_chunks` 재구축 |

### Ollama 런타임 제어

| 메서드 | 경로 | 설명 |
| :--- | :--- | :--- |
| `GET` | `/api/ollama/ps` | 설정된 `base_url`의 Ollama 호스트에서 실행 중인 모델 목록·VRAM 사용량·만료 시각 조회 |
| `POST` | `/api/ollama/preload` | 지정 모델을 Ollama 메모리에 프리로드 (`{"model": "qwen3:8b", "keep_alive": "15m"}`) |
| `POST` | `/api/ollama/unload` | 지정 모델을 Ollama 메모리에서 즉시 언로드 (`{"model": "qwen3:8b"}`, `keep_alive: 0`) |

### 프로바이더 프로필 및 프롬프트 프리셋

| 메서드 | 경로 | 설명 |
| :--- | :--- | :--- |
| `GET` | `/api/profiles` | 저장된 프로바이더 프로필 목록 (`api_key` 마스킹 + `has_api_key`) |
| `POST` | `/api/profiles` | 새 프로필 생성 (이름 중복 시 `409`, 마스킹 키 전달 시 현재 설정 키 재사용) |
| `PUT` | `/api/profiles/{profile_id}` | 프로필 수정 (현재 활성 프로필이면 `settings`에도 동기화, 마스킹 키는 기존 값 유지) |
| `DELETE` | `/api/profiles/{profile_id}` | 프로필 삭제 (활성 프로필이면 `active_profile_id`를 `null`로 정리) |
| `POST` | `/api/profiles/{profile_id}/activate` | 프로필 활성화 (`{"model": "..."}`로 모델 오버라이드 가능) |
| `GET` | `/api/presets` | 저장된 `/` 슬래시 프롬프트 프리셋 목록 |
| `POST` | `/api/presets` | 새 프리셋 생성 (`command` 중복 시 `409`) |
| `PUT` | `/api/presets/{preset_id}` | 프리셋 수정 |
| `DELETE` | `/api/presets/{preset_id}` | 프리셋 삭제 |

### 세션 및 메시지

| 메서드 | 경로 | 설명 |
| :--- | :--- | :--- |
| `GET` | `/api/sessions` | 최근 수정순 세션 목록. `?q=` 쿼리로 제목 및 메시지 본문 검색 지원 |
| `POST` | `/api/sessions` | 새 세션 생성 (`{"title": "새 대화"}`) |
| `PATCH` | `/api/sessions/{session_id}` | 세션 제목(`title`) 또는 세션별 `system_prompt` 수정 |
| `DELETE` | `/api/sessions/{session_id}` | 실행 중인 턴 중단 및 세션 허용 도구 정리 후 세션·메시지·체크포인트 삭제 |
| `GET` | `/api/sessions/{session_id}/messages` | 세션 전체 메시지 시간순 조회 (`attachments` 포함) |
| `GET` | `/api/sessions/{session_id}/pending` | 세션 실행 여부(`running`) 및 대기 중인 승인 목록(`pending_approvals`) 조회 |
| `POST` | `/api/sessions/{session_id}/truncate` | 특정 `message_id`부터 이후 메시지 삭제 (`{"message_id": "...", "inclusive": true}`) |
| `POST` | `/api/sessions/{session_id}/compact` | 오래된 대화 요약 압축 (`{"keep_recent": 4}`) |
| `GET` | `/api/sessions/{session_id}/export` | 대화 다운로드 (`?format=markdown` 또는 `?format=json`) |

### 채팅 실행, 승인 및 파일 체크포인트

| 메서드 | 경로 | 설명 |
| :--- | :--- | :--- |
| `POST` | `/api/sessions/{session_id}/chat` | 메시지·첨부 파일 전송 및 SSE 스트리밍 (`{"content", "attachments", "enable_thinking"}`). 이미 실행 중이면 `409` |
| `POST` | `/api/sessions/{session_id}/regenerate` | 마지막 `user` 메시지 기준 응답 재생성 SSE (`{"enable_thinking": true}`). 이미 실행 중이면 `409` |
| `POST` | `/api/sessions/{session_id}/stop` | 진행 중인 생성 및 대기 중 승인 중단 |
| `POST` | `/api/approvals/{approval_id}` | 도구 실행 승인/거절 (`{"approved": true, "reason": "", "allow_for_session": false}`) |
| `GET` | `/api/sessions/{session_id}/checkpoints` | 세션 내 `write_file`/`edit_file` 실행 시 기록된 파일 스냅샷 체크포인트 목록 조회 |
| `POST` | `/api/checkpoints/{tool_call_id}/revert` | 해당 `tool_call_id` 실행 이전 상태로 파일 복원(신규 생성 파일이었으면 삭제) |

### MCP 서버, 프롬프트 및 리소스 관리

| 메서드 | 경로 | 설명 |
| :--- | :--- | :--- |
| `GET` | `/api/mcp/servers` | 등록된 MCP 서버 목록, 연결 상태, 오류, 발견된 `tools`/`prompts`/`resources` 목록 (`env`/`headers` 마스킹) |
| `POST` | `/api/mcp/servers` | MCP 서버 등록 및 즉시 연결 시도 (`enabled=true`일 때) |
| `PUT` | `/api/mcp/servers/{server_id}` | 서버 설정 수정 후 자동 재연결 또는 연결 해제 (마스킹된 `env`/`headers` 항목은 기존 값 유지) |
| `DELETE` | `/api/mcp/servers/{server_id}` | 연결 해제 후 서버 삭제 |
| `POST` | `/api/mcp/servers/{server_id}/reconnect` | 기존 연결을 닫고 재연결 및 Tools/Prompts/Resources 재탐색 |
| `GET` | `/api/mcp/prompts` | 연결된 모든 MCP 서버의 프롬프트 목록 조회 |
| `POST` | `/api/mcp/servers/{server_id}/prompts/{prompt_name}` | 지정 MCP 프롬프트 렌더링 (`{"arguments": {...}}` -> `{"text": "..."}`) |
| `GET` | `/api/mcp/resources` | 연결된 모든 MCP 서버의 리소스 URI 목록 조회 |
| `POST` | `/api/mcp/servers/{server_id}/resources/read` | 지정 MCP 리소스 본문 읽기 (`{"uri": "..."}` -> `{"uri", "content"}`) |

---

## 채팅 SSE 이벤트 형식

`POST /api/sessions/{session_id}/chat`과 `/regenerate`는 `Content-Type: text/event-stream`으로 아래 형식의 프레임을 전송합니다.

```text
event: <event_name>
data: <json_payload>

```

브라우저의 기본 `EventSource`는 `GET`만 지원하므로, 프론트엔드에서는 `fetch()` + `ReadableStream`으로 프레임을 직접 파싱합니다(`frontend/src/api/client.ts`).

### 이벤트 목록

| 이벤트 | payload 주요 필드 | 시점 |
| :--- | :--- | :--- |
| `user_message` | `message` | 사용자 메시지가 DB에 저장된 직후 |
| `session_updated` | `session` | 첫 메시지로 세션 제목이 자동 생성되었을 때 |
| `assistant_start` | `step` (1부터 시작) | 에이전트 루프의 각 LLM 호출 시작 시 |
| `thinking_delta` | `delta` | 추론 토큰 조각이 도착할 때마다 |
| `content_delta` | `delta` | 일반 응답 텍스트 조각이 도착할 때마다 |
| `usage` | `prompt_tokens`, `completion_tokens`, `total_tokens`, `estimated` | 각 LLM 스트림 종료 직후 토큰 사용량(또는 추정치) |
| `assistant_done` | `message` | 한 번의 LLM 응답이 끝나 DB에 저장되었을 때 (`tool_calls` 포함) |
| `approval_required` | `approval_id`, `tool_call_id`, `tool_name`, `arguments`, `diff_preview` | 승인 대상 도구 실행 직전 |
| `approval_resolved` | `approval_id`, `tool_call_id`, `tool_name`, `approved`, `reason`, `allow_for_session` | 사용자가 승인 또는 거절을 제출했을 때 |
| `tool_start` | `tool_call_id`, `tool_name`, `arguments` | 도구 실행 시작 시 |
| `tool_output_delta` | `tool_call_id`, `tool_name`, `stream` (`stdout`/`stderr`), `delta` | `run_shell` 등 스트리밍 지원 도구가 실행 중 출력을 내보낼 때마다 |
| `tool_result` | `message` | 도구 실행 완료(또는 거절/오류) 후 `tool` 메시지가 저장되었을 때 |
| `error` | `message` | 업스트림 호출 실패, 최대 스텝 초과 등 예외 발생 시 |
| `done` | `cancelled` (boolean) | 턴이 정상 종료되거나 사용자 요청으로 중단되었을 때 |

### 실제 도구 호출 턴의 이벤트 순서 예시

위험 도구(`edit_file` 또는 `run_shell`)가 호출되어 승인 후 실행되는 흐름입니다.

```mermaid
sequenceDiagram
    participant Client as 브라우저
    participant Server as FastAPI SSE

    Client->>Server: POST /api/sessions/{id}/chat
    Server-->>Client: user_message
    Server-->>Client: assistant_start (step: 1)
    Server-->>Client: thinking_delta (반복)
    Server-->>Client: usage
    Server-->>Client: assistant_done (tool_calls: [run_shell])
    Server-->>Client: approval_required
    Client->>Server: POST /api/approvals/{approval_id}
    Server-->>Client: approval_resolved (approved: true)
    Server-->>Client: tool_start
    Server-->>Client: tool_output_delta (실행 중 실시간 반복)
    Server-->>Client: tool_result
    Server-->>Client: assistant_start (step: 2)
    Server-->>Client: thinking_delta / content_delta (반복)
    Server-->>Client: usage
    Server-->>Client: assistant_done (tool_calls: [])
    Server-->>Client: done (cancelled: false)
```

거절되면 `tool_start` 없이 바로 `tool_result`(`status: "rejected"`)가 전송되고 다음 스텝으로 넘어갑니다.
