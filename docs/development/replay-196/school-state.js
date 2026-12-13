
// Append to #157's profile-daily-goal.test.js inside the temporary export.
import { useProfileStore } from '../src/stores/profile'
import { useSchoolsStore } from '../src/stores/schools'

const schoolRow = () => wrapper.findAll('button.row').find(row => row.text().includes('我的梦校'))
const schoolText = () => schoolRow().get('.row-val').text()
const cardText = () => wrapper.get('.school-chip span').text()

it('梦校对照：旧设备值与本人空档案分别读取', async () => {
  await activateAccount(userId)
  const router = await openProfile('/me')
  const auth = useAuthStore()
  auth.user = { ...auth.user, target_school: '' }
  const app = useAppStore()
  app.dreamSchool = 'pku'
  await flushPromises()
  const old = process.env.SCHOOL_REF === '7192cedb'
  expect(cardText()).toBe(old ? '选择你的梦校' : '北京大学')
  await router.push('/me/content')
  await flushPromises()
  expect(schoolText()).toBe(old ? '尚未选择梦校' : '北大')
  await useProfileStore().load(true)
  await flushPromises()
  expect(app.dreamSchool).toBe('')
  expect(schoolText()).toBe(old ? '尚未选择梦校' : '')
  await router.push('/me/account')
  await flushPromises()
  expect(cardText()).toBe('选择你的梦校')
  expect(await db.outbox.count()).toBe(0)
})

it('梦校对照：目录暂缺、恢复、改选与本机重读', async () => {
  await activateAccount(userId)
  const router = await openProfile('/me')
  const catalog = useSchoolsStore()
  const auth = useAuthStore()
  auth.user = { ...auth.user, target_school: 'custom-a' }
  await catalog.updateCatalog([])
  await flushPromises()
  expect(cardText()).toBe('选择你的梦校')
  await router.push('/me/content')
  await flushPromises()
  expect(schoolText()).toBe(process.env.SCHOOL_REF === '7192cedb' ? '梦校资料暂不可用' : '')
  expect(auth.user.target_school).toBe('custom-a')
  expect(await db.outbox.count()).toBe(0)
  await catalog.updateCatalog([
    { key: 'custom-a', name: '合成大学甲', short: '甲校' },
    { key: 'custom-b', name: '合成大学乙', short: '乙校' },
  ])
  await flushPromises()
  expect(schoolText()).toBe('甲校')
  await schoolRow().trigger('click')
  await wrapper.findAll('.school-cell').find(cell => cell.text().includes('乙校')).trigger('click')
  await vi.waitFor(() => expect(auth.user.target_school).toBe('custom-b'))
  expect((await db.kv.get('profile')).value.target_school).toBe('custom-b')
  await openProfile('/me/account')
  await useProfileStore().load(true)
  await useSchoolsStore().load(true)
  await flushPromises()
  expect(useAuthStore().user.target_school).toBe('custom-b')
  expect(cardText()).toBe('合成大学乙')
})
