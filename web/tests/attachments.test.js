import { useAuthStore } from '../src/stores/auth'
import { beforeEach, afterEach, expect, it, vi } from 'vitest'
import { db, activateAccount } from '../src/db'
import { attachmentApi } from '../src/api'
import { flushMistakeImages } from '../src/sync/attachments'

vi.mock('../src/api', () => ({ attachmentApi: { uploadImage: vi.fn() } }))
beforeEach(async () => {
  await activateAccount(31)
  useAuthStore().$patch({ user: { id: 31 }, accessToken: 'synthetic' })
})
afterEach(async () => {
  await db.delete()
})

it.each(['images', 'answerImages'])('%s 首张网络失败保留全部原图和顺序', async (field) => {
  const images = [new Blob(['first']), 'existing/key.jpg', new Blob(['last'])]
  await db.mistakes.add({ id: 'm', [field]: images })
  attachmentApi.uploadImage.mockRejectedValue(new Error('offline'))
  expect(await flushMistakeImages()).toEqual([])
  const saved = (await db.mistakes.get('m'))[field]
  expect(saved).toHaveLength(3)
  expect(await saved[0].text()).toBe('first')
  expect(saved[1]).toBe('existing/key.jpg')
  expect(await saved[2].text()).toBe('last')
})

it('中途 503 后重试只上传剩余图片，两组图片均保留', async () => {
  await db.mistakes.add({
    id: 'm',
    images: [new Blob(['a']), new Blob(['b']), new Blob(['c'])],
    answerImages: [new Blob(['answer'])],
  })
  attachmentApi.uploadImage
    .mockResolvedValueOnce({ key: 'key/a' })
    .mockRejectedValueOnce(Object.assign(new Error('unavailable'), { status: 503 }))
    .mockResolvedValueOnce({ key: 'key/answer' })
  expect(await flushMistakeImages()).toEqual([])
  const partial = await db.mistakes.get('m')
  expect(partial.images).toHaveLength(3)
  expect(partial.images[0]).toBe('key/a')
  expect(await partial.images[1].text()).toBe('b')
  expect(await partial.images[2].text()).toBe('c')
  expect(partial.answerImages).toEqual(['key/answer'])
  attachmentApi.uploadImage
    .mockResolvedValueOnce({ key: 'key/b' })
    .mockResolvedValueOnce({ key: 'key/c' })
  const completed = await flushMistakeImages()
  expect(completed[0].images).toEqual(['key/a', 'key/b', 'key/c'])
  expect(attachmentApi.uploadImage).toHaveBeenCalledTimes(5)
})

it('4xx 失败保留该图，其他图片可成功补传', async () => {
  await db.mistakes.add({ id: 'm', images: [new Blob(['bad']), new Blob(['good'])] })
  attachmentApi.uploadImage
    .mockRejectedValueOnce(Object.assign(new Error('bad image'), { status: 400 }))
    .mockResolvedValueOnce({ key: 'key/good' })
  expect(await flushMistakeImages()).toEqual([])
  const saved = await db.mistakes.get('m')
  expect(await saved.images[0].text()).toBe('bad')
  expect(saved.images[1]).toBe('key/good')
})

it('一条错题的图片格式被拒绝时，仍补传下一条的解析图', async () => {
  await db.mistakes.bulkAdd([
    { id: 'a', images: [new Blob(['bad'])] },
    { id: 'b', answerImages: [new Blob(['good'])] },
  ])
  attachmentApi.uploadImage
    .mockRejectedValueOnce(Object.assign(new Error('unsupported'), { status: 415 }))
    .mockResolvedValueOnce({ key: 'key/good' })
  const completed = await flushMistakeImages()
  expect(completed).toEqual([{ id: 'b', answerImages: ['key/good'] }])
  expect(await (await db.mistakes.get('a')).images[0].text()).toBe('bad')
})

