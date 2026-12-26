# Hearth

브라우저에서 채팅하며 Ollama를 포함한 모든 OpenAI Chat Completions 호환 모델로 동작하는 로컬 AI 에이전트입니다.

## 주요 기능

- **OpenAI 호환 LLM 연동 & 추론 표시**: Ollama (`http://127.0.0.1:11434/v1`), OpenAI, vLLM, OpenRouter 등 다중 프로바이더 프로필 전환, SSE 스트리밍, Qwen3 등의 추론 과정(`<think>` / `reasoning`) 접기/펼치기 및 Think ON/OFF 토글
- **에이전트 루프 & 내장 도구**:
  - 로컬 도구: `read_file`, `write_file`, `edit_file`, `list_directory`, `search_files`, `run_shell`(실시간 출력 스트리밍), `semantic_search`(로컬 임베딩 RAG)
  - 웹 도구: `web_search`, `fetch_url`
  - 도구별 활성화/비활성화 토글 및 워크스페이스 `.hearth.md` / `AGENTS.md` 지침 자동 로드
- **안전장치 & 체크포인트**: 워크스페이스 경계 제한, 파일 수정 전 Unified Diff 미리보기, Human-in-the-Loop 도구 승인(세션 단위 허용·새로고침 복원), 파일 수정 스냅샷 원클릭 되돌리기, API 키·MCP 시크릿 마스킹
- **MCP (Model Context Protocol) 클라이언트**: `stdio`, `http`, `sse` 서버 연결 및 Tools / Prompts(`/` 슬래시 자동완성) / Resources(`read_mcp_resource`) 지원
- **Ollama 런타임 관리 & 로컬 영구 저장**: 실행 중인 모델(`/api/ps`) 조회·프리로드(`keep_alive`)·언로드, SQLite 기반 대화·첨부·체크포인트·RAG 인덱스 영구 저장 및 대화 검색·압축·내보내기

## 실행 방법

### 1. 의존성 설치
```bash
cd backend && uv sync
cd ../frontend && npm install
```

### 2. 개발 서버 실행 (백엔드 + 프론트엔드)
```bash
chmod +x dev.sh
./dev.sh
```

- 프론트엔드: http://127.0.0.1:5173
- 백엔드 API: http://127.0.0.1:8000

### 3. 테스트 실행
```bash
# 백엔드 (pytest)
cd backend && uv run pytest

# 프론트엔드 (Vitest + TypeScript + Vite build)
cd frontend && npm test && npm run build
```

## 문서 (GitHub Pages)

`docs/` 디렉터리는 VitePress로 구성되어 있으며 `main` 푸시 시 GitHub Actions(`.github/workflows/pages.yml`)로 자동 배포됩니다.

- 온라인 문서: https://museop.github.io/Hearth/
- 로컬 미리보기: `cd docs && npm install && npm run dev`
- 마크다운 원본: [docs/overview.md](./docs/overview.md)

## 라이선스

[MIT License](./LICENSE)
