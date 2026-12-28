// @vitest-environment happy-dom
import { ref } from 'vue'
import { flushPromises, mount } from '@vue/test-utils'
import { it, beforeEach, expect, vi } from 'vitest'
import ProductShelf from '../src/components/ProductShelf.vue'
import { adminCommerceApi as api } from '../src/api'
vi.mock('../src/composables/useToast', () => ({ useToast: () => ({ toast: vi.fn() }) }))
vi.mock('../src/api', () => ({
  adminCommerceApi: { createProduct: vi.fn(), patchProduct: vi.fn(), products: vi.fn() },
}))
vi.mock('../src/composables/useConfirm', () => ({ askConfirm: vi.fn(async () => true) }))
const item = {
  id: 8,
  sku: 'p-month',
  kind: 'membership',
  title: '月卡',
  description: '每天阅读',
  badge: '',
  active: true,
  featured: false,
  price_cny: '19.00',
  price_cents: 1900,
  original_price_cny: '',
  perks: ['阅读'],
  days: 30,
  audience: 'all',
  version: 2,
  purchase_limit_per_user: 0,
}
function open() {
  return mount({
    components: { ProductShelf },
    setup: () => ({ rows: ref([{ ...item }]) }),
    template: '<ProductShelf v-model="rows"/>',
  })
}
async function click(w, text) {
  await w
    .findAll('button')
    .find((b) => b.text() === text)
    .trigger('click')
  await flushPromises()
}
beforeEach(() => vi.resetAllMocks())
it('先保存到未上架，默认生成编号，未填写价格不能偷偷变成免费商品', async () => {
  const w = open()
  expect(w.find('textarea').exists()).toBe(false)
  await click(w, '新增商品')
  await w.get('[placeholder="例如 春季月卡"]').setValue('读书月卡')
  await click(w, '保存到未上架')
  expect(api.createProduct).not.toHaveBeenCalled()
  await w.get('[placeholder="请填写"]').setValue('5.60')
  expect(w.get('aside').text()).toContain('读书月卡 · ¥5.60')
  api.createProduct.mockResolvedValue({ ...item, id: 9, active: false, title: '读书月卡' })
  await click(w, '保存到未上架')
  expect(api.createProduct).toHaveBeenCalledWith(
    expect.objectContaining({
      sku: expect.stringMatching(/^item_/),
      active: false,
      title: '读书月卡',
      price_cents: 560,
    }),
  )
  expect(w.get('article').text()).toContain('读书月卡')
})
it('更新和撤销只写展示字段，不触碰收费和权益', async () => {
  const w = open()
  await click(w, '调整展示')
  await w.get('textarea').setValue('我爱阅读')
  await click(w, '新用户')
  api.patchProduct
    .mockResolvedValueOnce({ ...item, description: '我爱阅读', audience: 'new_user', version: 3 })
    .mockResolvedValueOnce({ ...item, version: 4 })
  await click(w, '更新展示')
  expect(api.patchProduct).toHaveBeenCalledWith('p-month', {
    description: '我爱阅读',
    audience: 'new_user',
    expected_version: 2,
  })
  await w.get('.undo').trigger('click')
  await flushPromises()
  expect(api.patchProduct).toHaveBeenLastCalledWith('p-month', {
    description: '每天阅读',
    audience: 'all',
    expected_version: 3,
  })
})
it('冲突时保留本次文字，查看最新版本后再编辑', async () => {
  const w = open()
  await click(w, '调整展示')
  await w.get('textarea').setValue('我的改动')
  api.patchProduct.mockRejectedValueOnce({ status: 409, message: '请重新核对' })
  api.products.mockResolvedValue([{ ...item, version: 3, description: '最新介绍' }])
  await click(w, '更新展示')
  expect(w.get('aside').text()).toContain('我的改动')
  await click(w, '查看最新版本')
  expect(w.get('aside').text()).toContain('最新介绍')
  expect(api.patchProduct).toHaveBeenCalledTimes(1)
})

it('额度包区分用户购买与后台赠送的期限', async () => {
  const w = open()
  await click(w, '新增商品')
  await click(w, 'AI 额度包')
  await w.get('[placeholder="例如 春季月卡"]').setValue('学习包')
  await w.get('[placeholder="请填写"]').setValue('5')
  await w.get('.pair input[type=number]').setValue('500')
  expect(w.get('aside').text()).toContain('500 点 AI 额度 · 无固定到期日')
  const giftDays = w
    .findAll('label')
    .find((l) => l.text().includes('赠送有效天数'))
    .get('input')
  await giftDays.setValue(0)
  await click(w, '保存到未上架')
  expect(api.createProduct).not.toHaveBeenCalled()
  await giftDays.setValue(7)
  expect(w.get('aside').text()).not.toContain('7 天')
  api.createProduct.mockResolvedValue({
    ...item,
    id: 9,
    kind: 'token',
    active: false,
    title: '学习包',
    token_units: 500,
    token_valid_days: null,
    gift_valid_days: 7,
  })
  await click(w, '保存到未上架')
  expect(api.createProduct).toHaveBeenCalledWith(
    expect.objectContaining({ kind: 'token', token_units: 500, token_valid_days: 7, days: 0 }),
  )
  expect(w.get('article').text()).toContain('无固定到期日')
})

it('核对在售和草稿中的期限文案，不改会员或自动重写内容', async () => {
  const w = open()
  const pack = {
    ...item,
    kind: 'token',
    id: 11,
    sku: 'credits',
    title: '学习包',
    description: '有效期 ３６５ 天',
    badge: '年包',
    perks: ['即买即用', '会员到期清零'],
    token_units: 500,
    token_valid_days: null,
  }
  w.vm.rows = [
    { ...item, description: '有效期 30 天' },
    pack,
    {
      ...pack,
      id: 12,
      sku: 'draft',
      active: false,
      description: '',
      title: '30天补给包',
      badge: '',
      perks: [],
    },
  ]
  await flushPromises()
  await click(w, '核对文案（2）')
  expect(w.findAll('article')).toHaveLength(2)
  expect(w.text()).toContain('一句介绍')
  expect(w.text()).toContain('亮点 2')
  expect(w.text()).not.toContain('月卡')
  await click(w, '调整展示')
  expect(w.get('textarea').element.value).toBe('有效期 ３６５ 天')
  expect(w.get('aside').text()).toContain('无固定到期日')
  expect(api.patchProduct).not.toHaveBeenCalled()
  await w.get('textarea').setValue('新购额度无固定到期日')
  expect(w.get('.copy-alert').text()).not.toContain('一句介绍')
})
