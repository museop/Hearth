# 아키텍처

Hearth는 **브라우저 채팅 화면**, **로컬 FastAPI 백엔드**, **SQLite 저장소**, 그리고 **외부 LLM/도구(Ollama, OpenAI, MCP)** 네 축으로 나뉩니다. 모든 상태와 도구 실행은 사용자 로컬 머신 안에서 처리되며, 모델 호출만 설정된 OpenAI 호환 엔드포인트로 나갑니다.

## 1. 전체 시스템 구조

```mermaid
flowchart LR
    User["사용자 (브라우저)"] --> UI["React + Vite UI<br/>(:5173)"]
    UI -- "REST / SSE 스트림 (/api/*)" --> API["FastAPI 백엔드<br/>(:8000 · 시크릿 마스킹)"]

    subgraph Backend["로컬 백엔드"]
        API --> Loop["에이전트 루프<br/>(세션 락 · 대화 압축)"]
        Loop <--> Approval["승인 대기열<br/>(HITL · 세션 허용)"]
        Loop --> Registry["도구 레지스트리<br/>(disabled_tools 필터)"]
        API --> OllamaAPI["Ollama 제어 API<br/>(/api/ps · preload · unload)"]
        API <--> DB[("SQLite DB<br/>(data/agent.db)")]
        Loop <--> DB
        RAG["로컬 RAG 서비스<br/>(청킹 · 코사인 검색)"] <--> DB
    end

    Loop -- "Chat Completions API" --> LLM["LLM 서버<br/>(Ollama / OpenAI / OpenRouter)"]
    RAG -- "Embeddings API" --> LLM
    OllamaAPI -. "로컬 관리 API" .-> LLM
    Registry --> LocalTools["로컬 도구<br/>(파일 · 체크포인트 · 셸 스트리밍)"]
    Registry --> WebTools["웹 도구<br/>(DuckDuckGo · URL 페치)"]
    Registry --> RAG
    Registry --> MCP["MCP 클라이언트<br/>(Tools · Prompts · Resources)"]
    MCP <--> ExtMCP["외부 MCP 서버들"]
```

- **프론트엔드와 백엔드의 경계**: 브라우저는 모델 API 키나 로컬 파일시스템에 직접 접근하지 않습니다. 모든 요청은 `/api/*`를 거쳐 백엔드가 중계하며, 설정·프로필·MCP 조회 응답에서는 `api_key`, `env`, `headers` 시크릿을 마스킹해 노출을 막습니다.
- **모델 독립성**: 백엔드는 OpenAI Chat Completions 및 Embeddings 규격만 사용하므로, 로컬 Ollama(`qwen3:8b`, `nomic-embed-text`)에서 OpenAI·OpenRouter·vLLM 등으로 전환해도 에이전트 루프와 도구 호출 방식은 동일하게 동작합니다.
- **테스트 용이성**: 백엔드 조립 진입점(`create_app`)에 DB 경로와 LLM 클라이언트 팩토리를 주입할 수 있어, 자동 테스트에서는 임시 SQLite 파일과 가짜 모델로 전체 흐름을 검증합니다.

---

## 2. 채팅 한 턴과 도구 승인(HITL) 흐름

단순 채팅과 달리 에이전트는 모델이 도구를 요청하면 실행 결과를 다시 모델에 돌려주는 루프를 돕니다. 파일 쓰기·수정·셸 실행·MCP 도구처럼 부수 효과가 있는 작업은 실행 전에 루프를 잠시 멈추고 브라우저에 승인을 요청합니다.

```mermaid
sequenceDiagram
    actor User as 사용자 (브라우저)
    participant API as 백엔드 (에이전트 루프)
    participant LLM as LLM (Ollama 등)
    participant Tool as 로컬 / 웹 / RAG / MCP 도구

    User->>API: POST /api/sessions/{id}/chat (메시지 + 첨부)
    API-->>User: SSE: user_message

    loop 최대 max_steps 회
        API->>LLM: 대화 히스토리 + 활성화된 도구 목록 전달
        LLM-->>API: 추론 토큰 / 응답 텍스트 / tool_calls 스트리밍
        API-->>User: SSE: thinking_delta, content_delta, usage, assistant_done

        alt 도구를 호출하지 않은 경우
            API-->>User: SSE: done (턴 종료)
        else 도구를 호출한 경우
            opt 위험 도구이고 세션 허용 목록에 없는 경우
                API-->>User: SSE: approval_required (인자 + Diff 미리보기)
                Note over API: 사용자 응답이 올 때까지 비동기 대기
                User->>API: POST /api/approvals/{approval_id} (승인 / 세션 허용 / 거절)
                API-->>User: SSE: approval_resolved
            end

            alt 승인됨 (또는 안전 도구)
                API-->>User: SSE: tool_start
                Note over API,Tool: write_file / edit_file 실행 전 원본 스냅샷 체크포인트 저장
                API->>Tool: 도구 실행
                opt run_shell 실시간 출력
                    Tool-->>API: stdout / stderr chunk
                    API-->>User: SSE: tool_output_delta
                end
                Tool-->>API: 최종 실행 결과 반환
                API-->>User: SSE: tool_result (DB 저장 후 다음 루프로)
            else 거절됨
                API-->>User: SSE: tool_result (거절 사유를 모델에 전달)
            end
        end
    end
```

### 이 구조에서 챙긴 안전장치

