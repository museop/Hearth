import { afterEach, describe, expect, it, vi } from 'vitest'
import { streamChatTurn } from './client'

describe('streamChatTurn SSE parser', () => {
  afterEach(() => {
    vi.restoreAllMocks()
  })

  it('parses SSE frames split across arbitrary chunk boundaries', async () => {
    const encoder = new TextEncoder()
    const chunks = [
      encoder.encode('event: thinking_delta\nda'),
      encoder.encode('ta: {"delta":"먼저 생각"}\n\nevent: content_del'),
      encoder.encode('ta\ndata: {"delta":"안녕하세요!"}\n\nevent: done\ndata: {"cancelled":false}\n\n'),
    ]

    let idx = 0
    const mockBody = new ReadableStream<Uint8Array>({
      pull(controller) {
        if (idx < chunks.length) {
          controller.enqueue(chunks[idx++])
        } else {
          controller.close()
        }
      },
    })

    vi.stubGlobal(
      'fetch',
      vi.fn().mockResolvedValue({
        ok: true,
        status: 200,
        statusText: 'OK',
        body: mockBody,
      }),
    )

    const received: Array<{ event: string; data: Record<string, unknown> }> = []
    await streamChatTurn('sess-1', 'hi', (event, data) => {
      received.push({ event, data })
    })

    expect(received).toEqual([
      { event: 'thinking_delta', data: { delta: '먼저 생각' } },
      { event: 'content_delta', data: { delta: '안녕하세요!' } },
      { event: 'done', data: { cancelled: false } },
    ])
  })
})
