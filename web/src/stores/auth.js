import { defineStore } from 'pinia'
import { authApi } from '../api'
import { cancelSessionDialogs } from '../composables/useConfirm'
import { afterLogin, afterLogout, waitForGuestActivation } from '../sync/account'

// 只缓存非敏感的展示资料；access token 常驻内存，refresh token 在 httpOnly Cookie
const SESSION_KEY = 'yanshi:session'
const LEGACY_KEY = 'yanshi:auth'
const refreshRequests = new WeakMap()
const loginRequests = new WeakMap()

// A login can be superseded before it has credentials (even without Web Locks).
// Recheck after every wait leading up to publication, including A → B → A.
function beginLogin(store) {
  const generation = store.sessionGeneration
  const attempt = Symbol()
  loginRequests.set(store, attempt)
  return () => {
    if (store.sessionGeneration !== generation || loginRequests.get(store) !== attempt)
      throw new Error('登录状态已改变，请使用当前账号')
  }
}

function advanceSession(store) {
  cancelSessionDialogs()
  return ++store.sessionGeneration
}

export function isSessionRejected(error) {
  return error?.status === 401 || error?.status === 403
}

async function renewAccess(store, owner, generation) {
  const avatarRevision = store.avatarRevision
  try {
    const data = await authApi.refresh()
    if (store.user?.id !== owner || store.sessionGeneration !== generation) return false
    // Cookie 可能已在另一标签页切换账号；先核对身份，再接受凭证。
    if (data.user?.id !== owner || !data.access_token) {
      store.clear()
      return false
    }
    store.accessToken = data.access_token
    store.mergeServerUser(data.user, avatarRevision)
    return true
  } catch (error) {
    if (store.user?.id !== owner || store.sessionGeneration !== generation) return false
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
    sessionGeneration: 0,
    activatingAccount: false,
    // A restored identity can still be waiting for its local stores, even
    // when retrying the same account on an already-open database.
    awaitingLocalAccount: false,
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
      if (!user?.id || !access_token) throw new Error('无法确认登录账号')
      const assertLatest = beginLogin(this)
      const sync = await import('../sync/engine')
      await sync.pauseSyncForAccountSwitch()
      try {
        await waitForGuestActivation()
        assertLatest()
        // Do not expose the previous local timer or subjects to the next
        // login. If activation fails, keep rooms paused until retry or logout.
        this.activatingAccount = true
        const generation = advanceSession(this)
        this.accessToken = access_token
        this.user = user
        try {
          this.persist()
          await afterLogin(user.id, generation)
          if (this.sessionGeneration !== generation)
            throw new Error('登录状态已改变，请使用当前账号')
          this.activatingAccount = false
        } catch (error) {
          // The cookie may already be for the new account. Never restore the old
          // credentials or resume its queue against a half-activated session.
          if (this.sessionGeneration === generation) {
            this.clear()
            await afterLogout()
          }
          throw error
        }
      } finally {
        sync.resumeSyncAfterAccountSwitch()
      }
    },
    setUser(user) {
      if (this.user?.id !== user?.id) {
        advanceSession(this)
        this.accessToken = ''
        this.awaitingLocalAccount = !!user
      }
      this.vipNow = Date.now()
      this.user = user
      this.persist()
    },
    async authenticate(request) {
      const assertLatest = beginLogin(this)
      const sync = await import('../sync/engine')
      await sync.pauseSyncForAccountSwitch()
      try {
        assertLatest()
        const data = await request()
        assertLatest()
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
    async exchangeOAuth(ticket, password) {
      return this.authenticate(() => authApi.oauthExchange(ticket, password))
    },
    async phoneLogin(phone, code, accepted = false) {
      return this.authenticate(() => authApi.phoneVerify(phone, code, accepted))
    },
    async register(payload) {
      return this.authenticate(() => authApi.register(payload))
    },
    // 启动/刷新时用 httpOnly Cookie 恢复会话；离线时保留本地缓存资料
    async restore({ reportUnavailable = false } = {}) {
      if (this.activatingAccount) return false
      // 立即废止上轮恢复的读取和回执，即使两次恢复的是同一个账号。
      this.awaitingLocalAccount = true
      const generation = advanceSession(this)
      const login = loginRequests.get(this)
      const current = () =>
        this.sessionGeneration === generation && loginRequests.get(this) === login
      localStorage.removeItem(LEGACY_KEY) // 清理旧版本遗留的 token
      let data
      try {
        data = await authApi.refresh()
        if (!current()) return false
        if (!data.user?.id || !data.access_token) throw new Error('无法确认恢复的账号')
      } catch (error) {
        if (!current()) return false
        this.accessToken = ''
        if (isSessionRejected(error)) this.clear()
        else if (!this.user) {
          this.awaitingLocalAccount = false
          if (reportUnavailable) throw error
        }
        return false
      }
      // Drain old work before publishing a different session. A cache failure
      // belongs to the new generation, not to the earlier refresh request.
      const sync = await import('../sync/engine')
      await sync.pauseSyncForAccountSwitch()
      try {
        if (!current()) return false
        this.accessToken = data.access_token
        this.user = data.user
        try {
          this.persist()
        } catch (error) {
          if (current()) this.clear()
          if (reportUnavailable) throw error
          return false
        }
        return true
      } finally {
        sync.resumeSyncAfterAccountSwitch()
      }
    },
    // 用 refresh Cookie 换新 access，成功返回 true
    async tryRefresh({ throwOnError = false } = {}) {
      if (!this.user) return false
      const owner = this.user.id
      const generation = this.sessionGeneration
      let entry = refreshRequests.get(this)
      if (entry?.owner !== owner || entry?.generation !== generation) {
        entry = { owner, generation, promise: renewAccess(this, owner, generation) }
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
        revision = this.avatarRevision,
        generation = this.sessionGeneration
      const stillCurrent = () => this.user?.id === owner && this.sessionGeneration === generation
      try {
        const data = await authApi.me()
        if (stillCurrent()) this.mergeServerUser(data, revision)
        return this.user
      } catch (error) {
        // Only rejection of the identity endpoint (not a protected resource)
        // invalidates the currently active account.
        if (owner != null && stillCurrent() && isSessionRejected(error)) this.clear()
        throw error
      }
    },
    async logout() {
      loginRequests.delete(this)
      const owner = this.user?.id
      const generation = this.sessionGeneration
      const stillCurrent = () => this.user?.id === owner && this.sessionGeneration === generation
      const sync = await import('../sync/engine')
      await sync.pauseSyncForAccountSwitch()
      try {
        if (!stillCurrent()) return false
        try {
          // The server revokes this login and its room presence together.
          await authApi.logout(stillCurrent)
        } catch {
          /* 忽略网络错误，本地照常登出 */
        }
        if (!stillCurrent()) return false
        this.clear()
        await afterLogout()
        return !this.user && this.sessionGeneration === generation + 1
      } finally {
        sync.resumeSyncAfterAccountSwitch()
      }
    },
    clear() {
      advanceSession(this)
      this.accessToken = ''
      this.activatingAccount = false
      this.user = null
      this.awaitingLocalAccount = false
      localStorage.removeItem(SESSION_KEY)
      localStorage.removeItem(LEGACY_KEY)
    },
  },
})
