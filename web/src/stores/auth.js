import { defineStore } from 'pinia'
import { authApi } from '../api'
import { afterLogin, afterLogout, waitForGuestActivation } from '../sync/account'

// 只缓存非敏感的展示资料；access token 常驻内存，refresh token 在 httpOnly Cookie
const SESSION_KEY = 'yanshi:session'
const LEGACY_KEY = 'yanshi:auth'
const refreshRequests = new WeakMap()

export function isSessionRejected(error) {
  return error?.status === 401 || error?.status === 403
}

async function renewAccess(store, owner) {
  const avatarRevision = store.avatarRevision
  try {
    const data = await authApi.refresh()
    if (store.user?.id !== owner) return false
    // Cookie 可能已在另一标签页切换账号；先核对身份，再接受凭证。
    if (data.user?.id !== owner) {
      store.clear()
      return false
    }
    store.accessToken = data.access_token
    store.mergeServerUser(data.user, avatarRevision)
    return true
  } catch (error) {
    if (store.user?.id !== owner) return false
    if (isSessionRejected(error)) store.clear()
    throw error
  }
}

function loadCachedUser() {
  try {
    const raw = localStorage.getItem(SESSION_KEY)
    return raw ? JSON.parse(raw) : null
  } catch {
    return null
  }
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    accessToken: '',
    user: loadCachedUser(),
    vipNow: Date.now(),
    avatarRevision: 0,
  }),
  getters: {
    isLoggedIn: (s) => !!s.user,
    canRefresh: (s) => !!s.user,
    isAdmin: (s) => s.user?.role === 'admin',
    isSuperAdmin: (s) => s.user?.is_super_admin ?? s.user?.role === 'admin',
    isVip: (s) =>
      !!s.user?.vip_permanent ||
      (!!s.user?.vip_until && new Date(s.user.vip_until).getTime() > s.vipNow),
  },
  actions: {
    persist() {
      if (this.user) localStorage.setItem(SESSION_KEY, JSON.stringify(this.user))
      else localStorage.removeItem(SESSION_KEY)
    },
    async acceptSession({ access_token, user }) {
      const sync = await import('../sync/engine')
      await sync.pauseSyncForAccountSwitch()
      try {
        await waitForGuestActivation()
        this.accessToken = access_token
        this.user = user
        this.persist()
        await afterLogin(user.id)
      } finally {
        sync.resumeSyncAfterAccountSwitch()
      }
    },
    setUser(user) {
      this.vipNow = Date.now()
      this.user = user
      this.persist()
    },
    async authenticate(request) {
      const sync = await import('../sync/engine')
      await sync.pauseSyncForAccountSwitch()
      try {
        const data = await request()
        await this.acceptSession(data)
        return data
      } finally {
        sync.resumeSyncAfterAccountSwitch()
      }
    },
    async login(email, password, remember = true) {
      return this.authenticate(() => authApi.login(email, password, remember))
    },
    async emailLogin(payload) {
      return this.authenticate(() => authApi.emailLogin(payload))
    },
    async confirmEmailRegistration(payload) {
      return this.authenticate(() => authApi.confirmEmailRegistration(payload))
    },
    async exchangeOAuth(ticket) {
      return this.authenticate(() => authApi.oauthExchange(ticket))
    },
    async phoneLogin(phone, code, accepted = false) {
      return this.authenticate(() => authApi.phoneVerify(phone, code, accepted))
    },
    async register(payload) {
      return this.authenticate(() => authApi.register(payload))
    },
    // 启动/刷新时用 httpOnly Cookie 恢复会话；离线时保留本地缓存资料
    async restore({ reportUnavailable = false } = {}) {
      localStorage.removeItem(LEGACY_KEY) // 清理旧版本遗留的 token
      try {
        const data = await authApi.refresh()
        this.accessToken = data.access_token
        if (data.user) this.user = data.user
        this.persist()
        return true
      } catch (error) {
        this.accessToken = ''
        if (isSessionRejected(error)) this.clear()
        else if (reportUnavailable) throw error
        return false
      }
    },
    // 用 refresh Cookie 换新 access，成功返回 true
    async tryRefresh({ throwOnError = false } = {}) {
      if (!this.user) return false
      const owner = this.user.id
      let entry = refreshRequests.get(this)
      if (entry?.owner !== owner) {
        entry = { owner, promise: renewAccess(this, owner) }
        refreshRequests.set(this, entry)
      }
      try {
        return await entry.promise
      } catch (error) {
        if (throwOnError) throw error
        return false
      } finally {
        if (refreshRequests.get(this) === entry) refreshRequests.delete(this)
      }
    },
    updateAvatar(key) {
      if (!this.user) return
      this.avatarRevision += 1
      this.setUser({ ...this.user, avatar_key: key })
    },
    mergeServerUser(user, avatarRevision) {
      if (!user || this.user?.id !== user.id) return
      const value =
        avatarRevision === this.avatarRevision
          ? user
          : { ...user, avatar_key: this.user.avatar_key }
      this.setUser(value)
    },
    async fetchMe() {
      const owner = this.user?.id,
        revision = this.avatarRevision
      const data = await authApi.me()
      if (this.user?.id === owner) this.mergeServerUser(data, revision)
      return this.user
    },
    async logout() {
      const sync = await import('../sync/engine')
      await sync.pauseSyncForAccountSwitch()
      try {
        try {
          const { groupApi } = await import('../api')
          const { presenceDeviceId } = await import('../utils/presence')
          await groupApi
            ?.presence?.({ device_id: presenceDeviceId(), status: 'offline' })
            ?.catch(() => {})
          await authApi.logout()
        } catch {
          /* 忽略网络错误，本地照常登出 */
        }
        this.clear()
        await afterLogout()
      } finally {
        sync.resumeSyncAfterAccountSwitch()
      }
    },
    clear() {
      this.accessToken = ''
      this.user = null
      localStorage.removeItem(SESSION_KEY)
      localStorage.removeItem(LEGACY_KEY)
    },
  },
})
