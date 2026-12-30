// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { syncState, resolveConflict } from '../src/sync/engine'
import ConflictDialog from '../src/components/ConflictDialog.vue'
import { confirmOk, confirmState } from '../src/composables/useConfirm'

vi.mock('../src/sync/engine', async () => {
  const { reactive } = await import('vue')
  return { syncState: reactive({ pendingConflicts: [] }), resolveConflict: vi.fn() }
})

it('对照本机和云端的任务内容，保存期间不重复提交，失败保留选择', async () => {
  syncState.pendingConflicts = [
    {
      id: 'one',
      type: 'task',
      label: '任务',
      localRecord: {
        title: '积分练习',
        estimatedMin: 30,
        dueDate: '2026-12-30',
        acceptCriteria: '写出推导',
      },
      serverRecord: { title: '线代复习', done: 1, scheduledDay: '2026-12-31' },
    },
    {
      id: 'two',
      type: 'task',
      label: '任务',
      localRecord: null,
      serverRecord: { title: '英语真题' },
    },
  ]
  const w = mount(ConflictDialog)
  expect(w.findAll('[role=dialog]')).toHaveLength(1)
  expect(w.text()).toContain('2 项需要确认')
  for (const detail of [
    '积分练习',
    '30 分钟',
    '截止 2026-12-30',
    '写出推导',
    '线代复习',
    '已完成',
    '排期 2026-12-31',
  ])
    expect(w.text()).toContain(detail)
  expect(w.text()).not.toContain('英语真题')
  let reject
  resolveConflict.mockImplementationOnce(
    () =>
      new Promise((_, fail) => {
        reject = fail
      }),
  )
  await w.get('.cloud').trigger('click')
  expect(w.get('.local').element.disabled).toBe(true)
  expect(resolveConflict).toHaveBeenCalledWith('one', 'cloud')
  reject(new Error('storage'))
  await flushPromises()
  expect(w.get('[role=alert]').text()).toContain('重试')
  resolveConflict.mockResolvedValueOnce('changed')
  await w.get('.local').trigger('click')
  await flushPromises()
  expect(w.get('[role=alert]').text()).toContain('重新核对')
  expect(resolveConflict).toHaveBeenCalledWith('one', 'local')
  w.unmount()
})

it.each(['replace', 'unmount'])('失效的放弃确认不能操作同名的新冲突（%s）', async (action) => {
  const entry = { id: 's', type: 'session', invalidSession: true, message: '起止时间缺失' }
  syncState.pendingConflicts = [entry]
  const w = mount(ConflictDialog)
  await w.get('.cloud').trigger('click')
  expect(confirmState.visible).toBe(true)
  if (action === 'replace') syncState.pendingConflicts = [{ ...entry, serverRevision: 4 }]
  else w.unmount()
  await flushPromises()
  const closed = !confirmState.visible
  confirmOk()
  await flushPromises()
  if (action === 'replace') w.unmount()
  expect(resolveConflict).not.toHaveBeenCalled()
  expect(closed).toBe(true)
})

it('原冲突仍在时确认放弃仅提交一次', async () => {
  syncState.pendingConflicts = [{ id: 's', type: 'session', invalidSession: true }]
  const w = mount(ConflictDialog)
  await w.get('.cloud').trigger('click')
  expect(w.get('.cloud').element.disabled).toBe(true)
  expect(resolveConflict).not.toHaveBeenCalled()
  confirmOk()
  await flushPromises()
  expect(resolveConflict).toHaveBeenCalledExactlyOnceWith('s', 'cloud')
  w.unmount()
})

it('删除冲突仍可辨认另一份任务，计时无效的场景只允许原来的放弃操作', async () => {
  syncState.pendingConflicts = [
    {
      id: 'two',
      type: 'task',
      label: '任务',
      localRecord: null,
      serverRecord: { title: '英语真题' },
    },
  ]
  const w = mount(ConflictDialog)
  expect(w.text()).toContain('已删除')
  expect(w.text()).toContain('英语真题')
  syncState.pendingConflicts = [
    { id: 's', type: 'session', invalidSession: true, message: '计时记录缺少起止时间' },
  ]
  await flushPromises()
  expect(w.find('.local').exists()).toBe(false)
  expect(w.get('.cloud').text()).toContain('确认后放弃本机无效修改')
  w.unmount()
})

