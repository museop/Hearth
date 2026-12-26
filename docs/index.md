---
layout: home

hero:
  name: Hearth
  text: 로컬 모델과 도구를 함께 쓰는 개인용 AI 에이전트
  tagline: Ollama, OpenAI, OpenRouter 등 OpenAI Chat Completions 호환 모델로 브라우저에서 파일·셸·웹·RAG·MCP 도구를 안전하게 실행합니다.
  actions:
    - theme: brand
      text: 개요 보기
      link: /overview
    - theme: alt
      text: 아키텍처
      link: /architecture
    - theme: alt
      text: GitHub
      link: https://github.com/museop/Hearth

features:
  - title: OpenAI 호환 · Ollama 제어 · 추론 분리
    details: 다중 프로바이더 프로필 전환, Ollama 모델 상태·프리로드·언로드, Qwen3 등의 추론 과정 접기/펼치기 및 Think ON/OFF 토글을 지원합니다.
  - title: 로컬 · 웹 · RAG · MCP 도구
    details: 파일·셸(실시간 스트리밍)·웹 도구와 로컬 임베딩 시맨틱 검색, stdio/HTTP/SSE 기반 MCP Tools·Prompts·Resources를 통합 제공합니다.
  - title: 승인 · Diff · 체크포인트 · 시크릿 보호
    details: 파일 수정 전 Unified Diff 미리보기와 원클릭 되돌리기, 도구별 ON/OFF, 워크스페이스 경계 제한, API 키·MCP 시크릿 마스킹을 지원합니다.
  - title: SQLite 저장 · 워크스페이스 지침 · 압축
    details: 대화·첨부·체크포인트·RAG 인덱스를 로컬 SQLite에 저장하며, .hearth.md 자동 로드, 세션별 시스템 프롬프트, 검색·내보내기·컨텍스트 압축을 제공합니다.
---

<div style="max-width: 760px; margin: 48px auto 0;">

## 빠른 실행

```bash
git clone https://github.com/museop/Hearth.git
cd Hearth

cd backend && uv sync
cd ../frontend && npm install

cd .. && ./dev.sh
```

실행 후 브라우저에서 `http://127.0.0.1:5173`으로 접속합니다. 기본 설정은 로컬 Ollama(`http://127.0.0.1:11434/v1`, `qwen3:8b`)를 바라보며, 상단 헤더에서 프로바이더와 모델을 바로 바꿀 수 있습니다.

</div>
