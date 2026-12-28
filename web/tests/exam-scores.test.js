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

it('本人选择单选规则并提供答案键，按封卷复算，主观题仍独立自评', async () => {
  await open('【第3题】\r\n b \r\n【第7题】\r\n推导过程')
  const [choice, manual] = view.findAll('fieldset')
  await choice.get('[aria-label$="满分"]').setValue('1.25')
  await manual.get('[aria-label$="满分"]').setValue('1')
  await manual.get('[aria-label$="自评分"]').setValue('0.25')
  expect(manual.find('select').exists()).toBe(false)
  await choice.get('select').setValue('single_exact_v1')
  expect(choice.find('[aria-label$="自评分"]').exists()).toBe(false)
  const key = choice.get('[aria-label$="答案键"]')
  expect(button('确认保存自评').element.disabled).toBe(true)
  await key.setValue('A')
  expect(view.text()).toContain('0.25 / 2.25')
  await key.setValue('b')
  expect(view.text()).toContain('1.5 / 2.25')
  http.post.mockRejectedValueOnce(new Error('未确认'))
  await button('确认保存自评').trigger('click')
  await flushPromises()
  const body = http.post.mock.calls[0][1]
  expect(body).toMatchObject({
    rule: 'mixed_v1',
    items: [
      { number: 3, earned: 125, possible: 125, rule: 'single_exact_v1', key: 'B' },
      { number: 7, earned: 25, possible: 100 },
    ],
  })
  expect(body.items[0]).not.toHaveProperty('answer')
  view.unmount()
  http.get.mockResolvedValueOnce([
    {
      ...body,
      attempt_id: row.attempt_id,
      scale: 100,
      source: 'self',
      version: 1,
      earned: 150,
      possible: 225,
      items: [{ ...body.items[0], answer: 'B' }, body.items[1]],
    },
  ])
  await open('【第3题】\r\n b \r\n【第7题】\r\n推导过程')
  expect(view.get('select').element.value).toBe('single_exact_v1')
  expect(view.get('[aria-label$="答案键"]').element.value).toBe('B')
  await view.get('summary').trigger('click')
  expect(view.get('details').text()).toContain('本人提供')
  expect(view.get('details').text()).toContain('作答 B')
})

const mixedAnswer = '【第3题】\nb\n【第7题】\n推导过程\n第二行'
function receipt(version, key = 'B') {
  const earned = key === 'B' ? 125 : 0
  return {
    attempt_id: row.attempt_id,
    revision: row.revision,
    sealed_at: row.sealed_at,
    command_id: 'score_command_' + version,
    confirmed: true,
    confirmed_at: row.sealed_at + version,
    source: 'self',
    scale: 100,
    rule: 'mixed_v1',
    version,
    previous_version: version - 1,
    earned: earned + 25,
    possible: 225,
    items: [
      { number: 3, rule: 'single_exact_v1', answer: 'B', key, possible: 125, earned },
      { number: 7, earned: 25, possible: 100 },
    ],
  }
}

it('翻到第 1 版核对原文和当时的个人键，不把历史答案键或分数套进本次填写', async () => {
  http.get.mockResolvedValueOnce(Array.from({ length: 20 }, (_, i) => receipt(21 - i)))
  await open(mixedAnswer)
  const draft = view.get('[aria-label$="自评分"]')
  await draft.setValue('0.75')
  http.get.mockResolvedValueOnce([receipt(1, 'C')])
  await button('查看更早自评').trigger('click')
  await flushPromises()
  expect(http.get.mock.calls[1][1]).toEqual({ query: { before_version: 2 } })
  const oldest = view.findAll('details').at(-1)
  await oldest.get('summary').trigger('click')
  expect(oldest.text()).toContain('本人提供的答案键 C')
  expect(oldest.text()).toContain('推导过程\n第二行')
  expect(view.get('[aria-label$="答案键"]').element.value).toBe('B')
  expect(draft.element.value).toBe('0.75')
  expect(button('查看更早自评')).toBeUndefined()
  await button('确认保存自评').trigger('click')
  await flushPromises()
  expect(http.post.mock.calls[0][1].previous_version).toBe(21)
})

it('另一端改键后，回查不能把旧键直接当成新一版的依据', async () => {
  http.get.mockResolvedValueOnce([receipt(1)])
  await open(mixedAnswer)
  http.get.mockResolvedValueOnce([receipt(2, 'C'), receipt(1)])
  await button('回查自评').trigger('click')
  await flushPromises()
  expect(button('确认保存自评').element.disabled).toBe(true)
  expect(view.get('[aria-label$="答案键"]').element.value).toBe('B')
  await button('载入最新自评').trigger('click')
  expect(view.get('[aria-label$="答案键"]').element.value).toBe('C')
  expect(button('确认保存自评').element.disabled).toBe(false)
})

