# 도구 시스템과 MCP 연동

도구 정의와 실행은 `backend/app/tools/registry.py`의 `ToolRegistry`가 단일 창구로 관리합니다. 내장 도구와 외부 MCP 서버에서 가져온 도구를 모두 같은 `ToolDef` 구조로 다루며, LLM 호출 시 OpenAI `tools` 스키마(`type: "function"`)로 변환해 넘깁니다.

## 내장 도구 목록

### 로컬 도구 (`backend/app/tools/local.py`)

상대 경로는 설정된 `workspace_dir` 기준으로 해석되며 `~` 확장을 지원합니다.

기본 설정인 `restrict_to_workspace: true`가 켜져 있으면 `_resolve_path()`가 `Path.resolve()` 후 `is_relative_to(workspace_dir)`를 검사해 상위 경로 탈출(`../`), 작업 디렉터리 바깥의 절대 경로, 외부를 가리키는 심볼릭 링크, `run_shell`의 외부 `cwd` 지정을 모두 차단하고 `Error: Access denied:` 메시지를 반환합니다.

| 도구 이름 | 위험도 | 동작 | 제한 사항 |
| :--- | :--- | :--- | :--- |
| `read_file` | `safe` | 텍스트 파일 읽기 (`start_line`, `end_line` 지정 가능) | 출력 16,000자 제한 |
| `list_directory` | `safe` | 디렉터리 트리 조회 (`max_depth` 1~4, 기본 2) | `.git`, `node_modules`, `.venv`, `__pycache__`, `dist` 등 제외, 최대 300줄 |
| `search_files` | `safe` | 디렉터리 내 텍스트 파일 정규식/문자열 검색 | 1MB 초과 파일 건너뜀, 최대 80건 |
| `write_file` | `risky` | 파일 생성 또는 덮어쓰기 (상위 디렉터리 자동 생성) | 승인 전 unified diff 미리보기 생성 |
| `edit_file` | `risky` | 파일 내 `target` 문자열을 `replacement`로 치환 | 승인 전 unified diff 미리보기 생성, 타겟 미일치 시 에러 반환 |
| `run_shell` | `risky` | `asyncio.create_subprocess_shell`로 명령 실행 | 기본 타임아웃 30초(최대 120초), 출력 16,000자 제한 |

### 웹 도구 (`backend/app/tools/web.py`)

별도 검색 API 키 없이 로컬에서 바로 동작하도록 구성했습니다.

| 도구 이름 | 위험도 | 동작 | 비고 |
| :--- | :--- | :--- | :--- |
| `web_search` | `safe` | DuckDuckGo HTML 엔드포인트(`html.duckduckgo.com/html/`)에 질의해 제목/URL/요약 반환 | `max_results` 1~10 (기본 5), 리다이렉트 `uddg` URL 언래핑 |
| `fetch_url` | `safe` | `http://`, `https://` 페이지를 가져와 본문 텍스트 추출 | HTML일 경우 `script`/`style`/`nav`/`footer` 제거, 기본 12,000자(최대 30,000자) 제한 |

## 승인 정책 (`approval_mode`) 및 세션 허용

`ToolRegistry.requires_approval(tool_name, mode)`와 `ApprovalManager.is_tool_allowed_for_session()`이 함께 실행 전 승인 여부를 판단합니다.

- `risky_only` (기본값): `risk_level == "risky"`인 도구만 승인 요청. 내장 읽기/검색 도구는 자동 실행되고, 파일 쓰기·수정·셸 실행·모든 MCP 도구는 승인이 필요합니다.
- `always`: 모든 도구 실행 전 승인 요청.
- `never`: 모든 도구 자동 실행.
- **세션 단위 허용**: 승인 시 `allow_for_session: true`("이 세션에서 항상 허용")를 선택하면 해당 세션에서 같은 도구의 후속 호출은 재승인 없이 바로 실행됩니다. 세션이 삭제되거나 서버가 재시작되면 초기화됩니다.

등록되지 않은 도구 이름이 들어오면 `risky_only` 모드에서도 승인 대상으로 처리하며, 실제 실행 단계에서는 `Error: Unknown tool` 문자열을 반환해 모델이 오류를 인지할 수 있게 합니다.

## MCP 클라이언트 (`backend/app/mcp/manager.py`)

공식 `mcp` Python SDK를 사용하며, 서버 생명주기는 FastAPI `lifespan`에 묶여 있습니다. 앱 시작 시 DB에 `enabled=1`로 저장된 MCP 서버에 순차 연결하고, 종료 시 모든 연결을 닫습니다.

### 지원 Transport

- `stdio`: `StdioServerParameters` + `stdio_client`. 현재 프로세스 환경변수(`os.environ`)에 서버별 `env`를 병합해 서브프로세스를 띄웁니다.
- `http`: `streamable_http_client` (Streamable HTTP). 커스텀 헤더가 있으면 `httpx2.AsyncClient`에 주입합니다.
- `sse`: `sse_client`. URL과 선택적 `headers`로 연결합니다.

각 서버는 개별 `contextlib.AsyncExitStack`으로 리소스를 들고 있어, 특정 서버를 수정·비활성화·재연결·삭제해도 다른 서버 연결에는 영향을 주지 않습니다.

### 도구 네임스페이싱과 실행

- 연결이 성공하면 `session.initialize()` 후 `session.list_tools()`로 도구 목록을 받아옵니다.
- 도구 이름은 `mcp__<서버이름>__<원래도구이름>` 형식으로 등록합니다. 서버 이름은 영문/숫자/`_`/`-`만 허용(`schemas.py` 정규식 검증)하여 OpenAI 함수 이름 제약을 벗어나지 않도록 했습니다.
- MCP 서버의 `inputSchema`를 그대로 OpenAI `parameters`로 전달합니다.
- MCP 도구는 외부 시스템이나 파일에 부수 효과를 낼 수 있으므로 기본 위험도를 `risky`로 고정했습니다.
- UI의 MCP 모달에서 기존 서버의 명령어·URL·`env`·`headers`를 수정하거나 활성/비활성 토글을 바꿀 수 있으며, 저장 시 `PUT /api/mcp/servers/{id}`가 즉시 재연결 또는 연결 해제를 수행합니다.
