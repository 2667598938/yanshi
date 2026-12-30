import { activeAccountId, localAccountScope } from '../db'
import { useAuthStore } from './auth'

// 同号重登可能复用 IndexedDB 句柄，资料读写仍须绑定原会话。
export function localSessionScope() {
  const scope = localAccountScope()
  const auth = useAuthStore()
  const owner = auth.user?.id
  const generation = auth.sessionGeneration
  const current = () =>
    scope.isCurrent() &&
    activeAccountId() === (owner ?? null) &&
    auth.user?.id === owner &&
    auth.sessionGeneration === generation
  return {
    auth,
    db: scope.db,
    current,
    assertWritable() {
      // 登录初始化需要读取匹配的本机资料，编辑则须等到激活完成。
      if (!current() || auth.activatingAccount || auth.awaitingLocalAccount)
        throw new Error('账号已切换或尚未就绪，请重新操作')
    },
  }
}
