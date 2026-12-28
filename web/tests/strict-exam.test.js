// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, it, expect, vi } from 'vitest'
import { activateAccount, localAccountScope } from '../src/platform/db'
import { useAuthStore } from '../src/features/account/stores/auth'
import { http } from '../src/platform/http/client'
import StrictExam from '../src/features/study/components/StrictExam.vue'
import { examDrafts } from '../src/features/study/utils/examDrafts'

vi.mock('../src/platform/http/client', () => ({ http: { get: vi.fn(), post: vi.fn() } }))
vi.mock('../src/shared/composables/useConfirm', () => ({ askConfirm: async () => true }))
const current = {
  state: 'open',
  writable: true,
  attempt_id: 'first-exam-2026',
  subject: '数学',
  year: 2026,
  revision: 3,
  answer: '原始稿',
  deadline: 100000,
  server_now: 0,
}
let view, auth
function button(label) {
  return view.findAll('button').find((b) => b.text() === label)
}
async function show() {
  view = mount(StrictExam, {
    attachTo: document.body,
    props: { subject: '数学', year: 2026, valid: true },
  })
  await button('开始或回查').trigger('click')
  await vi.waitFor(() => expect(button('回查场次').element.disabled).toBe(false))
}
beforeEach(async () => {
  vi.resetAllMocks()
  auth = useAuthStore()
  auth.user = { id: 71 }
  await activateAccount(71)
  await localAccountScope().db.syncMeta.clear()
  http.get.mockResolvedValue(current)
})
afterEach(async () => {
  view?.unmount()
  view = null
  await activateAccount(null)
})
it('同账号迟到的删除请求不能删掉另一版，换号也不能复用候选', async () => {
  const db = examDrafts(localAccountScope(), 71)
  const old = db.make(current, '旧稿')
  const fresh = db.make(current, '新稿', old.key)
  await db.put(old)
  await db.put(fresh)
  await db.remove(old)
  expect(await db.list()).toEqual([fresh])
  auth.user = { id: 72 }
  await activateAccount(72)
  await expect(db.list()).rejects.toThrow('账号已切换')
  expect(await examDrafts(localAccountScope(), 72).list()).toEqual([])
})
it('自动保存等待服务器时继续输入，下一次使用确认后的版本', async () => {
  await show()
  let ack
  http.post
    .mockImplementationOnce(
      () =>
        new Promise((r) => {
          ack = r
        }),
    )
    .mockResolvedValueOnce({ ...current, revision: 5, answer: '继续补充' })
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  const field = view.get('textarea')
  await field.setValue('第一版')
  await vi.advanceTimersByTimeAsync(1999)
  expect(http.post).not.toHaveBeenCalled()
  await vi.advanceTimersByTimeAsync(1)
  expect(field.element.readOnly).toBe(false)
  await field.setValue('继续补充')
  ack({ ...current, revision: 4, answer: '第一版' })
  await flushPromises()
  expect(field.element.value).toBe('继续补充')
  await vi.advanceTimersByTimeAsync(2000)
  expect(http.post).toHaveBeenCalledTimes(2)
  expect(http.post.mock.calls[1][1]).toMatchObject({
    action: 'save',
    answer: '继续补充',
    revision: 4,
  })
})
it('换号即清空旧考场，禁止迟到保存回执恢复旧答题稿', async () => {
  await show()
  let ack
  http.post.mockImplementationOnce(
    () =>
      new Promise((r) => {
        ack = r
      }),
  )
  await view.get('textarea').setValue('隔离稿')
  await button('保存答题稿').trigger('click')
  auth.user = { id: 72 }
  await activateAccount(72)
  ack({ ...current, answer: '隔离稿', revision: 4 })
  await flushPromises()
  expect(view.find('textarea').exists()).toBe(false)
  expect(view.text()).not.toContain('隔离稿')
  expect(await examDrafts(localAccountScope(), 72).list()).toEqual([])
})
it('封卷后仅可查看和清除自己未确认的空白候选，不得自动提交', async () => {
  const db = examDrafts(localAccountScope(), 71)
  await db.put(db.make(current, ''))
  http.get.mockResolvedValue({ ...current, writable: false, state: 'expired' })
  await show()
  expect(view.get('pre').text()).toContain('空白稿')
  expect(button('采用本地稿')).toBeUndefined()
  expect(button('提前交卷')).toBeUndefined()
  expect(http.post).not.toHaveBeenCalled()
})
it('回查失败不重发答卷，确认前不再次提交', async () => {
  await show()
  http.post.mockRejectedValue(new Error('响应丢失'))
  await view.get('textarea').setValue('未确认')
  await button('保存答题稿').trigger('click')
  await flushPromises()
  expect(button('提前交卷').element.disabled).toBe(true)
  http.get.mockRejectedValue(new Error('连接失败'))
  window.dispatchEvent(new Event('online'))
  await flushPromises()
  expect(http.post).toHaveBeenCalledTimes(1)
  expect(view.get('textarea').element.value).toBe('未确认')
})
it('迟到的封卷详情不允许覆盖新账号或替代当前答题稿', async () => {
  http.get.mockResolvedValueOnce({ ...current, state: 'submitted', writable: false })
  await show()
  http.get.mockResolvedValueOnce([
    { attempt_id: 'old', subject: '上次', sealed_at: 100, year: 2025, state: 'submitted' },
  ])
  await button('回看封卷记录').trigger('click')
  await flushPromises()
  let reply
  http.get.mockImplementationOnce(
    () =>
      new Promise((r) => {
        reply = r
      }),
  )
  await view.get('section[aria-label="封卷记录"] button').trigger('click')
  auth.user = { id: 72 }
  await activateAccount(72)
  reply({ answer: '旧答卷' })
  await flushPromises()
  expect(view.text()).not.toContain('旧答卷')
  expect(view.find('textarea').exists()).toBe(false)
})

