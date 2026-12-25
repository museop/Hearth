# Hearth 문서

`Hearth`는 브라우저에서 채팅 형태로 로컬 파일·셸·웹·MCP 도구를 다루는 개인용 AI 에이전트 프로젝트입니다. 백엔드가 OpenAI Chat Completions 호환 API(`base_url`, `api_key`, `model`)로 모델과 통신하므로 로컬 Ollama뿐 아니라 OpenAI, OpenRouter, vLLM 등으로 바로 전환해 쓸 수 있습니다.

## 문서 구성

- [architecture.md](./architecture.md): 디렉터리 구조, 요청 흐름, 에이전트 루프, 승인 대기 메커니즘, SQLite 스키마
- [api-and-sse.md](./api-and-sse.md): 백엔드 REST API 목록과 채팅 스트리밍 SSE 이벤트 규격
- [tools-and-mcp.md](./tools-and-mcp.md): 내장 도구(로컬/웹) 목록, 승인 정책, MCP 클라이언트 연동 방식
- [frontend.md](./frontend.md): React UI 컴포넌트 구조, 상태 관리, SSE 이벤트 반영 방식

## 디렉터리 한눈에 보기

```text
my-agent/
├── backend/
│   ├── app/
│   │   ├── main.py          # FastAPI 앱 생성 및 lifespan(MCP 연결/종료)
│   │   ├── state.py         # AppContext 조립 (DB, ToolRegistry, ApprovalManager, McpManager, AgentRunner)
│   │   ├── config.py        # 기본 설정값, DB 경로, 기본 시스템 프롬프트
│   │   ├── db.py            # SQLite 래퍼 (sessions, messages, settings, mcp_servers)
│   │   ├── schemas.py       # 요청/응답 Pydantic 모델
│   │   ├── llm/             # OpenAI 호환 스트리밍 클라이언트 및 <think> 파서
│   │   ├── agent/           # ReAct 에이전트 루프 및 도구 승인 대기열
│   │   ├── tools/           # 로컬 파일/셸 도구, 웹 검색/페치 도구, 통합 레지스트리
│   │   ├── mcp/             # MCP 클라이언트 연결 관리 (stdio / http / sse)
│   │   └── routers/         # sessions, chat, settings, mcp API 라우터
│   ├── tests/               # pytest 단위·통합 테스트
│   └── pyproject.toml
├── frontend/
│   ├── src/
│   │   ├── App.tsx          # 전체 화면 레이아웃 및 채팅/스트리밍 상태 조율
│   │   ├── api/client.ts    # REST 호출 및 POST 기반 SSE 리더
│   │   ├── types/index.ts   # 백엔드 스키마에 대응하는 타입 정의
│   │   └── components/      # Sidebar, MessageBubble, ThinkingBlock, ToolCallCard, 모달 2종
│   ├── vite.config.ts       # /api -> 127.0.0.1:8000 개발 프록시
│   └── package.json
├── data/                    # 로컬 SQLite DB 파일 (git 추적 제외)
├── docs/                    # 프로젝트 문서
└── dev.sh                   # 백엔드(8000) + 프론트엔드(5173) 동시 실행 스크립트
```

## 기본 환경값

처음 실행하면 `data/agent.db`가 자동으로 생성되고 아래 기본값이 `settings` 테이블에 들어갑니다. 이후 브라우저 설정 모달에서 바꾸면 DB에 저장됩니다.

- `base_url`: `http://127.0.0.1:11434/v1` (환경변수 `HEARTH_BASE_URL`로 초기값 변경 가능)
- `api_key`: `ollama` (`HEARTH_API_KEY`)
- `model`: `qwen3:8b` (`HEARTH_MODEL`)
- `workspace_dir`: 프로젝트 루트 경로
- `approval_mode`: `risky_only`
- `max_steps`: `15`
- `temperature`: `0.7`
