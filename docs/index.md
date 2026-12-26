---
layout: home

hero:
  name: Hearth
  text: 로컬 모델과 도구를 함께 쓰는 개인용 AI 에이전트
  tagline: Ollama, OpenAI, OpenRouter 등 OpenAI Chat Completions 호환 모델로 브라우저에서 파일·셸·웹·MCP 도구를 안전하게 실행합니다.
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
  - title: OpenAI 호환 & 추론 분리
    details: 다중 프로바이더 프로필 전환, 실시간 SSE 스트리밍, Qwen3 등의 추론 과정 접기/펼치기 및 Think ON/OFF 토글을 지원합니다.
  - title: 로컬 · 웹 · MCP 도구
    details: 파일 읽기·쓰기·검색, 셸 명령, DuckDuckGo 웹 검색·URL 페치와 stdio/HTTP/SSE 기반 MCP 서버 연동을 제공합니다.
  - title: Human-in-the-Loop 승인 & Diff
    details: 파일 수정 전 unified diff 미리보기, 작업 디렉터리 경계 제한, 세션 단위 도구 허용 및 새로고침 시 승인 상태 복원을 지원합니다.
  - title: SQLite 저장 & 대화 압축
    details: 대화·첨부·토큰 사용량을 로컬 SQLite에 저장하며, 대화 검색, Markdown/JSON 내보내기, 슬래시 프리셋, 컨텍스트 압축을 제공합니다.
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