it('按题号追加答题区并定位，保留旧稿和多行内容，重复题号不会覆盖', async () => {
  http.get.mockResolvedValueOnce(current)
  await show()
  const field = view.get('textarea')
  const number = view.get('input[aria-label="题号"]')
  await number.setValue('3')
  await button('添加答题区').trigger('click')
  expect(field.element.value).toBe('原始稿\n【第3题】\n')
  await field.setValue(field.element.value + '先求导\n再积分')
  await number.setValue('3')
  await button('添加答题区').trigger('click')
  expect(field.element.value).toBe('原始稿\n【第3题】\n先求导\n再积分')
  expect(view.text()).toContain('已填写 1 题')
  expect(view.text()).toContain('题号已存在')
  await button('第3题').trigger('click')
  expect(field.element.selectionStart).toBe('原始稿\n【第3题】\n'.length)
  expect(field.element.selectionEnd).toBe(field.element.selectionStart)
})

it('封卷按原稿标出空白和重复题号，普通行内文字不作题号', async () => {
  http.get.mockResolvedValueOnce({
    ...current,
    state: 'submitted',
    writable: false,
    answer: '见【第1题】\n【第2题】\n \n【第2题】\nB',
  })
  await show()
  expect(view.find('input[aria-label="题号"]').exists()).toBe(false)
  expect(view.text()).toContain('空白 1 题')
  expect(view.text()).toContain('题号重复')
  expect(view.findAll('.answer-jump')).toHaveLength(2)
  expect(view.get('textarea').element.readOnly).toBe(true)
})

const sealed = {
  ...current,
  state: 'submitted',
  sealed_at: 10,
  writable: false,
  answer: '【第1题】\n旧答卷',
}
const nextExam = { ...current, attempt_id: 'second-exam-2026', answer: '本场答题稿' }

async function openArchive() {
  http.get.mockResolvedValueOnce(sealed)
  await show()
  http.get.mockResolvedValueOnce([sealed])
  await button('回看封卷记录').trigger('click')
  await flushPromises()
  http.get.mockResolvedValueOnce(sealed)
  await view.get('section[aria-label="封卷记录"] button').trigger('click')
  await flushPromises()
}

it('另一设备开考后，回查自评收到在考限制时立即收起旧封卷及答题稿', async () => {
  await openArchive()
  expect(view.text()).toContain('旧答卷')
  let deny
  http.get.mockReturnValueOnce(new Promise((_, reject) => (deny = reject)))
  await button('逐题自评').trigger('click')
  await flushPromises()
  expect(button('收起封卷记录').element.disabled).toBe(true)
  expect(view.get('section[aria-label="封卷记录"] button').element.disabled).toBe(true)
  deny(Object.assign(new Error('严格模考尚未交卷'), { code: 40948, status: 409 }))
  await flushPromises()
  expect(view.text()).not.toContain('旧答卷')
  expect(view.find('textarea').exists()).toBe(false)
  expect(view.get('[role="alert"]').text()).toContain('在考')
  expect(button('开始或回查')).toBeDefined()
})

async function openScoring() {
  await openArchive()
  http.get.mockResolvedValueOnce([])
  await button('逐题自评').trigger('click')
  await flushPromises()
  await view.get('[aria-label$="判分依据"]').setValue('旧场自评依据')
}

it('严格场次只展示本场本地稿，另一场草稿交卷后仍可找回', async () => {
  const db = examDrafts(localAccountScope(), 71)
  const old = db.make(sealed, '前场未确认答案')
  const mine = db.make(nextExam, '本场未确认答案')
  await db.put(old)
  await db.put(mine)
  http.get.mockResolvedValueOnce(nextExam)
  await show()
  expect(view.findAll('pre').map((el) => el.text())).toEqual(['本场未确认答案'])
  expect(button('采用本地稿')).toBeDefined()
  http.get.mockResolvedValueOnce({ ...nextExam, state: 'expired', writable: false })
  await button('回查场次').trigger('click')
  await vi.waitFor(() => expect(button('回查场次').element.disabled).toBe(false))
  expect(view.text()).toContain('前场未确认答案')
  expect(await db.list()).toContainEqual(old)
  expect(http.post).not.toHaveBeenCalled()
})

