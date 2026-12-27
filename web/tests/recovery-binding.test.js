// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { adminApi } from '../src/admin/overview/api'
import RecoverySheet from '../src/admin/overview/RecoverySheet.vue'

vi.mock('../src/admin/overview/api', () => ({
  adminApi: {
    recoveryLogin: vi.fn(async () => ({ token: 'owner' })),
    recoveryLogout: vi.fn(async () => ({})),
    recoveryEligibility: vi.fn(),
    recoveryCreate: vi.fn(async () => ({ status: 'sent' })),
  },
}))

const open = () => mount(RecoverySheet, { props: { member: { id: 5, nickname: '甲' } } })

it('历史账号没有可靠绑定时只能转核验', async () => {
  adminApi.recoveryEligibility.mockResolvedValue({ channel: 'needs_review' })
  const sheet = open()
  await sheet.get('form').trigger('submit')
  await flushPromises()
  expect(sheet.text()).toContain('请转人工核验身份')
  expect(sheet.text()).not.toContain('确认发送')
  expect(adminApi.recoveryCreate).not.toHaveBeenCalled()
  sheet.unmount()
})

it('换账号后忽略上个账号迟到的结果，核对成功仍需再次确认', async () => {
  let reply
  adminApi.recoveryEligibility
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          reply = resolve
        }),
    )
    .mockResolvedValue({ channel: 'verified_email' })
  const sheet = open()
  const submit = async () => {
    await sheet.get('form').trigger('submit')
    await flushPromises()
  }
  await submit()
  await sheet.setProps({ member: { id: 6, nickname: '乙' } })
  reply({ channel: 'verified_email' })
  await flushPromises()
  expect(sheet.text()).not.toContain('确认发送')
  await submit()
  expect(sheet.text()).toContain('确认发送')
  expect(adminApi.recoveryCreate).not.toHaveBeenCalled()
  await submit()
  expect(adminApi.recoveryCreate).toHaveBeenCalledWith(
    expect.objectContaining({ user_id: 6 }),
    'owner',
  )
  sheet.unmount()
})
