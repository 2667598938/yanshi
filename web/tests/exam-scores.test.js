// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, it, expect, vi } from 'vitest'
import { http } from '../src/platform/http/client'
import ExamScores from '../src/features/study/components/ExamScores.vue'

vi.mock('../src/platform/http/client', () => ({ http: { get: vi.fn(), post: vi.fn() } }))
vi.mock('../src/shared/composables/useConfirm', () => ({
  askConfirm: async () => true,
}))
const row = {
  attempt_id: 'test_exam_00001',
  sealed_at: 1780000000000,
  revision: 4,
  state: 'submitted',
  answer: '【第3题】\n思路一\n【第7题】\n思路二',
}
let view
const button = (name) => view.findAll('button').find((b) => b.text() === name)
async function open(answer = row.answer) {
  view = mount(ExamScores, { props: { row: { ...row, answer } } })
  await button('逐题自评').trigger('click')
  await flushPromises()
}
beforeEach(() => {
  vi.resetAllMocks()
  http.get.mockResolvedValue([])
})
afterEach(() => view?.unmount())

it('封卷分项逐题确认，不产生官方分数，回执丢失后只重发原操作', async () => {
  await open()
  expect(view.text()).toContain('非官方')
  const fields = view.findAll('fieldset')
  expect(fields).toHaveLength(2)
  for (const f of fields) {
    await f.get('[aria-label$="满分"]').setValue('3')
    await f.get('[aria-label$="自评分"]').setValue('3.1')
  }
  const confirm = button('确认保存自评')
  expect(confirm.element.disabled).toBe(true)
  for (const f of fields) await f.get('[aria-label$="自评分"]').setValue('2.5')
  expect(view.text()).toContain('5 / 6')
  http.post.mockRejectedValueOnce(new Error('未确认'))
  await confirm.trigger('click')
  await flushPromises()
  const [path, body] = http.post.mock.calls[0]
  expect(path).toBe('/v3/strict-exams/' + row.attempt_id + '/scores')
  expect(body).toMatchObject({
    revision: 4,
    previous_version: 0,
    sealed_at: row.sealed_at,
    rule: 'manual_v1',
    confirmed: true,
    items: [
      { number: 3, earned: 250, possible: 300 },
      { number: 7, earned: 250, possible: 300 },
    ],
  })
  expect(view.text()).toContain('回查')
  await button('重试同一次确认').trigger('click')
  await flushPromises()
  expect(http.post.mock.calls[1]).toEqual([path, body])
})

it('无题号或题号重复时不创建分数', async () => {
  await open(row.answer.replace('7', '3'))
  expect(view.text()).toContain('题号重复')
  expect(view.find('input').exists()).toBe(false)
  expect(http.post).not.toHaveBeenCalled()
})