it.each(['online', 'visibilitychange'])(
  '已封卷页收到 %s 后核实异端已开考，收起旧卷和自评',
  async (event) => {
    await openScoring()
    http.get.mockResolvedValueOnce({ ...nextExam, writable: false })
    const target = event === 'online' ? window : document
    target.dispatchEvent(new Event(event))
    await flushPromises()
    expect(http.get).toHaveBeenLastCalledWith('/v3/strict-exams/latest')
    expect(view.get('textarea').element.value).toBe('本场答题稿')
    expect(view.text()).not.toContain('旧答卷')
    expect(view.find('[aria-label$="判分依据"]').exists()).toBe(false)
    expect(button('接管答题')).toBeDefined()
  },
)

it('回查失败暂时收起封卷，再次确认没有在考时保留未提交的自评', async () => {
  await openScoring()
  http.get.mockRejectedValueOnce(new Error('断网'))
  window.dispatchEvent(new Event('online'))
  await flushPromises()
  expect(view.find('textarea').exists()).toBe(false)
  expect(view.get('section[aria-label="封卷记录"]').isVisible()).toBe(false)
  http.get.mockResolvedValueOnce(sealed)
  window.dispatchEvent(new Event('online'))
  await vi.waitFor(() => expect(view.get('section[aria-label="封卷记录"]').isVisible()).toBe(true))
  expect(view.get('[aria-label$="判分依据"]').element.value).toBe('旧场自评依据')
  expect(http.post).not.toHaveBeenCalled()
})

it('自评读取中恢复联网，回执结束后补查在考状态', async () => {
  await openScoring()
  let reply
  http.get.mockReturnValueOnce(new Promise((resolve) => (reply = resolve)))
  await button('回查自评').trigger('click')
  http.get.mockResolvedValueOnce(nextExam)
  window.dispatchEvent(new Event('online'))
  expect(button('回查场次').element.disabled).toBe(true)
  reply([])
  await flushPromises()
  expect(view.get('textarea').element.value).toBe('本场答题稿')
  expect(view.find('[aria-label$="判分依据"]').exists()).toBe(false)
})

it('持续前台时发现异端交卷，保留未确认稿且不自动提交', async () => {
  await show()
  let now = performance.now()
  vi.spyOn(performance, 'now').mockImplementation(() => now)
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval'] })
  await button('回查场次').trigger('click')
  await flushPromises()
  now += 29_800
  await vi.advanceTimersByTimeAsync(29_500)
  expect(http.get).toHaveBeenCalledTimes(2)
  const field = view.get('textarea')
  field.element.value = '手机未确认稿'
  await field.trigger('input', { isComposing: true })
  http.get.mockResolvedValueOnce(sealed)
  now += 500
  await vi.advanceTimersByTimeAsync(500)
  expect(view.get('textarea').element.readOnly).toBe(true)
  expect(view.get('textarea').element.value).toBe(sealed.answer)
  expect(view.get('pre').text()).toContain('手机未确认稿')
  expect(http.post).not.toHaveBeenCalled()
})

it.each([
  ['保存答题稿', 'save'],
  ['提前交卷', 'submit'],
])('前台回查卡住时仍可%s，迟到结果不能替换已确认稿', async (label, action) => {
  http.get.mockResolvedValue({ ...current, deadline: 32_000 })
  await show()
  let now = performance.now()
  vi.spyOn(performance, 'now').mockImplementation(() => now)
  vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout', 'setInterval', 'clearInterval'] })
  await button('回查场次').trigger('click')
  await flushPromises()
  let reply
  http.get.mockReturnValueOnce(new Promise((resolve) => (reply = resolve)))
  now += 30_500
  await vi.advanceTimersByTimeAsync(30_000)
  expect(reply).toBeTypeOf('function')
  await view.get('textarea').setValue('最终确认稿')
  const result = action === 'submit' ? sealed : current
  http.post.mockResolvedValueOnce({ ...result, revision: 4, answer: '最终确认稿' })
  await button(label).trigger('click')
  await flushPromises()
  expect(http.post).toHaveBeenCalledExactlyOnceWith(
    '/v3/strict-exams/' + current.attempt_id,
    expect.objectContaining({ action, answer: '最终确认稿' }),
  )
  expect(http.get.mock.lastCall[1].signal.aborted).toBe(true)
  reply(sealed)
  await flushPromises()
  expect(view.get('textarea').element.value).toBe('最终确认稿')
  expect(view.get('textarea').element.readOnly).toBe(action === 'submit')
})
