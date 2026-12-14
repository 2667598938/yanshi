
// Append to the candidate's ai-view.test.js in a fresh temporary checkout.
// Use its real AiView and existing mocks, with coverage exported by test_scan_window.
const scanReports = import.meta.glob('./scan-*.json', { eager: true, import: 'default' })

it.each([[1, 31], [1, 32], [0, 32], [5, 27], [5, 28], [5, 29]])(
  '历史扫描对照 %i 成功 + %i 失败',
  async (good, bad) => {
    const coverage = scanReports[`./scan-${good}-${bad}.json`]
    expect(coverage).toBeDefined()
    const kept = coverage.included_turns
    const omitted = kept < good
    isolatedCatalog()
    await render({ consent: false })
    const draft = wrapper.get('.composer textarea')
    await draft.setValue('next')
    aiPlatform.quote.mockResolvedValueOnce({
      quote_id: 'scan', model_id: isolatedModel.id, history_coverage: coverage,
    })
    mocks.askConfirm.mockReset().mockResolvedValue(false)
    aiPlatform.chatStream.mockImplementation(async (_body, emit) => emit({ type: 'done' }))
    await wrapper.get('.send-btn').trigger('click')
    await vi.waitFor(() => {
      expect(mocks.askConfirm.mock.calls.length + aiPlatform.chatStream.mock.calls.length).toBe(1)
    })
    await flushPromises()
    expect(aiPlatform.quote).toHaveBeenCalledTimes(1)
    if (omitted) {
      expect(mocks.askConfirm).toHaveBeenCalledWith(
        expect.stringContaining(kept ? `最近 ${kept} 轮完整问答` : '本次未带入之前的问答'),
        { confirmLabel: '继续发送', cancelLabel: '返回补充' },
      )
      expect(draft.element.value).toBe('next')
      expect(aiPlatform.chatStream).not.toHaveBeenCalled()
    } else {
      expect(mocks.askConfirm).not.toHaveBeenCalled()
      expect(aiPlatform.chatStream).toHaveBeenCalledTimes(1)
      expect(aiPlatform.chatStream.mock.calls[0][0]).toMatchObject({ content: 'next', quoteId: 'scan' })
    }
  },
)
