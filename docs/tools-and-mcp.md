# 도구 시스템, RAG 및 MCP 연동

도구 정의와 실행은 `backend/app/tools/registry.py`의 `ToolRegistry`가 단일 창구로 관리합니다. 내장 도구(로컬/웹/RAG), MCP 브리지 도구, 외부 MCP 서버에서 가져온 도구를 모두 같은 `ToolDef` 구조로 다루며, LLM 호출 시 비활성화된 도구를 제외한 뒤 OpenAI `tools` 스키마(`type: "function"`)로 변환해 넘깁니다.

## 내장 도구 목록

### 로컬 도구 (`backend/app/tools/local.py`)

상대 경로는 설정된 `workspace_dir` 기준으로 해석되며 `~` 확장을 지원합니다.

기본 설정인 `restrict_to_workspace: true`가 켜져 있으면 `_resolve_path()`가 `Path.resolve()` 후 `is_relative_to(workspace_dir)`를 검사해 상위 경로 탈출(`../`), 작업 디렉터리 바깥의 절대 경로, 외부를 가리키는 심볼릭 링크, `run_shell`의 외부 `cwd` 지정을 모두 차단하고 `Error: Access denied:` 메시지를 반환합니다.

| 도구 이름 | 위험도 | 동작 | 제한 및 부가 기능 |
| :--- | :--- | :--- | :--- |
| `read_file` | `safe` | 텍스트 파일 읽기 (`start_line`, `end_line` 지정 가능) | 출력 16,000자 제한 |
| `list_directory` | `safe` | 디렉터리 트리 조회 (`max_depth` 1~4, 기본 2) | `.git`, `node_modules`, `.venv`, `__pycache__`, `dist` 등 제외, 최대 300줄 |
| `search_files` | `safe` | 디렉터리 내 텍스트 파일 정규식/문자열 검색 | 1MB 초과 파일 건너뜀, 최대 80건 |
| `write_file` | `risky` | 파일 생성 또는 덮어쓰기 (상위 디렉터리 자동 생성) | 승인 전 Unified Diff 미리보기 + 실행 전 스냅샷 체크포인트 저장(되돌리기 가능) |
| `edit_file` | `risky` | 파일 내 `target` 문자열을 `replacement`로 치환 | 승인 전 Unified Diff 미리보기 + 실행 전 스냅샷 체크포인트 저장(되돌리기 가능) |
| `run_shell` | `risky` | `asyncio.create_subprocess_shell`로 명령 실행 | stdout/stderr 실시간 SSE 스트리밍(`tool_output_delta`), 기본 타임아웃 30초(최대 120초), 출력 16,000자 제한 |

### 웹 도구 (`backend/app/tools/web.py`)

별도 검색 API 키 없이 로컬에서 바로 동작하도록 구성했습니다.

| 도구 이름 | 위험도 | 동작 | 비고 |
| :--- | :--- | :--- | :--- |
| `web_search` | `safe` | DuckDuckGo HTML 엔드포인트(`html.duckduckgo.com/html/`)에 질의해 제목/URL/요약 반환 | `max_results` 1~10 (기본 5), 리다이렉트 `uddg` URL 언래핑 |
| `fetch_url` | `safe` | `http://`, `https://` 페이지를 가져와 본문 텍스트 추출 | HTML일 경우 `script`/`style`/`nav`/`footer` 제거, 기본 12,000자(최대 30,000자) 제한 |

### 로컬 RAG 시맨틱 검색 (`backend/app/rag/index.py`)

| 도구 이름 | 위험도 | 동작 | 비고 |
| :--- | :--- | :--- | :--- |
| `semantic_search` | `safe` | 인덱싱된 워크스페이스 문서·코드 청크에서 의미 유사도 상위 결과 반환 | `top_k` 1~15 (기본 5), 미인덱싱 시 안내 메시지 반환 |

- 설정 모달의 **시맨틱 검색 인덱스 (RAG)** 섹션에서 임베딩 모델(기본 `nomic-embed-text`)을 지정하고 `POST /api/rag/index`를 실행하면 `workspace_dir` 하위의 텍스트·코드 파일(200KB 이하)을 900자(오버랩 150자, 최대 400청크) 단위로 분할합니다.
- 32개 청크 배치로 OpenAI 호환 `/v1/embeddings` API를 호출해 벡터를 생성한 뒤 SQLite `rag_chunks` 테이블에 저장합니다.
- `semantic_search` 호출 시 질의를 임베딩해 저장된 청크들과 코사인 유사도를 계산하고 파일 경로·청크 번호·유사도 점수와 함께 반환합니다.

