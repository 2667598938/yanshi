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
