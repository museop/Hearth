# Hearth 문서

`Hearth`는 브라우저에서 채팅 형태로 로컬 파일·셸·웹·RAG·MCP 도구를 다루는 개인용 AI 에이전트 프로젝트입니다. 백엔드가 OpenAI Chat Completions 호환 API(`base_url`, `api_key`, `model`)로 모델과 통신하므로 로컬 Ollama뿐 아니라 OpenAI, OpenRouter, vLLM 등으로 바로 전환해 쓸 수 있습니다.

## 문서 구성

- [architecture.md](./architecture.md): 디렉터리 구조, 요청 흐름, 에이전트 루프, 승인·체크포인트·압축 동작, SQLite 스키마
- [api-and-sse.md](./api-and-sse.md): 백엔드 REST API 목록(Ollama·RAG·체크포인트·MCP 포함)과 채팅 스트리밍 SSE 이벤트 규격
- [tools-and-mcp.md](./tools-and-mcp.md): 내장 도구(로컬/웹/RAG), 워크스페이스 경계 제한 및 `.hearth.md` 지침 로드, 도구 토글·승인 정책, MCP Tools/Prompts/Resources 연동
- [frontend.md](./frontend.md): React UI 컴포넌트 구조, 상태 관리, SSE·첨부·슬래시 명령어·테스트 구성

## 디렉터리 한눈에 보기

```text
my-agent/
├── .github/
│   ├── ISSUE_TEMPLATE/      # 버그 리포트 / 기능 제안 폼
│   ├── PULL_REQUEST_TEMPLATE.md
│   ├── dependabot.yml       # uv, npm, github-actions 주간 업데이트 PR
│   └── workflows/           # ci.yml (pytest, tsc/vitest/vite, docs, dev.sh), security.yml, pages.yml
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI 앱 생성 및 lifespan(MCP 연결/종료)
│   │   ├── state.py         # AppContext 조립 (DB, ToolRegistry, ApprovalManager, McpManager, RagService, AgentRunner)
│   │   ├── config.py        # 기본 설정값, DB 경로, 기본 시스템 프롬프트
│   │   ├── security.py      # API 키 및 MCP env/headers 시크릿 마스킹·보존 유틸리티
│   │   ├── db.py            # SQLite 래퍼 (sessions, messages, file_checkpoints, rag_chunks, settings, mcp_servers, provider_profiles, prompt_presets)
│   │   ├── schemas.py       # 요청/응답 Pydantic 모델
│   │   ├── llm/             # OpenAI 호환 스트리밍·임베딩 클라이언트, <think> 파서, usage 수집
│   │   ├── agent/           # ReAct 루프, 세션 락, 대화 압축, 도구 승인 대기열
│   │   ├── rag/             # 워크스페이스 문서 청킹, 로컬 임베딩 인덱싱, 코사인 유사도 검색
│   │   ├── tools/           # 로컬 파일/셸 도구(경계 제한·diff·체크포인트·실시간 스트리밍), 웹 도구, 통합 레지스트리
│   │   ├── mcp/             # MCP 클라이언트 연결 관리 (stdio / http / sse, Tools / Prompts / Resources)
│   │   └── routers/         # sessions, chat(체크포인트 포함), settings(profiles/presets/rag/workspace 포함), ollama, mcp API 라우터
│   ├── tests/               # pytest 단위·통합 테스트
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   │   ├── App.tsx          # 전체 화면 레이아웃, 스트리밍/첨부/슬래시 자동완성/체크포인트/상태 복원 조율
│   │   ├── api/client.ts    # REST 호출 및 POST 기반 SSE 리더 (+ client.test.ts)
│   │   ├── types/index.ts   # 백엔드 스키마에 대응하는 타입 정의
│   │   ├── test/setup.ts    # Vitest + Testing Library jsdom 설정
│   │   └── components/      # Sidebar, MessageBubble, ThinkingBlock, ToolCallCard, SettingsModal, SessionPromptModal, McpModal
│   ├── vite.config.ts       # /api -> 127.0.0.1:8000 개발 프록시
│   ├── vitest.config.ts     # Vitest 테스트 설정
│   └── package.json
├── data/                    # 로컬 SQLite DB 파일 (git 추적 제외)
├── docs/                    # VitePress + Mermaid 기반 GitHub Pages 문서
├── LICENSE                  # MIT License
└── dev.sh                   # 백엔드(8000) + 프론트엔드(5173) 동시 실행 스크립트
```

## 기본 환경값

처음 실행하면 `data/agent.db`가 자동으로 생성되고 아래 기본값이 `settings` 테이블에 들어갑니다. 동시에 초기 프로바이더 프로필(`Ollama (로컬)`)과 기본 슬래시 프리셋 3종(`/review`, `/summarize`, `/translate`)이 시딩됩니다.

- `base_url`: `http://127.0.0.1:11434/v1` (환경변수 `HEARTH_BASE_URL`로 초기값 변경 가능)
- `api_key`: `ollama` (`HEARTH_API_KEY`)
- `model`: `qwen3:8b` (`HEARTH_MODEL`)
- `embedding_model`: `nomic-embed-text` (`HEARTH_EMBEDDING_MODEL`)
- `workspace_dir`: 프로젝트 루트 경로
- `restrict_to_workspace`: `true`
- `load_workspace_instructions`: `true`
- `approval_mode`: `risky_only`
- `disabled_tools`: `[]`
- `max_steps`: `15`
- `temperature`: `0.7`