## 도구별 활성화/비활성화 및 워크스페이스 지침

- **도구별 토글 (`disabled_tools`)**: `settings.disabled_tools`에 포함된 도구는 LLM에 전달되는 `tools` 스키마에서 제외되며, 모델이 이름을 추측해 호출하더라도 실행 단계에서 즉시 차단됩니다.
- **워크스페이스 지침 자동 로드**: `load_workspace_instructions: true`가 켜져 있으면 `workspace_dir` 루트에서 `.hearth.md` -> `HEARTH.md` -> `AGENTS.md` 순으로 첫 번째 파일을 읽어 매 턴 시스템 프롬프트에 자동으로 추가합니다.

## 승인 정책 (`approval_mode`) 및 세션 허용

`ToolRegistry.requires_approval(tool_name, mode)`와 `ApprovalManager.is_tool_allowed_for_session()`이 함께 실행 전 승인 여부를 판단합니다.

- `risky_only` (기본값): `risk_level == "risky"`인 도구만 승인 요청. 내장 읽기/검색/`semantic_search` 도구는 자동 실행되고, 파일 쓰기·수정·셸 실행·모든 MCP 도구는 승인이 필요합니다.
- `always`: 모든 도구 실행 전 승인 요청.
- `never`: 모든 도구 자동 실행.
- **세션 단위 허용**: 승인 시 `allow_for_session: true`("이 세션에서 항상 허용")를 선택하면 해당 세션에서 같은 도구의 후속 호출은 재승인 없이 바로 실행됩니다. 세션이 삭제되거나 서버가 재시작되면 초기화됩니다.

등록되지 않은 도구 이름이 들어오면 `risky_only` 모드에서도 승인 대상으로 처리하며, 실제 실행 단계에서는 `Error: Unknown tool` 문자열을 반환해 모델이 오류를 인지할 수 있게 합니다.

## MCP 클라이언트 (`backend/app/mcp/manager.py`)

공식 `mcp` Python SDK를 사용하며, 서버 생명주기는 FastAPI `lifespan`에 묶여 있습니다. 앱 시작 시 DB에 `enabled=1`로 저장된 MCP 서버에 순차 연결하고, 종료 시 모든 연결을 닫습니다.

### 지원 Transport 및 시크릿 보호

- `stdio`: `StdioServerParameters` + `stdio_client`. 현재 프로세스 환경변수(`os.environ`)에 서버별 `env`를 병합해 서브프로세스를 띄웁니다.
- `http`: `streamable_http_client` (Streamable HTTP). 커스텀 헤더가 있으면 `httpx.AsyncClient`에 주입합니다.
- `sse`: `sse_client`. URL과 선택적 `headers`로 연결합니다.
- 각 서버는 개별 `contextlib.AsyncExitStack`으로 리소스를 들고 있어, 특정 서버를 수정·비활성화·재연결·삭제해도 다른 서버 연결에는 영향을 주지 않습니다.
- `GET /api/mcp/servers` 등 응답에서는 `env`와 `headers` 값이 마스킹되어 내려가며, UI에서 수정 시 마스킹된 항목은 백엔드가 기존 시크릿 값을 유지합니다.

### Tools, Prompts, Resources 연동

- **Tools**: 연결 시 `session.list_tools()`로 도구를 탐색해 `mcp__<서버이름>__<원래도구이름>` 형식으로 등록합니다. 서버 이름은 영문/숫자/`_`/`-`만 허용하며, 외부 부수 효과를 고려해 기본 위험도는 `risky`로 고정합니다.
- **Prompts**: 연결 시 `session.list_prompts()`를 함께 호출합니다(미지원 서버는 무시). 발견된 프롬프트는 `GET /api/mcp/prompts`로 노출되며 채팅 입력창의 `/` 슬래시 자동완성에서 바로 렌더링해 삽입할 수 있습니다.
- **Resources**: 연결 시 `session.list_resources()`로 URI 목록을 수집합니다. 리소스가 하나 이상 연결되어 있으면 내장 브리지 도구 `read_mcp_resource(server_name, uri)`가 활성화되어 에이전트가 MCP 리소스 본문을 직접 읽을 수 있습니다.
