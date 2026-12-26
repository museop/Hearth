import { fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { MessageBubble } from './MessageBubble'

const emptyProps = {
  toolResultsById: new Map(),
  runningToolIds: new Set<string>(),
  pendingApprovalsByToolId: new Map(),
  onApprove: vi.fn(),
  onReject: vi.fn(),
}

describe('MessageBubble', () => {
  it('toggles compacted summary card', () => {
    render(
      <MessageBubble
        {...emptyProps}
        message={{
          id: 'sum-1',
          session_id: 's-1',
          role: 'system',
          content: '이전 요약 내용입니다.',
          thinking: '',
          tool_calls: [],
          status: 'compacted',
          created_at: '2026-12-26T00:00:00Z',
        }}
      />,
    )

    expect(screen.queryByText('이전 요약 내용입니다.')).not.toBeInTheDocument()
    fireEvent.click(screen.getByText('이전 대화 요약 (압축됨)'))
    expect(screen.getByText('이전 요약 내용입니다.')).toBeInTheDocument()
  })

  it('supports inline user prompt edit & resend and regenerate button', () => {
    const onEditResend = vi.fn()
    const onRegenerate = vi.fn()

    render(
      <div>
        <MessageBubble
          {...emptyProps}
          onEditResend={onEditResend}
          message={{
            id: 'u-1',
            session_id: 's-1',
            role: 'user',
            content: '원래 질문',
            thinking: '',
            tool_calls: [],
            status: 'done',
            created_at: '2026-12-26T00:00:00Z',
          }}
        />
        <MessageBubble
          {...emptyProps}
          isLastAssistant
          onRegenerate={onRegenerate}
          message={{
            id: 'a-1',
            session_id: 's-1',
            role: 'assistant',
            content: '```python\nprint("hi")\n```',
            thinking: '',
            tool_calls: [],
            status: 'done',
            created_at: '2026-12-26T00:00:00Z',
          }}
        />
      </div>,
    )

    fireEvent.click(screen.getByText('수정'))
    fireEvent.change(screen.getByDisplayValue('원래 질문'), { target: { value: '수정한 질문' } })
    fireEvent.click(screen.getByText('수정 후 재전송'))
    expect(onEditResend).toHaveBeenCalledWith('u-1', '수정한 질문')

    expect(screen.getByText('복사')).toBeInTheDocument()
    fireEvent.click(screen.getByText('재생성'))
    expect(onRegenerate).toHaveBeenCalledTimes(1)
  })
})
