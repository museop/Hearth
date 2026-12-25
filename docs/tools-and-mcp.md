# 도구 시스템과 MCP 연동

도구 정의와 실행은 `backend/app/tools/registry.py`의 `ToolRegistry`가 단일 창구로 관리합니다. 내장 도구와 외부 MCP 서버에서 가져온 도구를 모두 같은 `ToolDef` 구조로 다루며, LLM 호출 시 OpenAI `tools` 스키마(`type: "function"`)로 변환해 넘깁니다.

## 내장 도구 목록

### 로컬 도구 (`backend/app/tools/local.py`)

상대 경로는 설정된 `workspace_dir` 기준으로 해석되며 `~` 확장을 지원합니다. 절대 경로를 주면 해당 경로로 바로 접근합니다.

| 도구 이름 | 위험도 | 동작 | 제한 사항 |
| :--- | :--- | :--- | :--- |
| `read_file` | `safe` | 텍스트 파일 읽기 (`start_line`, `end_line` 지정 가능) | 출력 16,000자 제한 |
| `list_directory` | `safe` | 디렉터리 트리 조회 (`max_depth` 1~4, 기본 2) | `.git`, `node_modules`, `.venv`, `__pycache__`, `dist` 등 제외, 최대 300줄 |
| `search_files` | `safe` | 디렉터리 내 텍스트 파일 정규식/문자열 검색 | 1MB 초과 파일 건너뜀, 최대 80건 |
| `write_file` | `risky` | 파일 생성 또는 덮어쓰기 (상위 디렉터리 자동 생성) | - |
| `edit_file` | `risky` | 파일 내 `target` 문자열을 `replacement`로 치환 | 정확히 일치하는 문자열이 없으면 에러 반환 |
| `run_shell` | `risky` | `asyncio.create_subprocess_shell`로 명령 실행 | 기본 타임아웃 30초(최대 120초), 출력 16,000자 제한 |

### 웹 도구 (`backend/app/tools/web.py`)

별도 검색 API 키 없이 로컬에서 바로 동작하도록 구성했습니다.

| 도구 이름 | 위험도 | 동작 | 비고 |
| :--- | :--- | :--- | :--- |
| `web_search` | `safe` | DuckDuckGo HTML 엔드포인트(`html.duckduckgo.com/html/`)에 질의해 제목/URL/요약 반환 | `max_results` 1~10 (기본 5), 리다이렉트 `uddg` URL 언래핑 |
| `fetch_url` | `safe` | `http://`, `https://` 페이지를 가져와 본문 텍스트 추출 | HTML일 경우 `script`/`style`/`nav`/`footer` 제거, 기본 12,000자(최대 30,000자) 제한 |

## 승인 정책 (`approval_mode`)

`ToolRegistry.requires_approval(tool_name, mode)`가 실행 전 승인 여부를 판단합니다.

- `risky_only` (기본값): `risk_level == "risky"`인 도구만 승인 요청. 내장 읽기/검색 도구는 자동 실행되고, 파일 쓰기·수정·셸 실행·모든 MCP 도구는 승인이 필요합니다.
- `always`: 모든 도구 실행 전 승인 요청.
- `never`: 모든 도구 자동 실행.

등록되지 않은 도구 이름이 들어오면 `risky_only` 모드에서도 승인 대상으로 처리하며, 실제 실행 단계에서는 `Error: Unknown tool` 문자열을 반환해 모델이 오류를 인지할 수 있게 합니다.

## MCP 클라이언트 (`backend/app/mcp/manager.py`)

공식 `mcp` Python SDK를 사용하며, 서버 생명주기는 FastAPI `lifespan`에 묶여 있습니다. 앱 시작 시 DB에 `enabled=1`로 저장된 MCP 서버에 순차 연결하고, 종료 시 모든 연결을 닫습니다.

### 지원 Transport

- `stdio`: `StdioServerParameters` + `stdio_client`. 현재 프로세스 환경변수(`os.environ`)에 서버별 `env`를 병합해 서브프로세스를 띄웁니다.
- `http`: `streamable_http_client` (Streamable HTTP). 커스텀 헤더가 있으면 `httpx2.AsyncClient`에 주입합니다.
- `sse`: `sse_client`. URL과 선택적 `headers`로 연결합니다.

각 서버는 개별 `contextlib.AsyncExitStack`으로 리소스를 들고 있어, 특정 서버를 재연결하거나 삭제해도 다른 서버 연결에는 영향을 주지 않습니다.

### 도구 네임스페이싱과 실행

- 연결이 성공하면 `session.initialize()` 후 `session.list_tools()`로 도구 목록을 받아옵니다.
- 도구 이름은 `mcp__<서버이름>__<원래도구이름>` 형식으로 등록합니다. 서버 이름은 영문/숫자/`_`/`-`만 허용(`schemas.py` 정규식 검증)하여 OpenAI 함수 이름 제약을 벗어나지 않도록 했습니다.
- MCP 서버의 `inputSchema`를 그대로 OpenAI `parameters`로 전달합니다.
- MCP 도구는 외부 시스템이나 파일에 부수 효과를 낼 수 있으므로 기본 위험도를 `risky`로 고정했습니다.
- 연결에 실패하더라도 앱 기동이 중단되지는 않으며, 실패 사유가 메모리에 기록되어 `GET /api/mcp/servers` 응답의 `error` 필드와 UI의 MCP 모달에 표시됩니다.