it.each([
  ['旧封卷', { revision: row.revision - 1 }],
  ['失配小计', { earned: 0 }],
  ['题号改序', { items: receipt(1).items.reverse() }],
  ['非连续版本', { previous_version: 1 }],
  ['手动冒用答案键', { rule: 'manual_v1' }],
])('拒绝将%s的回执载入填写区', async (_, changes) => {
  http.get.mockResolvedValueOnce([{ ...receipt(1), ...changes }])
  await open(mixedAnswer)
  expect(view.get('[role="alert"]').text()).toContain('不一致')
  expect(view.find('input').exists()).toBe(false)
  expect(http.post).not.toHaveBeenCalled()
})

it('同一操作号返回另一答案键，不能认作已确认或在回查时解锁', async () => {
  http.get.mockResolvedValueOnce([receipt(1)])
  await open(mixedAnswer)
  // C、D 都是零分，核对小计不足以判断回执是否对应本次确认。
  await view.get('[aria-label$="答案键"]').setValue('C')
  let wrong
  http.post.mockImplementationOnce(async (_, body) => {
    wrong = { ...receipt(2, 'D'), command_id: body.command_id }
    return wrong
  })
  await button('确认保存自评').trigger('click')
  await flushPromises()
  expect(view.get('[role="alert"]').text()).toContain('未核实')
  http.get.mockResolvedValueOnce([wrong, receipt(1)])
  await button('回查自评').trigger('click')
  await flushPromises()
  expect(view.get('[role="alert"]').text()).toContain('未核实')
  expect(button('重试同一次确认')).toBeDefined()
  expect(view.findAll('summary')).toHaveLength(1)
})

it('回查到丢失的确认回执及更新版本，须再次核对后才能沿用当前填写', async () => {
  http.get.mockResolvedValueOnce([receipt(1)])
  await open(mixedAnswer)
  await view.get('[aria-label$="答案键"]').setValue('A')
  http.post.mockRejectedValueOnce(new Error('回执丢失'))
  await button('确认保存自评').trigger('click')
  await flushPromises()
  const pending = http.post.mock.calls[0][1]
  http.get.mockResolvedValueOnce([
    receipt(3, 'C'),
    { ...receipt(2, 'A'), command_id: pending.command_id },
    receipt(1),
  ])
  await button('回查自评').trigger('click')
  await flushPromises()
  expect(button('确认保存自评').element.disabled).toBe(true)
  await button('已核对，保留当前填写').trigger('click')
  await button('确认保存自评').trigger('click')
  await flushPromises()
  const next = http.post.mock.calls[1][1]
  expect(next.command_id).not.toBe(pending.command_id)
  expect(next.previous_version).toBe(3)
  expect(next.items).toEqual(pending.items)
})

it('个人判分依据随版本回查，旧版不补造依据，异端只改依据也要核对', async () => {
  const second = receipt(2)
  second.items[0].basis = '答案册第 8 页'
  second.items[1].basis = '<b>步骤正确</b>，结果有误'
  http.get.mockResolvedValueOnce([second, receipt(1)])
  await open(mixedAnswer)
  const [choice, manual] = view.findAll('[aria-label$="判分依据"]')
  expect(choice.element.value).toBe(second.items[0].basis)
  expect(manual.element.value).toBe(second.items[1].basis)
  const [newer, older] = view.findAll('details')
  await newer.get('summary').trigger('click')
  expect(newer.text()).toContain('本人填写的判分依据')
  expect(newer.text()).toContain(second.items[1].basis)
  expect(newer.find('b').exists()).toBe(false)
  await older.get('summary').trigger('click')
  expect(older.text()).not.toContain('步骤正确')
  await manual.setValue('我的订正')
  const third = receipt(3)
  third.items[0].basis = '复核第 9 页'
  http.get.mockResolvedValueOnce([third, second, receipt(1)])
  await button('回查自评').trigger('click')
  await flushPromises()
  expect(button('确认保存自评').element.disabled).toBe(true)
  expect(manual.element.value).toBe('我的订正')
  await button('载入最新自评').trigger('click')
  expect(choice.element.value).toBe('复核第 9 页')
  expect(manual.element.value).toBe('')
  await manual.setValue('甲'.repeat(241))
  expect(button('确认保存自评').element.disabled).toBe(true)
  await manual.setValue('缺少依据')
  await choice.setValue('   ')
  await button('确认保存自评').trigger('click')
  await flushPromises()
  const items = http.post.mock.calls[0][1].items
  expect(items[0]).not.toHaveProperty('basis')
  expect(items[1].basis).toBe('缺少依据')
})

it('回执省略了本人所填的依据，即使题号和分数一致也要保留原请求', async () => {
  http.get.mockResolvedValueOnce([receipt(1)])
  await open(mixedAnswer)
  await view.get('[aria-label$="判分依据"]').setValue('按第 3 页核对')
  http.post.mockImplementationOnce(async (_, body) => ({
    ...receipt(2),
    command_id: body.command_id,
  }))
  await button('确认保存自评').trigger('click')
  await flushPromises()
  expect(view.get('[role="alert"]').text()).toContain('未核实')
  await button('重试同一次确认').trigger('click')
  await flushPromises()
  expect(http.post.mock.calls[1]).toEqual(http.post.mock.calls[0])
})

