// @vitest-environment happy-dom
import { Blob as NativeBlob } from 'node:buffer'
import { mount, flushPromises } from '@vue/test-utils'
import { reactive } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { activateAccount, db } from '../src/db'
import { cacheImage, resolveCachedImage } from '../src/db/imageCache'
import { attachmentApi } from '../src/api'
import { http } from '../src/api/http'
import BlobImage from '../src/components/BlobImage.vue'

const auth = reactive({ user: { id: 2211 }, canRefresh: false })
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => auth }))
const key = 'proof/2211/fixture.jpg'
const old = new Blob(['old'])
const fresh = () => new Response(new Blob(['current'], { type: 'image/jpeg' }))
let fetchMock, view, revoke
beforeEach(async () => {
  auth.user = { id: 2211 }
  await activateAccount(2211)
  await db.imageCache.clear()
  fetchMock = vi.fn().mockImplementation(async () => fresh())
  vi.stubGlobal('fetch', fetchMock)
  vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:current')
  revoke = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
})
afterEach(async () => {
  view?.unmount()
  view = null
  vi.restoreAllMocks()
  await db.imageCache.clear()
  await activateAccount(null)
})
async function oldCopy(k) {
  await db.imageCache.put({ key: k, blob: old, size: 3, lastAccessedAt: 1 })
}
it('proof 不能持久化，已有副本不再命中；普通错题图仍可离线读取', async () => {
  vi.stubGlobal('Blob', NativeBlob)
  const copy = new NativeBlob(['old'])
  await cacheImage(key, copy)
  expect(await db.imageCache.get(key)).toBeUndefined()
  await oldCopy(key)
  const read = vi.fn().mockRejectedValue(Error('denied'))
  await expect(resolveCachedImage(key, read)).rejects.toThrow('denied')
  expect(read).toHaveBeenCalledOnce()
  expect((await db.imageCache.get(key)).lastAccessedAt).toBe(1)
  await cacheImage('mistake/lesson', copy)
  expect(await (await resolveCachedImage('mistake/lesson', read)).text()).toBe('old')
  expect(read).toHaveBeenCalledOnce()
})
it.each([
  ['proof', 'proof'],
  ['proof', undefined],
  ['school', 'proof'],
])('上传时按请求和响应中更严格的用途处理：%s / %s', async (biz, actual) => {
  vi.spyOn(http, 'post').mockResolvedValue({ key: 'legacy-unprefixed', biz_type: actual })
  await attachmentApi.uploadImage(new File(['fixture'], 'fake.jpg', { type: 'image/jpeg' }), biz)
  expect(await db.imageCache.count()).toBe(0)
})
it.each([
  [key, false],
  ['legacy-proof', true],
])('受限图片 %s 不读旧副本，离线清图，重新联网拒绝后不回落', async (src, proof) => {
  await oldCopy(src)
  view = mount(BlobImage, { props: { src, proof, alt: '凭证', fallback: '/unrelated.jpg' } })
  await vi.waitFor(() => expect(view.find('img').attributes('src')).toBe('blob:current'))
  expect(fetchMock).toHaveBeenCalledWith(
    attachmentApi.viewUrl(src),
    expect.objectContaining({ cache: 'no-store', redirect: 'error' }),
  )
  window.dispatchEvent(new Event('offline'))
  await flushPromises()
  expect(view.find('img').exists()).toBe(false)
  expect(revoke).toHaveBeenCalledWith('blob:current')
  fetchMock.mockResolvedValueOnce(new Response(null, { status: 404 }))
  window.dispatchEvent(new Event('online'))
  await flushPromises()
  expect(fetchMock).toHaveBeenCalledTimes(2)
  expect(view.find('img').exists()).toBe(false)
  expect((await db.imageCache.get(src)).lastAccessedAt).toBe(1)
})
it('离开、回到页面重新验证，卸载后不再重读', async () => {
  view = mount(BlobImage, { props: { src: key, proof: true } })
  await flushPromises()
  expect(view.find('img').exists()).toBe(true)
  window.dispatchEvent(new Event('pagehide'))
  await flushPromises()
  expect(view.find('img').exists()).toBe(false)
  window.dispatchEvent(new Event('pageshow'))
  await flushPromises()
  expect(fetchMock).toHaveBeenCalledTimes(2)
  expect(view.find('img').exists()).toBe(true)
  view.unmount()
  view = null
  window.dispatchEvent(new Event('pageshow'))
  expect(fetchMock).toHaveBeenCalledTimes(2)
  expect(revoke).toHaveBeenCalledTimes(2)
  expect(await db.imageCache.count()).toBe(0)
})
it('凭证不采纳旧账号迟到响应，也不对新账号重放旧附件请求', async () => {
  let release
  fetchMock.mockImplementationOnce(
    () =>
      new Promise((r) => {
        release = r
      }),
  )
  view = mount(BlobImage, { props: { src: key, proof: true } })
  await vi.waitFor(() => expect(release).toBeTypeOf('function'))
  auth.user = { id: 2212 }
  await activateAccount(2212)
  release(fresh())
  await flushPromises()
  expect(fetchMock).toHaveBeenCalledOnce()
  expect(view.find('img').exists()).toBe(false)
  expect(await db.imageCache.count()).toBe(0)
})
it('敏感场景不接受直链、兜底图或本地副本', async () => {
  view = mount(BlobImage, {
    props: { src: 'https://example.invalid/proof', proof: true, blob: old, fallback: '/fallback' },
  })
  await flushPromises()
  expect(fetchMock).not.toHaveBeenCalled()
  expect(view.find('img').exists()).toBe(false)
})