it.each(['copies', 'changed', 'error'])(
  '已换到同编号的新冲突，旧结果 %s 不改变新弹窗',
  async (result) => {
    const first = { id: 'one', type: 'task', label: '任务', localRecord: { title: '第一条' } }
    syncState.pendingConflicts = [first]
    const pending = Promise.withResolvers()
    resolveConflict.mockReturnValueOnce(pending.promise)
    const w = mount(ConflictDialog)
    try {
      await w.get('.cloud').trigger('click')
      syncState.pendingConflicts = [{ ...first, localRecord: { title: '第二条' } }]
      await flushPromises()
      expect(w.text()).toContain('第二条')
      if (result === 'error') pending.reject(new Error('old'))
      else pending.resolve(result)
      await flushPromises()
      expect(w.find('[role=alert]').exists()).toBe(false)
      expect(w.get('.local').element.disabled).toBe(false)
    } finally {
      w.unmount()
    }
  },
)

it('等待旧冲突的结果不锁住下一条，旧回执也不能释放新操作', async () => {
  const pending = Promise.withResolvers()
  const second = Promise.withResolvers()
  resolveConflict.mockReturnValueOnce(pending.promise).mockReturnValueOnce(second.promise)
  syncState.pendingConflicts = [{ id: 'first', type: 'task', label: '任务' }]
  const w = mount(ConflictDialog)
  try {
    await w.get('.cloud').trigger('click')
    syncState.pendingConflicts = [{ id: 'second', type: 'task', label: '任务' }]
    await flushPromises()
    expect(w.get('.local').element.disabled).toBe(false)
    await w.get('.local').trigger('click')
    pending.resolve('copies')
    await flushPromises()
    expect(w.get('.cloud').element.disabled).toBe(true)
    expect(w.find('[role=alert]').exists()).toBe(false)
    second.resolve('changed')
    await flushPromises()
    expect(w.get('[role=alert]').text()).toContain('重新核对')
    expect(w.get('.cloud').element.disabled).toBe(false)
  } finally {
    w.unmount()
  }
})

it.each([
  { type: 'task', serverRecord: { type: 'subject', name: '科目' } },
  { ambiguousTypes: true, serverRecord: null },
])('不同类型共用编号时只提示保留与核对，不提供相互覆盖按钮 %o', async (entry) => {
  syncState.pendingConflicts = [{ id: 'reused', label: '学习记录', ...entry }]
  const w = mount(ConflictDialog)
  try {
    expect(w.text()).toContain('不同类型')
    expect(w.text()).not.toContain('已删除')
    expect(w.find('.local').exists()).toBe(false)
    expect(w.get('button').text()).toBe('稍后处理')
    await w.get('button').trigger('click')
    expect(w.find('[role=dialog]').exists()).toBe(false)
    expect(syncState.pendingConflicts).toHaveLength(1)
    expect(resolveConflict).not.toHaveBeenCalled()
  } finally {
    w.unmount()
  }
})

it.each([
  [
    'profile',
    { nickname: '另一窗口', signature: '', notify_enabled: false },
    { nickname: '初始名字', signature: '原签名', notify_enabled: true },
    ['另一窗口', '初始名字', '（空）', '原签名', '已关闭', '已开启'],
  ],
  [
    'preferences',
    { focusMin: 45, majorTrack: 'stem', planningBudgetMin: 120 },
    { focusMin: 25, majorTrack: 'general', planningBudgetMin: 0 },
    ['45', '25', '理工科', '通用考研', '120 分钟', '未设置'],
  ],
])('对照 %s 冲突的字段，隐藏未知数据，保持版本选择不变', async (type, local, cloud, values) => {
  const id = type === 'profile' ? 'profile' : 'learning-settings'
  syncState.pendingConflicts = [
    {
      id,
      type,
      label: '设置',
      localRecord: { value: { ...local, unknown: '私密字段' } },
      serverRecord: { value: cloud },
    },
  ]
  const w = mount(ConflictDialog)
  for (const value of values) expect(w.text()).toContain(value)
  expect(w.text()).not.toContain('私密字段')
  await w.get('.cf-btn.local').trigger('click')
  await flushPromises()
  expect(resolveConflict).toHaveBeenCalledWith(id, 'local')
  w.unmount()
})

it.each([
  [
    'subject',
    { name: '数学', archived: 1 },
    { name: '英语', archived: 0 },
    ['数学', '英语', '已归档', '使用中'],
  ],
  [
    'timeNode',
    { value: { node_name: '初试', target_date: '2027-11-28' } },
    { value: { node_name: '复试', target_date: '2028-02-29' } },
    ['初试', '复试', '2028-02-29'],
  ],
  [
    'session',
    { date: '2026-02-01', mode: 'timer', actualSec: 300, note: '做题', status: 'quit' },
    { date: '2026-02-01', mode: 'stopwatch', actualSec: 600, note: '整理错题', status: 'done' },
    ['做题', '整理错题', '05:00', '10:00'],
  ],
  [
    'mistake',
    { content: '本机题目', analysis: '先代入' },
    { content: '云端题目', analysis: '先化简' },
    ['本机题目', '云端题目', '先代入', '先化简'],
  ],
])('云端冲突对照 %s 的真实内容，忽略额外元数据', (type, local, cloud, values) => {
  syncState.pendingConflicts = [
    {
      id: 'a',
      type,
      label: '记录',
      localRecord: { type, ...local },
      serverRecord: { type, ...cloud, unknown: '内部字段' },
    },
  ]
  const w = mount(ConflictDialog)
  for (const value of values) expect(w.text()).toContain(value)
  expect(w.text()).not.toContain('内部字段')
  w.unmount()
})

