# 프론트엔드 구조

프론트엔드는 Vite + React 19 + TypeScript 7 + Tailwind CSS v4로 작성되어 있으며, 별도 전역 상태 라이브러리 없이 `App.tsx`에서 상태를 모아 하위 컴포넌트로 내려주는 구조입니다.

## 주요 파일과 역할

- `src/App.tsx`: 세션 목록·검색어, 메시지, 설정, 프로바이더 프로필, 슬래시 프리셋, 도구 목록, MCP 서버 상태, 첨부 파일 버퍼, 추론 토글(`enableThinking`), 스트리밍 임시 버퍼(`draft`), 실행 중 도구 집합(`runningToolIds`), 대기 중 승인 목록(`pendingApprovals`)을 관리합니다.
- `src/api/client.ts`:
  - `api`: REST 엔드포인트 래퍼. 오류 응답의 `detail` 필드를 꺼내 `Error`로 던집니다.
  - `streamChatTurn()` / `streamRegenerateTurn()`: 공통 `consumeSseResponse()`로 응답 스트림을 `\n\n` 단위 SSE 프레임으로 파싱해 콜백을 호출합니다.
- `src/types/index.ts`: 백엔드 Pydantic 모델 및 SSE 페이로드와 대응하는 타입 모음.

## 컴포넌트 구성 (`src/components/`)

- `Sidebar.tsx`: 좌측 세션 목록. 디바운스 대화 검색창(`GET /api/sessions?q=...`), 새 대화 생성, 인라인 제목 편집, 삭제, MCP 연결 개수 및 설정 모달 버튼을 제공합니다.
- `MessageBubble.tsx`:
  - `system` (`status="compacted"`): 접기/펼치기 가능한 "이전 대화 요약 (압축됨)" 카드로 렌더링합니다.
  - `user`: 첨부 이미지 썸네일·텍스트 파일 칩과 본문을 표시하며, hover 시 인라인 수정 후 재전송 버튼을 제공합니다.
  - `assistant`: 추론 블록(`ThinkingBlock`) -> 마크다운 본문(`react-markdown` + `remark-gfm` + `rehype-highlight`, 코드 블록 우측 상단 원클릭 복사 버튼 포함) -> 도구 호출 카드(`ToolCallCard`) 순서로 렌더링합니다. 마지막 응답에는 재생성 버튼이 표시됩니다.
  - `tool` 메시지는 타임라인에 독립 말풍선으로 그리지 않고, 대응하는 `assistant` 메시지의 `ToolCallCard` 안에 결과 영역으로 합쳐서 보여줍니다.
- `ThinkingBlock.tsx`: Qwen3 등의 추론 텍스트를 접거나 펼치는 패널. 스트리밍 중에는 자동으로 열려 있고, 응답 확정 후에는 기본 접힘 상태로 전환됩니다.
- `ToolCallCard.tsx`: 도구 이름, JSON 인자, 상태 배지(`승인 필요` / `실행 중` / `완료` / `거절됨` / `오류`), 실행 결과를 보여줍니다. `pendingApproval`이 있을 때 `diff_preview`가 함께 오면 추가(`+`)/삭제(`-`)/청크 헤더(`@@`) 색상으로 Diff를 표시하고 `승인 후 실행`, `이 세션에서 항상 허용`, `거절` 버튼을 노출합니다.
- `SettingsModal.tsx`: 저장된 프로바이더 프로필 전환·생성·삭제, Base URL·API Key·모델 조회(`/api/models`), `workspace_dir` 및 경계 제한 체크박스, 승인 정책, `max_steps`, `temperature`, 시스템 프롬프트, 슬래시 프롬프트 프리셋 관리, 활성 도구 목록을 제공합니다.
- `McpModal.tsx`: 등록된 MCP 서버 상태 확인, 활성/비활성 토글, 인라인 수정, 재연결·삭제, `env`/`headers` 키-값 입력(기본 마스킹 + 표시 토글)을 지원합니다.

## 헤더, 입력창, 스트리밍 동작

- **상단 헤더**: 세션 제목, 대화 내보내기(`MD` / `JSON`), 현재 세션 토큰 수 표시 및 대화 압축(`압축`) 버튼, 프로바이더 프로필·모델 빠른 전환 드롭다운(모델 목록 새로고침 포함), 현재 승인 정책 배지를 표시합니다.
- **입력창**:
  - `Enter`로 전송, `Shift+Enter`로 줄바꿈합니다(`e.nativeEvent.isComposing`으로 한국어 IME 조합 중 오전송 방지).
  - `/`로 시작해 입력하면 일치하는 프롬프트 프리셋 팝업이 뜨고 클릭·`Tab`·`Enter`로 템플릿을 삽입할 수 있습니다.
  - 파일 선택 버튼, 채팅 영역 드래그&드롭, 클립보드 이미지 붙여넣기로 텍스트(최대 150KB)·이미지(최대 8MB)를 첨부할 수 있습니다.
  - `Think ON / OFF` 버튼으로 요청별 추론 모드를 전환하며 선택 상태는 `localStorage`에 유지됩니다.
- **스트리밍과 새로고침 복원**:
  - `runStream()`이 `assistant_start` -> `thinking_delta`/`content_delta` -> `usage` -> `assistant_done` -> `approval_required`/`tool_start`/`tool_result` -> `done` 이벤트를 순차 반영합니다.
  - 세션 진입 또는 페이지 새로고침 시 `GET /api/sessions/{id}/messages`와 `GET /api/sessions/{id}/pending`을 함께 호출해, 백그라운드에서 대기 중인 승인 카드가 있으면 즉시 화면에 복원하고 상태 새로고침/중단 배너를 띄웁니다.

## 개발 서버와 빌드

- `vite.config.ts`에서 `127.0.0.1:5173`으로 개발 서버를 띄우고 `/api` 경로를 `http://127.0.0.1:8000`으로 프록시합니다.
- 스타일은 Tailwind CSS v4(`@tailwindcss/vite`)와 `highlight.js/styles/github-dark.css`를 사용하며, 마크다운 타이포그래피는 `src/index.css`의 `.markdown-body` 클래스에 정의되어 있습니다.
- 프로덕션 번들 검증: `frontend/`에서 `npm run build` (`tsc -b && vite build`).
