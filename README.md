# Hearth

브라우저에서 채팅하며 Ollama를 포함한 모든 OpenAI Chat Completions 호환 모델로 동작하는 로컬 AI 에이전트입니다.

## 주요 기능

- **OpenAI 호환 LLM 연동**: Ollama (`http://localhost:11434/v1`), OpenAI, vLLM, OpenRouter 등 Base URL / API Key / 모델 동적 전환
- **실시간 스트리밍 & 추론 표시**: SSE 스트리밍, 마크다운/코드 하이라이팅, Qwen3 등의 추론 과정(`<think>` / `reasoning`) 접기/펼치기
- **에이전트 루프 & 내장 도구**:
  - 로컬 도구: `read_file`, `write_file`, `edit_file`, `list_directory`, `search_files`, `run_shell`
  - 웹 도구: `web_search`, `fetch_url`
- **Human-in-the-Loop 도구 승인**: 파일 쓰기/수정, 셸 명령, MCP 도구 실행 전 브라우저에서 승인/거절 가능
- **MCP (Model Context Protocol) 클라이언트**: `stdio` 및 `http` MCP 서버 연결 및 도구 자동 탐색
- **SQLite 로컬 영구 저장**: 대화 세션, 메시지, 추론 과정, 도구 호출 내역, 설정, MCP 서버 구성 저장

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

### 3. 백엔드 테스트
```bash
cd backend && uv run pytest
```

## 문서 (GitHub Pages)

`docs/` 디렉터리는 Docsify 기반으로 구성되어 있어 별도 빌드 없이 GitHub Pages로 바로 게시할 수 있습니다.

- 로컬 미리보기: `python3 -m http.server -d docs 4000` 실행 후 `http://127.0.0.1:4000` 접속
- GitHub Pages 배포: 저장소 `Settings → Pages → Build and deployment`에서 `Deploy from a branch`, 브랜치 `main`, 폴더 `/docs` 선택
- 마크다운 원본: [docs/README.md](./docs/README.md)

## 라이선스

[MIT License](./LICENSE)
