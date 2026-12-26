// @vitest-environment happy-dom
import { beforeEach, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
vi.mock('../src/api', () => ({ schoolApi: { list: vi.fn() } }))
vi.mock('../src/platform/db', () => {
  const db = { kv: { get: vi.fn(), put: vi.fn() } }
  return {
    db,
    activeAccountId: () => null,
    localAccountScope: () => ({ db, isCurrent: () => true, assertCurrent() {} }),
  }
})
import { schoolApi } from '../src/api'
import { db } from '../src/platform/db'
import { useSchoolsStore } from '../src/features/schools/stores/schools'

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
  db.kv.get.mockResolvedValue(undefined)
  db.kv.put.mockResolvedValue(undefined)
})

it('自定义梦校进入目标选择，保存的是院校名称而不是内部 key', async () => {
  schoolApi.list.mockResolvedValue([
    { key: 'custom_ustc2', name: '中国科学院大学', short: '国科大', logo_key: '' },
  ])
  const store = useSchoolsStore()
  await store.load()
  expect(store.choices.some((row) => row.key === 'custom_ustc2')).toBe(true)
  expect(store.nameFor('custom_ustc2')).toBe('中国科学院大学')
  expect(store.nameFor('中国科学院大学')).toBe('中国科学院大学')
  expect(store.shortFor('custom_ustc2')).toBe('国科大')
})

it('断网时保留内置院校作为兜底，不暴露相册字段', async () => {
  schoolApi.list.mockRejectedValue(new Error('offline'))
  const store = useSchoolsStore()
  await store.load()
  expect(store.choices.length).toBeGreaterThanOrEqual(7)
  expect(store.nameFor('tsinghua')).toBe('清华大学')
  expect(store.choices.every((row) => !('album_keys' in row))).toBe(true)
})

it('取得本人目录后，已隐藏的内置院校不在选择列表重新出现', async () => {
  schoolApi.list.mockResolvedValueOnce([
    { key: 'tsinghua', name: '清华大学', short: '清华', logo_key: '' },
  ])
  const store = useSchoolsStore()
  await store.load()
  expect(store.choices.map((row) => row.key)).toEqual(['tsinghua'])
  expect(store.choices[0].logo).toBeTruthy()

  await store.updateCatalog([])
  expect(store.choices).toEqual([])
})

it('断网时信任本人缓存的空目录，重连后按服务端目录恢复选择列表', async () => {
  db.kv.get.mockResolvedValue({ value: [] })
  schoolApi.list.mockRejectedValueOnce(new Error('offline'))
  const store = useSchoolsStore()
  await store.load()
  expect(store.choices).toEqual([])
  expect(store.loaded).toBe(false)

  schoolApi.list.mockResolvedValueOnce([{ key: 'private-university', name: '自定义目标' }])
  await store.load()
  expect(store.choices.map((row) => row.key)).toEqual(['private-university'])
  expect(store.loaded).toBe(true)
})

it('内置目录扩充到十二所，新增五所标照片待补、校徽与纹章占位齐全', async () => {
  schoolApi.list.mockRejectedValue(new Error('offline'))
  const store = useSchoolsStore()
  await store.load()
  expect(store.choices.length).toBe(12)
  const keys = store.choices.map((row) => row.key)
  expect(keys).toEqual([
    'tsinghua',
    'pku',
    'nju',
    'fudan',
    'sjtu',
    'ustc',
    'zju',
    'njust',
    'qqu',
    'csu',
    'seu',
    'buaa',
  ])
  const pending = store.choices.filter((row) => row.assetsPending)
  expect(pending.map((row) => row.key)).toEqual(['njust', 'qqu', 'csu', 'seu', 'buaa'])
  for (const row of pending) {
    expect(row.logo).toBeTruthy()
    expect(row.view).toContain('data:image/svg+xml')
    expect(row.view).toContain(encodeURIComponent('校园风景照待补'))
  }
  expect(store.nameFor('njust')).toBe('南京理工大学')
  expect(store.shortFor('buaa')).toBe('北航')
  expect(store.logoFor('csu')).toBeTruthy()
  // 原型简称“交大”，系统保留已存口径“上交”。
  expect(store.shortFor('sjtu')).toBe('上交')
})