it('题图和解析图逐张加载后才允许选择，重试和切换不会继承旧图状态', async () => {
  const entry = (id) => ({
    id,
    type: 'mistake',
    label: '错题',
    localRecord: { type: 'mistake', content: '本机', images: ['q'] },
    serverRecord: { type: 'mistake', content: '另一版', answerImages: ['a'] },
  })
  syncState.pendingConflicts = [entry('first')]
  const image = {
    name: 'VerifiedAttachmentImage',
    props: ['imageKey'],
    emits: ['decoded', 'unavailable'],
    template: '<span class="test-image"/>',
  }
  const w = mount(ConflictDialog, { global: { stubs: { VerifiedAttachmentImage: image } } })
  const disabled = () => w.get('.cf-btn.cloud').element.disabled
  const pictures = () => w.findAllComponents(image)
  expect(disabled()).toBe(true)
  expect(pictures()).toHaveLength(2)
  pictures()[0].vm.$emit('decoded', 'q')
  pictures()[1].vm.$emit('unavailable')
  await flushPromises()
  expect(disabled()).toBe(true)
  await w.get('.retry-pictures').trigger('click')
  for (const p of pictures()) p.vm.$emit('decoded', p.props('imageKey'))
  await flushPromises()
  expect(disabled()).toBe(false)
  syncState.pendingConflicts = [entry('next')]
  await flushPromises()
  expect(disabled()).toBe(true)
  w.unmount()
})

it('历史错题的异常复习字段不能打断核对，未上传原图阻止选用云端', async () => {
  syncState.pendingConflicts = [
    {
      id: 'legacy',
      type: 'mistake',
      label: '错题',
      localRecord: { type: 'mistake', content: '原题', history: '无法识别' },
      serverRecord: null,
    },
  ]
  resolveConflict.mockResolvedValueOnce('originals')
  const w = mount(ConflictDialog)
  expect(w.text()).toContain('原题')
  expect(w.text()).toContain('已删除')
  await w.get('.cf-btn.cloud').trigger('click')
  await flushPromises()
  expect(w.get('[role=alert]').text()).toContain('尚未上传的原图')
  expect(w.get('.cf-btn.cloud').element.disabled).toBe(true)
  expect(w.get('.cf-btn.local').element.disabled).toBe(false)
  await w.get('.defer').trigger('click')
  expect(w.find('[role=dialog]').exists()).toBe(false)
  expect(syncState.pendingConflicts).toHaveLength(1)
  w.unmount()
})

it('同名任务仍能比较科目、时段与原排期，隐藏额外字段', async () => {
  const task = { type: 'task', title: '精读', subjectId: '英语', dayPeriod: 'morning' }
  syncState.pendingConflicts = [
    {
      id: 'course',
      type: 'task',
      label: '任务',
      localRecord: {
        ...task,
        originalScheduledDay: '2026-12-03',
        privateField: '不显示',
        nickname: '不显示跨类型字段',
      },
      serverRecord: { ...task, subjectId: '政治', dayPeriod: 'evening' },
    },
  ]
  const w = mount(ConflictDialog)
  try {
    for (const detail of ['英语', '上午', '2026-12-03', '政治', '晚上'])
      expect(w.text()).toContain(detail)
    expect(w.text()).not.toContain('不显示')
  } finally {
    w.unmount()
  }
})

it('暂缓只作用于当前副本，重登后的同编号冲突仍可处理', async () => {
  const conflict = { id: 'one', type: 'task', label: '任务' }
  syncState.pendingConflicts = [{ ...conflict, localRecord: { title: '甲的任务' } }]
  const w = mount(ConflictDialog)
  try {
    expect(w.text()).toContain('数据与关于')
    await w.get('.defer').trigger('click')
    expect(w.find('[role=dialog]').exists()).toBe(false)
    expect(syncState.pendingConflicts).toHaveLength(1)
    expect(resolveConflict).not.toHaveBeenCalled()
    syncState.pendingConflicts = []
    await flushPromises()
    syncState.pendingConflicts = [{ ...conflict, localRecord: { title: '乙的任务' } }]
    await flushPromises()
    expect(w.text()).toContain('乙的任务')
    expect(w.text()).not.toContain('甲的任务')
  } finally {
    w.unmount()
  }
})
