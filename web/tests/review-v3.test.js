// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { beforeEach, afterEach, it, expect, vi } from 'vitest'
import ClozeView from '../src/features/study/pages/ClozeView.vue'
import PapersView from '../src/features/study/pages/PapersView.vue'
import RetestView from '../src/features/study/pages/RetestView.vue'

vi.mock('../src/shared/composables/useConfirm',()=>({askConfirm:vi.fn().mockResolvedValue(true)}))
const mocks = vi.hoisted(() => ({
  http: { get: vi.fn(), post: vi.fn(), put: vi.fn(), del: vi.fn() },
}))
vi.mock('../src/platform/http/client', () => ({ http: mocks.http }))

const clozeSeed = [
  {
    id: 1,
    front: '____ 是马克思主义中国化时代化的最新成果',
    answer: '习近平新时代中国特色社会主义思想',
    subject: '政治',
    created_at: '2026-12-01T00:00:00Z',
    updated_at: '2026-12-01T00:00:00Z',
  },
  {
    id: 2,
    front: '极限存在的充要条件是 ____',
    answer: '左右极限存在且相等',
    subject: '数学',
    created_at: '2026-12-01T00:00:00Z',
    updated_at: '2026-12-01T00:00:00Z',
  },
]
const paperSeed = [
  {
    id: 11,
    year: 2024,
    subject: '数学',
    score: 120,
    attempt: 1,
    created_at: '2026-12-01T00:00:00Z',
  },
  {
    id: 12,
    year: 2024,
    subject: '数学',
    score: 135,
    attempt: 2,
    created_at: '2026-12-01T00:00:00Z',
  },
  {
    id: 13,
    year: 2025,
    subject: '数学',
    score: 110,
    attempt: 1,
    created_at: '2026-12-01T00:00:00Z',
  },
]

let wrapper
beforeEach(() => {
  mocks.http.get.mockReset()
  mocks.http.post.mockReset()
  mocks.http.del.mockReset()
  mocks.http.get.mockResolvedValue([])
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = null
})

async function mountView(View, seed) {
  // 深拷贝：视图 add 时会 push/unshift 到返回数组，就地改会污染共享种子
  mocks.http.get.mockResolvedValue(seed.map((r) => ({ ...r })))
  wrapper = mount(View)
  await flushPromises()
  return wrapper
}
function buttonByText(text) {
  return wrapper.findAll('button').find((b) => b.text().trim() === text)
}

// ---- 挖空背诵 ----
it('挖空卡片默认隐藏答案，逐张揭示与全部揭示都生效', async () => {
  await mountView(ClozeView, clozeSeed)
  expect(wrapper.text()).toContain('____ 是马克思主义中国化时代化的最新成果')
  expect(wrapper.text()).not.toContain('习近平新时代中国特色社会主义思想')
  expect(wrapper.text()).not.toContain('左右极限存在且相等')
  await buttonByText('揭示答案').trigger('click')
  expect(wrapper.text()).toContain('习近平新时代中国特色社会主义思想')
  expect(wrapper.text()).not.toContain('左右极限存在且相等')
  await buttonByText('全部揭示').trigger('click')
  expect(wrapper.text()).toContain('左右极限存在且相等')
})

it('新增挖空卡片调 POST，科目留空时传 null；删除调 DELETE', async () => {
  const created = {
    id: 3,
    front: '新卡片 ____',
    answer: '新答案',
    subject: null,
    created_at: '',
    updated_at: '',
  }
  mocks.http.post.mockResolvedValue(created)
  await mountView(ClozeView, clozeSeed)
  await wrapper.get('textarea').setValue('新卡片 ____')
  const inputs = wrapper.findAll('.form-card .field input')
  await inputs[0].setValue('新答案')
  await buttonByText('新增卡片').trigger('click')
  await flushPromises()
  expect(mocks.http.post).toHaveBeenCalledWith('/v3/cloze-cards', {
    front: '新卡片 ____',
    answer: '新答案',
    subject: null,
  })
  expect(wrapper.text()).toContain('新卡片 ____')
  await buttonByText('删除').trigger('click')
  await flushPromises()
  expect(mocks.http.del).toHaveBeenCalledWith('/v3/cloze-cards/3')
})

it('挖空卡片为空时显示真实空态，不编造演示卡片', async () => {
  await mountView(ClozeView, [])
  expect(wrapper.text()).toContain('还没有挖空卡片')
  expect(wrapper.text()).not.toContain('习近平新时代')
})

