# 프론트엔드 구조

프론트엔드는 Vite + React 19 + TypeScript + Tailwind CSS v4로 작성되어 있으며, 별도 전역 상태 라이브러리 없이 `App.tsx`에서 상태를 모아 하위 컴포넌트로 내려주는 구조입니다.

## 주요 파일과 역할

- `src/App.tsx`: 세션 목록, 현재 세션 메시지, 설정, 도구 목록, MCP 서버 상태, 스트리밍 임시 버퍼(`draft`), 실행 중 도구 집합(`runningToolIds`), 대기 중 승인 목록(`pendingApprovals`)을 관리합니다.
- `src/api/client.ts`:
  - `api`: REST 엔드포인트 래퍼. 오류 응답의 `detail` 필드를 꺼내 `Error`로 던집니다.
  - `streamChatTurn()`: `POST /api/sessions/{id}/chat` 응답 스트림을 `TextDecoder`로 읽어 `\n\n` 단위로 SSE 프레임을 분리하고 `onEvent(eventName, payload)` 콜백을 호출합니다.
- `src/types/index.ts`: 백엔드 Pydantic 모델 및 SSE 페이로드와 1:1로 대응하는 인터페이스 모음.

## 컴포넌트 구성 (`src/components/`)

- `Sidebar.tsx`: 좌측 세션 목록. 새 대화 생성, 인라인 제목 편집, 삭제 기능을 제공하고 하단에 MCP 연결 개수와 설정 모달 버튼을 둡니다.
- `MessageBubble.tsx`:
  - `user` 메시지는 우측 말풍선으로 표시합니다.
  - `assistant` 메시지는 추론 블록(`ThinkingBlock`) -> 마크다운 본문(`react-markdown` + `remark-gfm` + `rehype-highlight`) -> 도구 호출 카드(`ToolCallCard`) 순서로 렌더링합니다.
  - `tool`, `system` 메시지는 타임라인에 독립 말풍선으로 그리지 않고, 대응하는 `assistant` 메시지의 `ToolCallCard` 안에 결과 영역으로 합쳐서 보여줍니다.
- `ThinkingBlock.tsx`: Qwen3 등의 추론 텍스트를 접거나 펼치는 패널. 스트리밍 중에는 자동으로 열린 상태로 표시하고, 응답이 확정되어 메시지 목록으로 넘어가면 기본 접힘 상태로 바뀝니다.
- `ToolCallCard.tsx`: 도구 이름, JSON 인자, 상태 배지(`승인 필요` / `실행 중` / `완료` / `거절됨` / `오류`), 실행 결과를 보여줍니다. `pendingApproval`이 전달되면 거절 사유 입력칸과 `승인 후 실행` / `거절` 버튼이 인라인으로 열립니다.
- `SettingsModal.tsx`: Ollama / OpenAI / OpenRouter 프리셋 버튼, Base URL·API Key·모델 입력, `/api/models` 호출을 통한 모델 드롭다운 로딩, `workspace_dir`, 승인 정책, `max_steps`, `temperature`, 시스템 프롬프트 편집 및 현재 활성 도구 목록 확인.
- `McpModal.tsx`: 등록된 MCP 서버의 연결 상태와 노출된 도구 목록 확인, 재연결·삭제, 새 서버(`stdio` / `http` / `sse`) 추가 폼.

## 스트리밍 상태가 화면에 반영되는 방식

1. `assistant_start`가 오면 `draft`를 `{ thinking: '', content: '', isThinking: false }`로 초기화해 타임라인 맨 아래에 임시 응답 말풍선을 띄웁니다.
2. `thinking_delta`와 `content_delta`가 들어올 때마다 `draft`에 문자열을 이어 붙입니다.
3. `assistant_done`이 오면 `draft`를 비우고, DB에 저장된 확정 `Message` 객체를 `messages` 배열에 추가합니다.
4. 이어서 도구가 실행될 때는 `messages`에 이미 들어간 `assistant` 메시지의 `tool_calls` 항목이 `pendingApprovalsByToolId`, `runningToolIds`, `toolResultsById` 맵과 매칭되면서 카드 상태가 `승인 필요` -> `실행 중` -> `완료` 순으로 바뀝니다.
5. 페이지를 새로고침하면 `GET /api/sessions/{id}/messages`로 받아온 `tool` 메시지들이 같은 `toolResultsById` 맵으로 매칭되므로, 실시간 화면과 동일한 구조로 히스토리가 복원됩니다.

## 입력 및 중단 처리

- `Enter`로 전송, `Shift+Enter`로 줄바꿈합니다. 한국어 IME 조합 중 오전송을 막기 위해 `e.nativeEvent.isComposing`을 확인합니다.
- 스트리밍 중 중지 버튼을 누르면 `POST /api/sessions/{id}/stop`으로 백엔드 루프를 먼저 중단시키고, 동시에 `AbortController.abort()`로 브라우저 fetch 스트림을 끊습니다.
- 스트리밍 중에는 다른 세션으로 전환되지 않도록 막아 두었습니다.

## 개발 서버와 빌드

- `vite.config.ts`에서 `127.0.0.1:5173`으로 개발 서버를 띄우고 `/api` 경로를 `http://127.0.0.1:8000`으로 프록시합니다.
- 스타일은 Tailwind CSS v4(`@tailwindcss/vite`)와 `highlight.js/styles/github-dark.css`를 사용하며, 마크다운 타이포그래피는 `src/index.css`의 `.markdown-body` 클래스에 정의되어 있습니다.
- 프로덕션 번들 검증: `frontend/`에서 `npm run build` (`tsc -b && vite build`).
