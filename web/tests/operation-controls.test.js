// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { it, expect, vi } from 'vitest'
import Controls from '../src/components/OperationControls.vue'
import { adminApi } from '../src/api'
vi.mock('../src/api', () => ({
  adminApi: { operationPolicy: vi.fn(), saveOperationPolicy: vi.fn() },
}))
const values = {
  auto_dispatch: false,
  alerts: true,
  first_minutes: 30,
  resolution_minutes: 1440,
  mail_paused: false,
  mail_batch: 20,
  checks_paused: false,
  check_days: 7,
  check_batch: 4,
  check_interval_minutes: 1,
}
async function start() {
  adminApi.operationPolicy.mockResolvedValue({
    values,
    revision: 2,
    alerts_enabled: true,
    checks_enabled: false,
  })
  const w = mount(Controls)
  await flushPromises()
  return w
}
async function press(w, name) {
  await w
    .findAll('button')
    .find((b) => b.text().startsWith(name))
    .trigger('click')
  await flushPromises()
}
it('先看现状，改动预览和恢复都不会直接写入', async () => {
  const w = await start()
  expect(w.find('input').exists()).toBe(false)
  expect(w.text()).toContain('支付渠道尚未允许查单')
  await press(w, '客服接单')
  await press(w, '15 分钟')
  expect(w.get('.preview').text()).toContain('从“30 分钟”改为“15 分钟”')
  expect(adminApi.saveOperationPolicy).not.toHaveBeenCalled()
  const edited = { ...values, first_minutes: 15 }
  adminApi.saveOperationPolicy.mockResolvedValue({ values: edited, previous: values, revision: 3 })
  await press(w, '确认保存')
  expect(adminApi.saveOperationPolicy).toHaveBeenCalledWith(
    expect.objectContaining({ values: edited, expected_revision: 2 }),
  )
  await press(w, '恢复上次设置')
  expect(w.get('.preview').text()).toContain('从“15 分钟”改为“30 分钟”')
  await press(w, '放弃修改')
  expect(w.find('.preview').exists()).toBe(false)
  expect(adminApi.saveOperationPolicy).toHaveBeenCalledTimes(1)
  w.unmount()
})
it('修改冲突保留选择，重新读取前不能提交', async () => {
  const w = await start()
  await press(w, '通知邮件')
  await w.get('input[type=checkbox]').setValue(true)
  adminApi.saveOperationPolicy.mockRejectedValueOnce({ status: 409 })
  await press(w, '确认保存')
  expect(w.text()).toContain('其他人刚改过设置')
  expect(w.get('input[type=checkbox]').element.checked).toBe(true)
  expect(w.get('.preview button').element.disabled).toBe(true)
  await press(w, '重新读取')
  expect(w.find('.preview').exists()).toBe(false)
  w.unmount()
})