// ---- 真题套卷矩阵 ----
it('套卷矩阵按年×科目展示一刷/二刷分，均分只按真实记录算', async () => {
  await mountView(PapersView, paperSeed)
  expect(wrapper.text()).toContain('一刷 120')
  expect(wrapper.text()).toContain('二刷 135')
  expect(wrapper.text()).toContain('一刷均分')
  // 一刷均分 = (120 + 110) / 2 = 115.0；二刷均分 = 135.0
  expect(wrapper.text()).toContain('115.0 分')
  expect(wrapper.text()).toContain('135.0 分')
  expect(wrapper.text()).not.toContain('76')
})

it('点击矩阵格子预填年份科目，保存得分调 POST；记错可删除重记', async () => {
  mocks.http.post.mockResolvedValue({
    id: 14,
    year: 2025,
    subject: '数学',
    score: 128,
    attempt: 2,
    created_at: '',
  })
  await mountView(PapersView, paperSeed)
  // 点 2025 年数学格：已有一刷未记二刷，默认刷次应为二刷
  const cell = wrapper.findAll('.matrix tbody td').find((td) => td.text().includes('一刷 110'))
  await cell.trigger('click')
  expect(wrapper.get('[aria-label="刷次"]').element.value).toBe('2')
  const inputs = wrapper.findAll('.form-grid input')
  await inputs[2].setValue(128)
  await buttonByText('保存得分').trigger('click')
  await flushPromises()
  expect(mocks.http.post).toHaveBeenCalledWith('/v3/paper-scores', {
    year: 2025,
    subject: '数学',
    score: 128,
    attempt: 2,
  })
  await buttonByText('删除重记').trigger('click')
  await flushPromises()
  // 记录列表按年份倒序，第一条是 2025 年一刷（id 13）
  expect(mocks.http.del).toHaveBeenCalledWith('/v3/paper-scores/13')
})

it('分数趋势是按数据画的手写 SVG，一刷/二刷各一条折线', async () => {
  await mountView(PapersView, paperSeed)
  const svg = wrapper.find('svg.trend')
  expect(svg.exists()).toBe(true)
  const lines = svg.findAll('polyline')
  expect(lines).toHaveLength(2)
  // 一刷两年两点，二刷一年一点
  expect(lines[0].attributes('points').split(' ').filter(Boolean)).toHaveLength(2)
  expect(lines[1].attributes('points').split(' ').filter(Boolean)).toHaveLength(1)
  expect(svg.findAll('circle')).toHaveLength(3)
  expect(lines[0].attributes('stroke')).toBe('#4f46e5')
  expect(lines[1].attributes('stroke')).toBe('#059669')
})

it('套卷无记录时均分显示暂无记录且不画趋势', async () => {
  await mountView(PapersView, [])
  expect(wrapper.text()).toContain('暂无记录')
  expect(wrapper.find('svg.trend').exists()).toBe(false)
})

it('从已有二刷的试卷继续三刷，矩阵、记录和趋势显示真实刷次', async () => {
  const third = { id: 16, year: 2024, subject: '数学', score: 142, attempt: 3, created_at: '' }
  mocks.http.post.mockResolvedValue(third)
  await mountView(PapersView, paperSeed)
  const cell = wrapper.findAll('.matrix tbody td').find((td) => td.text().includes('二刷 135'))
  await cell.trigger('click')
  expect(wrapper.get('[aria-label="刷次"]').element.value).toBe('3')
  await wrapper.findAll('.form-grid input')[2].setValue(142)
  await buttonByText('保存得分').trigger('click')
  await flushPromises()
  expect(mocks.http.post).toHaveBeenCalledWith('/v3/paper-scores', {
    year: 2024,
    subject: '数学',
    score: 142,
    attempt: 3,
  })
  expect(cell.text()).toContain('第 3 次 142')
  expect(wrapper.get('.record-list').text()).toContain('第 3 次')
  expect(wrapper.findAll('svg.trend polyline')).toHaveLength(3)
  expect(wrapper.findAll('svg.trend title').some((node) => node.text().includes('第 3 次'))).toBe(
    true,
  )
})

it('不同科目的手工录分不直接平均，选择一门后显示该科趋势', async () => {
  await mountView(PapersView, [
    ...paperSeed,
    { id: 17, year: 2024, subject: '自建科目', score: 88, attempt: 1 },
  ])
  expect(wrapper.get('.summary-row').text()).toContain('按科目查看')
  expect(wrapper.find('svg.trend').exists()).toBe(false)
  await wrapper.get('[aria-label="按科目筛选"]').setValue('自建科目')
  expect(wrapper.get('.summary-row').text()).toContain('88.0 分')
  expect(wrapper.find('svg.trend').exists()).toBe(true)
})

