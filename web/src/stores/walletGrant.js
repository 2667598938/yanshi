import { defineStore } from 'pinia'
import { shallowRef, watch } from 'vue'
import { useAuthStore } from './auth'

// 仅在当前管理员会话的内存中保留未确认操作。切换面板不能生成第二个发放键。
export const useWalletGrantStore = defineStore('admin-wallet-grant', () => {
  const auth = useAuthStore()
  const pending = shallowRef(null)
  const sending = shallowRef(false)
  watch(
    [() => auth.sessionGeneration, () => auth.user?.id, () => auth.isAdmin],
    () => {
      pending.value = null
      sending.value = false
    },
    { flush: 'sync' },
  )
  return { pending, sending }
})

// 跨刷新只保存回查标识。数量、有效期、用途只存在当前会话的内存中。
function slot(actor, target) {
  if (![actor, target].every((id) => Number.isSafeInteger(id) && id > 0))
    throw new Error('无法确认发放双方，请重新登录。')
  return `yanshi:pending-grant:${actor}:${target}`
}

export function pendingGrantKey(actor, target) {
  return localStorage.getItem(slot(actor, target))
}

// 新标签页可能已打开相同表单。锁内重新读取，不允许后到的操作覆盖原键。
export function reserveGrant(actor, payload, retry, current) {
  const name = slot(actor, payload.user_id)
  if (!navigator.locks?.request)
    throw new Error('无法跨标签页核对发放，请使用支持 Web Locks 的安全浏览器。')
  return navigator.locks.request(name, () => {
    if (!current()) return false
    const existing = localStorage.getItem(name)
    if (retry) return existing === payload.grant_key
    if (existing !== null) return false
    localStorage.setItem(name, payload.grant_key)
    return localStorage.getItem(name) === payload.grant_key
  })
}

export function clearGrant(actor, target, key) {
  const name = slot(actor, target)
  return navigator.locks.request(name, () => {
    if (localStorage.getItem(name) === key) localStorage.removeItem(name)
  })
}
