// @vitest-environment happy-dom
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { expect, it, vi } from 'vitest'
import { authApi } from '../src/api'
import { useAuthStore } from '../src/stores/auth'
import { useSchoolsStore } from '../src/stores/schools'
import { useNotificationsStore } from '../src/stores/notifications'
import { useLearningSettingsStore } from '../src/stores/learningSettings'
import Settings from '../src/views/SettingsCategoryView.vue'

it.each([429, 403])('站内刷新 %i', async (status) => {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.setUser({ id: 7, nickname: '测试' })
  auth.accessToken = 'fixture'
  vi.spyOn(useSchoolsStore(), 'load').mockResolvedValue()
  vi.spyOn(useLearningSettingsStore(), 'load').mockResolvedValue()
  vi.spyOn(useNotificationsStore(), 'refresh').mockResolvedValue()
  const me = vi.spyOn(authApi, 'me').mockRejectedValue({ status })
  vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('offline')))
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/me', component: { template: '<div />' } },
      { path: '/me/:category', component: Settings },
      { path: '/:pathMatch(.*)*', component: { template: '<div />' } },
    ],
  })
  await router.push('/me')
  const view = mount(RouterView, { global: { plugins: [pinia, router] } })
  try {
    await router.push('/me/data')
    await flushPromises()
    await flushPromises()
    expect(me).toHaveBeenCalled()
    if (status === 429) expect(router.currentRoute.value.path).toBe('/me/data')
    const cached = JSON.parse(localStorage.getItem('yanshi:session'))
    expect([auth.user?.id, cached?.id]).toEqual(status === 403 ? [undefined, undefined] : [7, 7])
  } finally {
    view.unmount()
    auth.clear()
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  }
})