it('套卷和二刷视图从下一页恢复历史，保留最早和最后的记录', async () => {
  const first = { id: 1, year: 2024, subject: '数学', score: 120, attempt: 1 }
  const second = { id: 201, year: 2024, subject: '数学', score: 135, attempt: 2 }
  const page = [
    first,
    ...Array.from({ length: 199 }, (_, index) => ({
      id: index + 2,
      year: 2024,
      subject: '数学',
      score: 140,
      attempt: index + 3,
    })),
  ]
  for (const View of [PapersView, RetestView]) {
    mocks.http.get.mockReset()
    mocks.http.get
      .mockResolvedValueOnce(page.map((row) => ({ ...row })))
      .mockResolvedValueOnce([second])
    wrapper = mount(View)
    await flushPromises()
    expect(mocks.http.get.mock.calls).toEqual([
      ['/v3/paper-scores', { query: { after_id: 0, limit: 200 } }],
      ['/v3/paper-scores', { query: { after_id: 200, limit: 200 } }],
    ])
    expect(wrapper.text()).toContain('135')
    expect(wrapper.text()).toContain('120')
    wrapper.unmount()
    wrapper = null
  }
})

it.each([
  ['套卷', PapersView],
  ['二刷', RetestView],
])('%s在第二页断线时隐藏未确认的统计并允许页内重试', async (label, View) => {
  const history = Array.from({ length: 401 }, (_, index) => ({
    id: index + 1,
    year: 2024,
    subject: '数学',
    score: index === 400 ? 135 : 120,
    attempt: index === 400 ? 2 : index === 0 ? 1 : index + 2,
  }))
  let finishRetry
  mocks.http.get
    .mockResolvedValueOnce(history.slice(0, 200))
    .mockRejectedValueOnce(new Error('网络中断'))
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          finishRetry = resolve
        }),
    )
    .mockResolvedValueOnce(history.slice(200, 400))
    .mockResolvedValueOnce(history.slice(400))
  wrapper = mount(View)
  await flushPromises()

  expect(wrapper.get('[role="alert"]').text()).toContain('历史得分加载失败')
  expect(wrapper.find('.summary-row').exists()).toBe(false)
  expect(wrapper.text()).not.toMatch(/暂无记录|暂无可绘制|还没有一刷记录/)
  if (label === '套卷') {
    const inputs = wrapper.findAll('.form-grid input')
    await inputs[1].setValue('数学')
    await inputs[2].setValue(150)
    expect(buttonByText('保存得分').element.disabled).toBe(true)
    await buttonByText('保存得分').trigger('click')
  }
  expect(mocks.http.post).not.toHaveBeenCalled()

  await buttonByText('重试加载').trigger('click')
  expect(wrapper.text()).toContain('加载中')
  if (label === '套卷') {
    expect(buttonByText('保存得分').element.disabled).toBe(true)
    await buttonByText('保存得分').trigger('click')
  }
  expect(mocks.http.post).not.toHaveBeenCalled()
  finishRetry(history.slice(0, 200))
  await flushPromises()

  expect(mocks.http.get.mock.calls.map(([, { query }]) => query.after_id)).toEqual([
    0, 200, 0, 200, 400,
  ])
  expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  expect(wrapper.text()).toContain('135')
  if (label === '套卷') {
    expect(wrapper.findAll('.record-list li')).toHaveLength(401)
    mocks.http.post.mockResolvedValue({
      id: 402,
      year: new Date().getFullYear(),
      subject: '数学',
      score: 150,
      attempt: 1,
    })
    await buttonByText('保存得分').trigger('click')
    await flushPromises()
    expect(mocks.http.post).toHaveBeenCalledTimes(1)
    expect(wrapper.findAll('.record-list li')).toHaveLength(402)
    expect(wrapper.get('.record-list').text()).toContain('150 分')
  } else {
    expect(wrapper.text()).toContain('+15.0 分')
  }
})

// ---- 二刷 / 重测工作台 ----
it('二刷工作台只列已有一刷的套卷，展示一刷 vs 二刷对比与变化', async () => {
  await mountView(RetestView, paperSeed)
  expect(wrapper.text()).toContain('2024 年 · 数学')
  expect(wrapper.text()).toContain('2025 年 · 数学')
  expect(wrapper.text()).toContain('二刷未记')
  // 2024：135 - 120 = +15.0
  expect(wrapper.text()).toContain('+15.0 分')
  expect(wrapper.text()).toContain('已完成二刷')
})