it('拒绝把异常个人判分依据载入可确认的自评', async () => {
  const malformed = receipt(1)
  malformed.items[1].basis = '误用\u2028多行'
  http.get.mockResolvedValueOnce([malformed])
  await open(mixedAnswer)
  expect(view.get('[role="alert"]').text()).toContain('不一致')
  expect(view.find('input').exists()).toBe(false)
  expect(http.post).not.toHaveBeenCalled()
})

async function lostConfirmation() {
  http.get.mockResolvedValueOnce([receipt(1)])
  await open(mixedAnswer)
  await view.get('[aria-label$="答案键"]').setValue('A')
  await view.get('[aria-label$="判分依据"]').setValue('本人第 2 版')
  http.post.mockRejectedValueOnce(new Error('断网'))
  await button('确认保存自评').trigger('click')
  await flushPromises()
  const saved = { ...receipt(2, 'A'), command_id: http.post.mock.calls[0][1].command_id }
  saved.items[0].basis = '本人第 2 版'
  http.post.mockResolvedValueOnce(saved)
  return saved
}

it('同号重试拿到的历史回执不代表最新版本，异端已改键时保留填写并等待核对', async () => {
  const saved = await lostConfirmation()
  const remote = receipt(3, 'C')
  remote.items[0].basis = '异端订正'
  let reply
  http.get.mockReturnValueOnce(new Promise((resolve) => (reply = resolve)))
  await button('重试同一次确认').trigger('click')
  await flushPromises()
  expect(http.post.mock.calls[1]).toEqual(http.post.mock.calls[0])
  expect(button('回查自评').element.disabled).toBe(true)
  expect(view.emitted('busy').at(-1)).toEqual([true])
  reply([remote, saved, receipt(1)])
  await flushPromises()
  expect(button('确认保存自评').element.disabled).toBe(true)
  expect(view.get('[role="alert"]').text()).toContain('已查到新版自评')
  expect(view.get('[aria-label$="答案键"]').element.value).toBe('A')
  expect(view.get('[aria-label$="判分依据"]').element.value).toBe('本人第 2 版')
  await button('载入最新自评').trigger('click')
  expect(view.get('[aria-label$="答案键"]').element.value).toBe('C')
  expect(view.get('[aria-label$="判分依据"]').element.value).toBe('异端订正')
  await button('确认保存自评').trigger('click')
  await flushPromises()
  expect(http.post.mock.calls[2][1].previous_version).toBe(3)
})

it('已取得重试回执但最新版本暂不可查，仅回查，不再发确认或放行下一版', async () => {
  const saved = await lostConfirmation()
  http.get.mockRejectedValueOnce(new Error('再度断网'))
  await button('重试同一次确认').trigger('click')
  await flushPromises()
  expect(view.get('[role="alert"]').text()).toContain('回查')
  expect(button('重试同一次确认')).toBeUndefined()
  expect(button('确认保存自评').element.disabled).toBe(true)
  expect(view.get('[aria-label$="判分依据"]').element.value).toBe('本人第 2 版')
  const altered = structuredClone(saved)
  altered.items[0].basis = '同版本错误依据'
  http.get.mockResolvedValueOnce([altered, receipt(1)])
  await button('回查自评').trigger('click')
  await flushPromises()
  expect(button('确认保存自评').element.disabled).toBe(true)
  http.get.mockResolvedValueOnce([saved, receipt(1)])
  await button('回查自评').trigger('click')
  await flushPromises()
  expect(button('确认保存自评').element.disabled).toBe(false)
  expect(http.post).toHaveBeenCalledTimes(2)
})

it('重试确认已在历史第二页时仍按最新版本发起核对，保留原填写', async () => {
  await lostConfirmation()
  http.get.mockResolvedValueOnce(Array.from({ length: 20 }, (_, i) => receipt(22 - i)))
  await button('重试同一次确认').trigger('click')
  await flushPromises()
  expect(view.get('[role="alert"]').text()).toContain('22 版')
  expect(button('确认保存自评').element.disabled).toBe(true)
  await button('已核对，保留当前填写').trigger('click')
  await button('确认保存自评').trigger('click')
  await flushPromises()
  const next = http.post.mock.calls[2][1]
  expect(next.previous_version).toBe(22)
  expect(next.items).toEqual(http.post.mock.calls[0][1].items)
})

it('重试回执到达后异端已开考，回查收到限制即通知父组件收起封卷', async () => {
  await lostConfirmation()
  http.get.mockRejectedValueOnce(Object.assign(new Error('在考'), { code: 40948, status: 409 }))
  await button('重试同一次确认').trigger('click')
  await flushPromises()
  expect(view.emitted('exam-active')).toHaveLength(1)
  expect(button('确认保存自评').element.disabled).toBe(true)
  expect(http.post).toHaveBeenCalledTimes(2)
})
