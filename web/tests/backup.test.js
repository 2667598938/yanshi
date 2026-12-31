import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { activateAccount, localAccountScope } from '../src/db'
import { restoreBackup } from '../src/utils/restore'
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

afterEach(async () => {
  const scope = localAccountScope()
  if (scope.db.name.endsWith('_u31')) {
    await scope.db.delete()
    await activateAccount(null)
  }
})

it('上传后未绑定的原图随备份恢复到新库，不混入移除项、其他错题或同步状态', async () => {
  await activateAccount(31)
  const { db } = localAccountScope()
  const original = (image, text) => ({ image, blob: new Blob([text], { type: 'image/png' }) })
  await db.mistakes.bulkPut([
    { id: 'm', images: ['cloud', 'q'], answerImages: ['a'] },
    { id: 'other', images: ['q'] },
  ])
  await db.syncMeta.put({
    key: 'mistakeUpload:m',
    value: [original('a', 'answer'), original('old', 'discard'), original('q', 'question')],
  })
  const serialized = JSON.stringify(await buildBackup(db, {}))
  expect(serialized).not.toContain('mistakeUpload:')
  expect(serialized).not.toContain(Buffer.from('discard').toString('base64'))
  expect((await db.mistakes.get('m')).images).toEqual(['cloud', 'q'])
  expect((await db.syncMeta.get('mistakeUpload:m')).value).toHaveLength(3)
  await db.delete()
  await activateAccount(31)
  await restoreBackup(JSON.parse(serialized))
  const fresh = localAccountScope().db
  const row = await fresh.mistakes.get('m')
  expect(row.images[0]).toBe('cloud')
  expect(await row.images[1].text()).toBe('question')
  expect(await row.answerImages[0].text()).toBe('answer')
  expect((await fresh.mistakes.get('other')).images).toEqual(['q'])
  expect(await fresh.outbox.count()).toBe(2)
})

it('待绑定原图损坏时阻止导出，不能把失效键当作完整备份', async () => {
  await activateAccount(31)
  const { db } = localAccountScope()
  await db.mistakes.put({ id: 'm', answerImages: ['pending'] })
  await db.syncMeta.put({ key: 'mistakeUpload:m', value: [{ image: 'pending', blob: null }] })
  await expect(buildBackup(db, {})).rejects.toThrow()
})
