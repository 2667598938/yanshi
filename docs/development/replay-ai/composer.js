
// Append only to the temporary tests/ai-view.test.js. Reuse its mocks and cleanup.
for (const advertised of [null, 32000]) {
  it(`接入复测 目录上限 ${advertised ?? '缺省'}`, async () => {
    isolatedCatalog()
    if (advertised !== null) {
      const catalog = await aiPlatform.catalog()
      aiPlatform.catalog.mockResolvedValue({ ...catalog, max_message_chars: advertised })
    }
    const limit = advertised === null ? Number(process.env.LIMIT_ABSENT) : Number(process.env.LIMIT_SET)
    expect(limit).toBeGreaterThan(0)
    aiPlatform.chatStream.mockImplementationOnce(async (_body, onEvent) =>
      onEvent({ type: 'done', message_id: 41, run_id: 'long-question' }),
    )
    await render({ consent: false })
    const draft = wrapper.get('.composer textarea')
    const allowed = '𠀀'.repeat(limit)
    await draft.setValue(allowed + '研')
    await wrapper.get('.send-btn').trigger('click')
    await flushPromises()
    expect(draft.element.value).toBe(allowed + '研')
    expect(aiPlatform.quote).not.toHaveBeenCalled()
    expect(aiPlatform.chatStream).not.toHaveBeenCalled()
    await draft.setValue(allowed)
    await wrapper.get('.send-btn').trigger('click')
    await vi.waitFor(() => expect(aiPlatform.chatStream).toHaveBeenCalledTimes(1))
    expect(aiPlatform.quote.mock.calls[0][0].content).toBe(allowed)
    expect(aiPlatform.chatStream.mock.calls[0][0].content).toBe(allowed)
  })
}