it('进入二刷后记录二刷分调 POST attempt=2；已记二刷可删除重记', async () => {
  mocks.http.post.mockResolvedValue({
    id: 15,
    year: 2025,
    subject: '数学',
    score: 125,
    attempt: 2,
    created_at: '',
  })
  await mountView(RetestView, paperSeed)
  await buttonByText('进入二刷').trigger('click')
  await wrapper.get('.score-input').setValue(125)
  await buttonByText('保存二刷').trigger('click')
  await flushPromises()
  expect(mocks.http.post).toHaveBeenCalledWith('/v3/paper-scores', {
    year: 2025,
    subject: '数学',
    score: 125,
    attempt: 2,
  })
  expect(wrapper.text()).toContain('二刷平均变化')
  // 保存后 2025 年排在第一位，第一个删除按钮对应刚建的二刷记录 id 15
  await buttonByText('删除二刷重记').trigger('click')
  await flushPromises()
  expect(mocks.http.del).toHaveBeenCalledWith('/v3/paper-scores/15')
})

it('二刷工作台无一刷记录时显示真实空态', async () => {
  await mountView(RetestView, [])
  expect(wrapper.text()).toContain('还没有一刷记录')
})

it('二刷平均变化按科目和满分分别计算，量纲不同不展示虚假进步', async () => {
  await mountView(RetestView, [
    ...paperSeed,
    { id: 21, year: 2024, subject: '政治', score: 65, total_score: 100, attempt: 1 },
    { id: 22, year: 2024, subject: '政治', score: 70, total_score: 100, attempt: 2 },
    { id: 23, year: 2023, subject: '政治', score: 67, total_score: 100, attempt: 1 },
    { id: 24, year: 2023, subject: '政治', score: 128, total_score: 150, attempt: 2 },
  ])
  expect(wrapper.get('.summary-row').text()).toContain('按科目查看')
  expect(wrapper.text()).toContain('满分口径不同')
  expect(wrapper.text()).not.toContain('+61.0 分')
})

it('录分限制满分，按同一科目和知识点汇总错因', async () => {
  const row = { year: 2024, subject: '政治', score: 73, total_score: 100, attempt: 1,
    elapsed_min: 160, weak_point: '剩余价值', error_reason: 'concept' }
  await mountView(PapersView, [{ ...row, id: 1 }, { ...row, id: 2, subject:'其他' }])
  mocks.http.post.mockResolvedValue({ ...row, id: 3, attempt: 2 })
  const inputs = wrapper.findAll('.form-grid input')
  await inputs[0].setValue(2024)
  await inputs[1].setValue('政治')
  await inputs[2].setValue(101)
  await inputs[3].setValue(2)
  await wrapper.get('[aria-label="满分"]').setValue(100)
  expect(buttonByText('保存得分').element.disabled).toBe(true)
  await inputs[2].setValue(73)
  await wrapper.get('[aria-label="用时"]').setValue(160)
  await wrapper.get('[aria-label="薄弱知识点"]').setValue('剩余价值')
  await wrapper.get('[aria-label="主要错因"]').setValue('concept')
  await buttonByText('保存得分').trigger('click')
  await flushPromises()
  expect(mocks.http.post).toHaveBeenCalledWith('/v3/paper-scores', { ...row, attempt: 2 })
  expect(wrapper.text()).toContain('政治 · 剩余价值 × 2')
  expect(wrapper.text()).toContain('73.0%')
})

it('到期整卡显示和查看版本须先确认，全部揭示只涉及当前筛选的卡片', async () => {
  const cards = clozeSeed.map((row) => ({ ...row, version: 1 }))
  await mountView(ClozeView, cards)
  mocks.http.post.mockRejectedValueOnce(new Error('回执丢失'))
  await buttonByText('揭示答案').trigger('click')
  await flushPromises()
  expect(wrapper.text()).not.toContain(cards[0].answer)
  expect(wrapper.text()).toContain('回执丢失')
  await wrapper.get('[aria-label="按科目筛选"]').setValue('数学')
  mocks.http.post.mockResolvedValueOnce({ confirmed: [2] })
  await buttonByText('全部揭示').trigger('click')
  await flushPromises()
  expect(mocks.http.post).toHaveBeenLastCalledWith('/v3/cloze-cards/reveal', {
    cards: [{ id: 2, version: 1, created_at: cards[1].created_at, practice_occurrence: null }],
  })
  await wrapper.get('[aria-label="按科目筛选"]').setValue('')
  expect(wrapper.text()).not.toContain(cards[0].answer)
  expect(wrapper.text()).toContain(cards[1].answer)
  mocks.http.post.mockResolvedValueOnce({ confirmed: [2] })
  await buttonByText('查看版本 · 1').trigger('click')
  await flushPromises()
  expect(mocks.http.get).toHaveBeenCalledTimes(1)
})