it('图片键落库和记录入队同一事务，入队失败时原图仍可重试', async () => {
  await db.mistakes.add({ id: 'm', images: [new Blob(['offline'])] })
  attachmentApi.uploadImage.mockResolvedValue({ key: 'key/ok' })
  const reject = vi.fn(async () => {
    throw new Error('队列写入失败')
  })
  await expect(flushMistakeImages(reject)).rejects.toThrow('队列写入失败')
  expect(await (await db.mistakes.get('m')).images[0].text()).toBe('offline')
  const accept = vi.fn()
  await flushMistakeImages(accept)
  expect(accept).toHaveBeenCalledWith(
    'mistakes',
    { id: 'm', images: ['key/ok'] },
    { id: 'm', images: [expect.any(Blob)] },
  )
})

it('两个窗口分别成功补传不同图片时，合并已有图片键且不重复上传', async () => {
  await db.mistakes.add({ id: 'm', images: [new Blob(['a']), new Blob(['b'])] })
  attachmentApi.uploadImage
    .mockImplementationOnce(async () => {
      await db.mistakes.update('m', { images: ['key/a', new Blob(['b'])] })
      throw Object.assign(new Error('unsupported'), { status: 415 })
    })
    .mockResolvedValueOnce({ key: 'key/b' })
  const enqueue = vi.fn()
  await flushMistakeImages(enqueue)
  const saved = { id: 'm', images: ['key/a', 'key/b'] }
  expect(await db.mistakes.get('m')).toEqual(saved)
  expect(enqueue).toHaveBeenCalledWith('mistakes', saved, {
    id: 'm',
    images: ['key/a', expect.any(Blob)],
  })
  await flushMistakeImages(enqueue)
  expect(attachmentApi.uploadImage).toHaveBeenCalledTimes(2)
})

it.each([
  ['image/jpeg', 'jpg'],
  ['image/png', 'png'],
  ['image/webp', 'webp'],
])('从备份恢复的 %s 按原格式命名，满足服务端文件名校验', async (type, ext) => {
  await db.mistakes.add({ id: 'm', images: [new Blob(['restored'], { type })] })
  attachmentApi.uploadImage.mockResolvedValue({ key: 'key/stored' })
  await flushMistakeImages()
  const [file, biz] = attachmentApi.uploadImage.mock.calls[0]
  expect(file.name).toBe('mistake.' + ext)
  expect(file.type).toBe(type)
  expect(biz).toBe('mistake')
})

it('回执丢失和队列回滚后复用相同位置，题目图、解析图和其他题的位置各自独立', async () => {
  const photo = () => new Blob(['same content'], { type: 'image/png' })
  await db.mistakes.bulkAdd([
    { id: 'm1', images: [photo(), photo()], answerImages: [photo()] },
    { id: 'm2', images: [photo()] },
  ])
  const receipts = new Map()
  const attempts = []
  attachmentApi.uploadImage.mockImplementation(async (file, biz, slot) => {
    attempts.push(slot)
    if (!receipts.has(slot)) receipts.set(slot, 'key/' + receipts.size)
    if (attempts.length === 1) throw new Error('回执丢失')
    return { key: receipts.get(slot) }
  })
  expect(await flushMistakeImages()).toEqual([])
  await expect(
    flushMistakeImages(async () => {
      throw new Error('回滚')
    }),
  ).rejects.toThrow('回滚')
  const [a, b] = await flushMistakeImages()
  expect(attempts[0]).toBeTruthy()
  expect(attempts.filter((slot) => slot === attempts[0])).toHaveLength(3)
  expect(receipts.size).toBe(4)
  expect(new Set([...a.images, ...a.answerImages, ...b.images]).size).toBe(4)
  expect(a.images[0]).toBe('key/0')
})

it('同号重登后补传回执不覆盖原图，不发送下一张', async () => {
  await db.mistakes.put({ id: 'offline', images: [new Blob(['first']), new Blob(['second'])] })
  attachmentApi.uploadImage.mockImplementationOnce(async () => {
    useAuthStore().sessionGeneration++
    return { key: 'old' }
  })
  await expect(flushMistakeImages()).rejects.toThrow('账号')
  expect(attachmentApi.uploadImage).toHaveBeenCalledOnce()
  const saved = await db.mistakes.get('offline')
  expect(await Promise.all(saved.images.map((image) => image.text()))).toEqual(['first', 'second'])
})
