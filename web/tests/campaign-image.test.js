// @vitest-environment happy-dom
import { mount, flushPromises } from '@vue/test-utils'
import { expect, it, vi } from 'vitest'
import { fetchBlob } from '../src/api/http'
import VerifiedAttachmentImage from '../src/components/VerifiedAttachmentImage.vue'

vi.mock('../src/api', () => ({ attachmentApi: { viewUrl: (key) => '/view?key=' + key } }))
vi.mock('../src/api/http', () => ({ fetchBlob: vi.fn() }))
vi.mock('../src/stores/auth', () => ({ useAuthStore: () => ({ user: { id: 21 } }) }))

const key = 'ops/2/' + 'a'.repeat(32) + '.jpg'
function open(imageKey) {
  return mount(VerifiedAttachmentImage, { props: { imageKey }, slots: { default: '未展示' } })
}

it('旧响应中的个人附件和外链不会发起请求', async () => {
  fetchBlob.mockClear()
  const image = open(key.replace('ops/', 'mistake/'))
  expect(image.text()).toBe('未展示')
  await image.setProps({ imageKey: 'https://example.test/banner.jpg' })
  expect(image.text()).toBe('未展示')
  expect(fetchBlob).not.toHaveBeenCalled()
  image.unmount()
})

it('文件丢失或解码失败时降级，切换后不回显旧图', async () => {
  let finish
  fetchBlob
    .mockReturnValueOnce(
      new Promise((resolve) => {
        finish = resolve
      }),
    )
    .mockRejectedValueOnce(new Error('文件丢失'))
    .mockResolvedValueOnce(new Blob(['bad image']))
  const image = open(key)
  await image.setProps({ imageKey: key.replace('/2/', '/3/') })
  await flushPromises()
  finish(new Blob(['old image']))
  await flushPromises()
  expect(image.text()).toBe('未展示')
  expect(image.find('img').exists()).toBe(false)
  await image.setProps({ imageKey: key })
  await flushPromises()
  await image.get('img').trigger('error')
  expect(image.text()).toBe('未展示')
  expect(image.find('img').exists()).toBe(false)
  image.unmount()
})

it('仅本人错题图片可参与核对，下载和解码均成功后才报告已展示', async () => {
  fetchBlob.mockClear()
  const mine = key.replace('ops/2/', 'mistake/21/')
  const image = mount(VerifiedAttachmentImage, {
    props: { imageKey: key.replace('ops/2/', 'mistake/22/'), mistake: true },
    slots: { default: '无法核对' },
  })
  expect(image.text()).toBe('无法核对')
  await image.setProps({ imageKey: key })
  expect(fetchBlob).not.toHaveBeenCalled()
  fetchBlob.mockResolvedValueOnce(new Blob(['picture']))
  await image.setProps({ imageKey: mine })
  await flushPromises()
  expect(fetchBlob).toHaveBeenCalledWith('/view?key=' + mine)
  expect(image.emitted('decoded')).toBeUndefined()
  await image.get('img').trigger('load')
  expect(image.emitted('decoded')).toEqual([[mine]])
  image.unmount()
})

it('本机原图只用于错题预览，失效及非图片内容不发出请求', async () => {
  fetchBlob.mockClear()
  const original = new Blob(['jpeg'], { type: 'image/jpeg' })
  const image = open(original)
  expect(image.text()).toBe('未展示')
  await image.setProps({ mistake: true })
  await image.get('img').trigger('load')
  expect(image.emitted('decoded')[0][0]).toBe(original)
  await image.setProps({ imageKey: new Blob(['bad'], { type: 'text/html' }) })
  expect(image.find('img').exists()).toBe(false)
  expect(image.text()).toBe('未展示')
  expect(fetchBlob).not.toHaveBeenCalled()
  image.unmount()
})
