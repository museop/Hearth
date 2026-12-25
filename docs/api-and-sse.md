# REST API 및 SSE 규격

모든 API는 `/api` 접두사 아래에 있으며, 개발 환경에서는 Vite 프록시가 `http://127.0.0.1:5173/api/*` 요청을 백엔드 `http://127.0.0.1:8000`으로 넘깁니다.

## REST 엔드포인트

### 상태 및 설정

| 메서드 | 경로 | 설명 |
| :--- | :--- | :--- |
| `GET` | `/api/health` | 서버 상태 확인 (`{"status": "ok"}`) |
| `GET` | `/api/settings` | 현재 저장된 설정 조회 |
| `PUT` | `/api/settings` | 설정 부분 수정 (`SettingsUpdate`의 non-null 필드만 반영) |
| `GET` | `/api/models` | 업스트림 `/v1/models` 조회. 쿼리 파라미터 `base_url`, `api_key`로 저장 전 주소 테스트 가능 |
| `GET` | `/api/tools` | 현재 활성화된 내장 도구 + 연결된 MCP 도구 목록 조회 |

### 세션 및 메시지

| 메서드 | 경로 | 설명 |
| :--- | :--- | :--- |
| `GET` | `/api/sessions` | 최근 수정순(`updated_at DESC`) 세션 목록 |
| `POST` | `/api/sessions` | 새 세션 생성 (`{"title": "새 대화"}`) |
| `PATCH` | `/api/sessions/{session_id}` | 세션 제목 변경 |
| `DELETE` | `/api/sessions/{session_id}` | 실행 중인 턴 중단 후 세션 및 하위 메시지 삭제 |
| `GET` | `/api/sessions/{session_id}/messages` | 세션의 전체 메시지 시간순 조회 |

### 채팅 실행 및 승인

| 메서드 | 경로 | 설명 |
| :--- | :--- | :--- |
| `POST` | `/api/sessions/{session_id}/chat` | 사용자 메시지를 보내고 에이전트 턴을 SSE로 스트리밍 (`{"content": "..."}`) |
| `POST` | `/api/sessions/{session_id}/stop` | 해당 세션에서 진행 중인 생성/승인 대기 중단 |
| `POST` | `/api/approvals/{approval_id}` | 대기 중인 도구 실행 승인 또는 거절 (`{"approved": true, "reason": ""}`) |

### MCP 서버 관리

| 메서드 | 경로 | 설명 |
| :--- | :--- | :--- |
| `GET` | `/api/mcp/servers` | 등록된 MCP 서버 목록, 연결 여부, 에러 메시지, 발견된 도구 목록 |
| `POST` | `/api/mcp/servers` | MCP 서버 등록 및 즉시 연결 시도 (`enabled=true`일 때) |
| `DELETE` | `/api/mcp/servers/{server_id}` | 연결 해제 후 서버 설정 삭제 |
| `POST` | `/api/mcp/servers/{server_id}/reconnect` | 기존 연결을 닫고 재연결 및 도구 재탐색 |

---

## 채팅 SSE 이벤트 형식

`POST /api/sessions/{session_id}/chat`은 `Content-Type: text/event-stream`으로 아래 형식의 프레임을 전송합니다.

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
| `assistant_done` | `message` | 한 번의 LLM 응답이 끝나 DB에 저장되었을 때 (`tool_calls` 포함) |
| `approval_required` | `approval_id`, `tool_call_id`, `tool_name`, `arguments` | 승인 대상 도구 실행 직전 |
| `approval_resolved` | `approval_id`, `tool_call_id`, `approved`, `reason` | 사용자가 승인 또는 거절을 제출했을 때 |
| `tool_start` | `tool_call_id`, `tool_name`, `arguments` | 도구 실행 시작 시 |
| `tool_result` | `message` | 도구 실행 완료(또는 거절/오류) 후 `tool` 메시지가 저장되었을 때 |
| `error` | `message` | 업스트림 호출 실패, 최대 스텝 초과 등 예외 발생 시 |
| `done` | `cancelled` (boolean) | 턴이 정상 종료되거나 사용자 요청으로 중단되었을 때 |

### 실제 도구 호출 턴의 이벤트 순서 예시

안전한 도구(`list_directory`)가 한 번 호출되는 경우:

```text
user_message
-> session_updated (첫 메시지인 경우)
-> assistant_start (step: 1)
-> thinking_delta ... (반복)
-> assistant_done (tool_calls: [list_directory])
-> tool_start
-> tool_result
-> assistant_start (step: 2)
-> thinking_delta ...
-> content_delta ... (반복)
-> assistant_done (tool_calls: [])
-> done (cancelled: false)
```

위험 도구(`write_file`)가 호출되면 `assistant_done`과 `tool_start` 사이에 `approval_required` -> `approval_resolved`가 끼어듭니다. 거절되면 `tool_start` 없이 바로 `tool_result`(`status: "rejected"`)가 전송되고 다음 스텝으로 넘어갑니다.
