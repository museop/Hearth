import { defineConfig } from 'vitepress'

export default defineConfig({
  title: 'Hearth',
  description: '브라우저에서 Ollama·OpenAI 호환 모델과 로컬·웹·MCP 도구를 다루는 개인용 AI 에이전트',
  base: '/Hearth/',
  lang: 'ko-KR',
  lastUpdated: true,
  cleanUrls: true,

  head: [
    [
      'link',
      {
        rel: 'stylesheet',
        href: 'https://cdn.jsdelivr.net/gh/orioncactus/pretendard@v1.3.9/dist/web/variable/pretendardvariable-dynamic-subset.min.css',
      },
    ],
    [
      'link',
      {
        rel: 'icon',
        type: 'image/svg+xml',
        href: "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='8' fill='%2318181b'/%3E%3Cpath d='M16 6c2.8 4 6.5 6.8 6.5 11.5a6.5 6.5 0 1 1-13 0c0-2.5 1.2-4.8 2.8-6.8.2 1.6 1 2.6 2 3.1C14 11.2 14.8 8.3 16 6z' fill='%23f97316'/%3E%3C/svg%3E",
      },
    ],
  ],

  markdown: {
    config(md) {
      const defaultFence = md.renderer.rules.fence
      md.renderer.rules.fence = (tokens, idx, options, env, self) => {
        const token = tokens[idx]
        if (token.info.trim() === 'mermaid') {
          const encoded = encodeURIComponent(token.content)
          return `<Mermaid code="${encoded}" />`
        }
        return defaultFence
          ? defaultFence(tokens, idx, options, env, self)
          : self.renderToken(tokens, idx, options)
      }
    },
  },

  themeConfig: {
    siteTitle: 'Hearth',

    nav: [
      { text: '개요', link: '/overview' },
      { text: '아키텍처', link: '/architecture' },
      { text: 'API & SSE', link: '/api-and-sse' },
      { text: '도구 & MCP', link: '/tools-and-mcp' },
      { text: '프론트엔드', link: '/frontend' },
    ],

    sidebar: [
      {
        text: '시작하기',
        items: [
          { text: '개요 및 구조', link: '/overview' },
          { text: '아키텍처', link: '/architecture' },
        ],
      },
      {
        text: '레퍼런스',
        items: [
          { text: 'REST API 및 SSE', link: '/api-and-sse' },
          { text: '도구 시스템과 MCP 연동', link: '/tools-and-mcp' },
          { text: '프론트엔드 구조', link: '/frontend' },
        ],
      },
    ],

    socialLinks: [
      { icon: 'github', link: 'https://github.com/museop/Hearth' },
    ],

    search: {
      provider: 'local',
      options: {
        translations: {
          button: {
            buttonText: '문서 검색',
            buttonAriaLabel: '문서 검색',
          },
          modal: {
            noResultsText: '검색 결과가 없습니다',
            resetButtonTitle: '검색어 초기화',
            footer: {
              selectText: '이동',
              navigateText: '탐색',
              closeText: '닫기',
            },
          },
        },
      },
    },

    outline: {
      level: [2, 3],
      label: '이 페이지 목차',
    },

    docFooter: {
      prev: '이전 문서',
      next: '다음 문서',
    },

    editLink: {
      pattern: 'https://github.com/museop/Hearth/edit/main/docs/:path',
      text: 'GitHub에서 이 페이지 수정',
    },

    lastUpdated: {
      text: '마지막 수정',
    },

    returnToTopLabel: '맨 위로',
    sidebarMenuLabel: '메뉴',
    darkModeSwitchLabel: '테마',
  },
})
