import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { ToolCallCard } from './ToolCallCard'

describe('ToolCallCard', () => {
  it('renders diff preview and handles approve, session allow, and reject actions', () => {
    const onApprove = vi.fn()
    const onReject = vi.fn()

    render(
      <ToolCallCard
        toolCall={{ id: 'tc-1', name: 'edit_file', arguments: { path: 'app.ts' } }}
        pendingApproval={{
          approval_id: 'ap-1',
          tool_call_id: 'tc-1',
          tool_name: 'edit_file',
          arguments: { path: 'app.ts' },
          diff_preview: '--- a/app.ts\n+++ b/app.ts\n-oldLine\n+newLine',
        }}
        onApprove={onApprove}
        onReject={onReject}
      />,
    )

    expect(screen.getByText('승인 필요')).toBeInTheDocument()
    expect(screen.getByText('-oldLine')).toBeInTheDocument()
    expect(screen.getByText('+newLine')).toBeInTheDocument()

    fireEvent.click(screen.getByText('이 세션에서 항상 허용'))
    expect(onApprove).toHaveBeenCalledWith('ap-1', true)

    fireEvent.change(screen.getByPlaceholderText('거절 시 사유 (선택사항)'), {
      target: { value: '위험함' },
    })
    fireEvent.click(screen.getByText('거절'))
    expect(onReject).toHaveBeenCalledWith('ap-1', '위험함')
  })

  it('shows live output while running and revert button when checkpoint exists', async () => {
    const onRevert = vi.fn()

    const { rerender } = render(
      <ToolCallCard
        toolCall={{ id: 'tc-2', name: 'run_shell', arguments: { command: 'pytest' } }}
        isRunning
        liveOutput="running test 1..."
      />,
    )

    expect(screen.getByText('Live Output')).toBeInTheDocument()
    expect(screen.getByText('running test 1...')).toBeInTheDocument()

    rerender(
      <ToolCallCard
        toolCall={{ id: 'tc-3', name: 'write_file', arguments: { path: 'a.txt' } }}
        resultMessage={{
          id: 'm-1',
          session_id: 's-1',
          role: 'tool',
          content: 'Successfully wrote',
          thinking: '',
          tool_calls: [],
          tool_call_id: 'tc-3',
          tool_name: 'write_file',
          status: 'done',
          created_at: '2026-12-26T00:00:00Z',
        }}
        checkpoint={{
          tool_call_id: 'tc-3',
          session_id: 's-1',
          file_path: '/tmp/a.txt',
          existed: true,
          reverted: false,
          created_at: '2026-12-26T00:00:00Z',
        }}
        onRevert={onRevert}
      />,
    )

    // Expand completed card to see result & revert button
    fireEvent.click(screen.getByText('write_file'))
    fireEvent.click(screen.getByText('변경 되돌리기'))
    await waitFor(() => {
      expect(onRevert).toHaveBeenCalledWith('tc-3')
    })
  })
})
