import { beforeEach, expect, it, vi } from 'vitest'
import { buildBackup } from '../src/utils/backup'

beforeEach(() => {
  vi.stubGlobal(
    'FileReader',
    class {
      readAsDataURL(blob) {
        blob.arrayBuffer().then(
          (buffer) => {
            this.result = `data:${blob.type};base64,${Buffer.from(buffer).toString('base64')}`
            this.onload()
          },
          (error) => this.onerror(error),
        )
      }
    },
  )
})

const database = (rows) =>
  Object.fromEntries(
    ['subjects', 'sessions', 'tasks', 'mistakes'].map((table) => [
      table,
      { toArray: async () => (table === 'mistakes' ? rows : [{ id: table }]) },
    ]),
  )

it('导出的 JSON 中题图和解析图均可还原，云端引用和元数据保留', async () => {
  const rows = [
    {
      id: 'm',
      analysis: '解析',
      history: [{ stage: 2 }],
      images: [new Blob(['question'], { type: 'image/png' }), 'mistake/cloud-key'],
      answerImages: [new Blob(['answer'], { type: 'image/jpeg' })],
    },
  ]
  const result = JSON.parse(
    JSON.stringify(await buildBackup(database(rows), { dailyGoalMin: 120 })),
  )
  const restored = (s) => Buffer.from(s.split(',')[1], 'base64').toString()
  expect(restored(result.mistakes[0].images[0])).toBe('question')
  expect(restored(result.mistakes[0].answerImages[0])).toBe('answer')
  expect(result.mistakes[0].images[1]).toBe('mistake/cloud-key')
  expect(result.mistakes[0]).toMatchObject({ analysis: '解析', history: [{ stage: 2 }] })
  expect(result.settings.dailyGoalMin).toBe(120)
  expect(result.sessions).toEqual([{ id: 'sessions' }])
  expect(rows[0].answerImages[0]).toBeInstanceOf(Blob)
})

it('空图片字段兼容旧记录', async () => {
  const result = await buildBackup(database([{ id: 'old' }]), {})
  expect(result.mistakes[0]).toMatchObject({ images: [], answerImages: [] })
})

it('图片读取失败使整个备份失败，不静默丢图', async () => {
  vi.stubGlobal(
    'FileReader',
    class {
      readAsDataURL() {
        this.onerror(new Error('read failed'))
      }
    },
  )
  await expect(
    buildBackup(database([{ id: 'm', answerImages: [new Blob(['bad'])] }]), {}),
  ).rejects.toThrow('read failed')
})

it('备份只保留恢复需要的本人学习字段和账号本地偏好', async () => {
  const db = database([
    { id: 'm', content: '本人练习', futureField: 'omit', history: [{ stage: 2, extra: 'omit' }] },
  ])
  db.name = 'yanshi_db_u42'
  db.kv = {
    get: async (key) => ({
      value:
        key === 'profile'
          ? { nickname: '合成', daily_goal_min: 90, extra: 'omit' }
          : { focusMin: 25, extra: 'omit' },
    }),
  }
  const result = await buildBackup(db, { extra: 'omit', dailyGoalMin: 999 })
  expect(result).toMatchObject({
    version: 5,
    ownerId: '42',
    settings: { dailyGoalMin: 90 },
    profile: { nickname: '合成' },
    mistakes: [{ id: 'm', content: '本人练习', history: [{ stage: 2 }] }],
  })
  expect(JSON.stringify(result)).not.toContain('omit')
})
it.each([false, true])('账号作用域失效即取消下载（切回=%s）', async (back) => {
  const { exportScopedBackup } = await import('../src/utils/backup')
  const db = database([])
  let handle = { id: 42 }
  const original = handle
  let resume
  db.tasks.toArray = () =>
    new Promise((resolve) => {
      resume = () => resolve([{ id: 't', title: '本机测试' }])
    })
  const scope = {
    db,
    assertCurrent() {
      if (handle !== original) throw Error('账号已切换')
    },
  }
  const download = vi.fn()
  const pending = exportScopedBackup(scope, download)
  handle = { id: null }
  if (back) handle = { id: 42 }
  resume()
  await expect(pending).rejects.toThrow('账号已切换')
  expect(download).not.toHaveBeenCalled()
})
it('稳定作用域仅交付一次 v5 备份', async () => {
  const { exportScopedBackup } = await import('../src/utils/backup')
  const download = vi.fn()
  const scope = { db: database([]), assertCurrent: vi.fn() }
  await exportScopedBackup(scope, download)
  expect(download).toHaveBeenCalledTimes(1)
  expect(download.mock.calls[0][0]).toMatchObject({ app: 'yanshi', version: 5 })
  expect(scope.assertCurrent).toHaveBeenCalledTimes(2)
})
