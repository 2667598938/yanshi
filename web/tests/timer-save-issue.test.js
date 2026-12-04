// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import TimerSaveIssue from '../src/components/TimerSaveIssue.vue'
import { useTimerStore } from '../src/stores/timer'

it('跨页保存错误提供重试入口，保存期间禁用，成功后移除提示', async () => {
  const timer = useTimerStore()
  timer.failedFinish = { sessionId: 'synthetic-session', message: '本机存储空间不足' }
  let resolve
  const retry = vi.spyOn(timer, 'retryFinish').mockImplementation(async () => {
    timer.persisting = true
    await new Promise(done => { resolve = done })
    timer.persisting = false
    timer.failedFinish = null
  })
  const wrapper = mount(TimerSaveIssue)
  try {
    expect(wrapper.get('[role="alert"]').text()).toContain('本机存储空间不足')
    const button = wrapper.get('button')
    await button.trigger('click'); await button.trigger('click')
    expect(retry).toHaveBeenCalledTimes(1)
    expect(button.attributes('disabled')).toBeDefined()
    expect(button.text()).toBe('正在保存…')
    resolve(); await flushPromises()
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  } finally { resolve?.(); wrapper.unmount() }
})