- **세션 단위 실행 락**: 같은 세션에 동시에 두 요청이 들어오면 메시지 순서가 꼬이지 않도록 `409 Conflict`로 막습니다.
- **새로고침 복원**: 승인 대기 중에 브라우저를 새로고침해도 백엔드 대기열에 승인 요청이 남아 있습니다. 프론트엔드가 세션 진입 시 `/pending`을 함께 조회해 승인 카드를 다시 띄워 줍니다.
- **파일 수정 체크포인트**: `write_file`과 `edit_file`이 실제 파일을 변경하기 직전에 원본 상태(존재 여부와 내용)를 `file_checkpoints` 테이블에 기록합니다. 이후 UI에서 한 번의 클릭으로 파일을 변경 전 상태로 되돌리거나 새로 생성된 파일을 삭제할 수 있습니다.
- **중단 처리**: 사용자가 중지 버튼을 누르면 취소 플래그가 켜지고 대기 중인 승인도 즉시 거절 상태로 풀려 백엔드 작업이 걸리지 않고 종료됩니다.

---

## 3. 요청 조립과 추론·압축 처리

매 턴 LLM으로 보내는 컨텍스트는 아래 순서로 조립됩니다.

```mermaid
flowchart TD
    Hist["SQLite 세션 히스토리"] --> Format["메시지 직렬화"]
    Sys["시스템 프롬프트<br/>(세션 전용 우선, 없으면 전역)"] --> Format
    Inst["워크스페이스 지침<br/>(.hearth.md / AGENTS.md 자동 로드)"] --> Format
    WS["작업 디렉터리 경로<br/>+ Think OFF 시 /no_think"] --> Format
    Att["첨부 파일 처리<br/>(텍스트 블록 / 이미지 image_url)"] --> Format
    Tools["활성 도구 스키마<br/>(disabled_tools 제외)"] --> LLMCall

    Format --> LLMCall["LLM 스트리밍 호출"]
    LLMCall --> Split{"추론 텍스트 분리"}
    Split -- "reasoning 필드 또는 think 태그" --> Think["thinking_delta (접이식 패널)"]
    Split -- "일반 응답 본문" --> Content["content_delta (마크다운 렌더링)"]
    Split -- "함수 호출 요청" --> RunTool["도구 실행 단계"]
```

- **워크스페이스 지침 자동 주입**: `load_workspace_instructions`가 켜져 있으면 `workspace_dir` 루트에서 `.hearth.md` -> `HEARTH.md` -> `AGENTS.md` 순으로 첫 번째 파일을 찾아 시스템 프롬프트에 자동으로 덧붙입니다.
- **추론(Thinking) 분리**: 서버마다 추론 내용을 `reasoning` 별도 필드로 주기도 하고 본문 안에 `<think>...</think>` 태그로 섞어 주기도 합니다. 백엔드 파서가 두 형식을 모두 분리해 주므로 UI는 모델 종류와 무관하게 추론 과정을 접이식 패널로 표시합니다.
- **대화 압축(Compaction)**: 대화가 길어져 로컬 소형 모델의 컨텍스트가 찰 때는 최근 몇 개 메시지만 남기고 앞부분을 모델로 요약합니다. 이때 `도구 호출`과 `도구 결과` 쌍이 중간에 잘리지 않도록 경계를 보정해 API 형식 오류를 막습니다.

---

## 4. 데이터 모델 (SQLite)

로컬 단일 사용자 환경에 맞춰 별도 DB 서버 없이 `data/agent.db` 파일 하나(WAL 모드)로 모든 데이터를 관리합니다. 새 컬럼이나 테이블이 추가되면 서버 기동 시 자동으로 마이그레이션을 수행합니다.

```mermaid
erDiagram
    sessions ||--o{ messages : "포함 (cascade delete)"
    sessions ||--o{ file_checkpoints : "파일 스냅샷 (cascade delete)"

    sessions {
        string id PK
        string title
        string system_prompt
        int prompt_tokens
        int completion_tokens
        string created_at
        string updated_at
    }

    messages {
        string id PK
        string session_id FK
        string role
        string content
        string thinking
        string tool_calls_json
        string attachments_json
        string tool_call_id
        string tool_name
        string status
        string created_at
    }

    file_checkpoints {
        string tool_call_id PK
        string session_id FK
        string file_path
        int existed
        string original_content
        string created_at
        string reverted_at
    }

    rag_chunks {
        int id PK
        string workspace_dir
        string file_path
        int chunk_index
        string content
        string embedding_json
        string updated_at
    }

    settings {
        string key PK
        string value
    }

    provider_profiles {
        string id PK
        string name UK
        string base_url
        string api_key
        string default_model
        string created_at
    }

    prompt_presets {
        string id PK
        string command UK
        string title
        string content
        string created_at
    }

    mcp_servers {
        string id PK
        string name UK
        string transport
        string command
        string args_json
        string env_json
        string url
        string headers_json
        int enabled
        string created_at
    }
```

## 5. 현재 구조의 제약

- 승인 대기열, 세션별 허용 도구 목록, 실행 락은 백엔드 메모리에 보관됩니다. 서버를 재시작하면 진행 중이던 승인 대기와 세션 허용 기록은 초기화됩니다.
- 로컬 개인용 워크벤치 기준이라 로그인 인증이나 CORS 제한을 두지 않았습니다. 외부 네트워크에 직접 공개하는 구성은 권장하지 않습니다.
- API 응답에서는 `api_key`와 MCP `env`/`headers`를 마스킹해 반환하고 마스킹된 값으로 수정 요청이 들어오면 기존 시크릿을 보존하지만, 로컬 SQLite 파일(`data/agent.db`) 자체는 평문으로 저장됩니다.
