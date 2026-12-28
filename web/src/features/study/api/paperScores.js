import { http } from '../../../platform/http/client'
import { localAccountScope } from '../../../platform/db'
import { useAuthStore } from '../../account/stores/auth'

const pageSize = 200

export async function loadPaperScores(isViewActive) {
  const auth = useAuthStore()
  const owner = auth.user?.id
  const scope = localAccountScope()
  const isCurrent = () => isViewActive() && owner === auth.user?.id && scope.isCurrent()
  const records = []
  let afterId = 0

  while (isCurrent()) {
    const page = await http.get('/v3/paper-scores', {
      query: { after_id: afterId, limit: pageSize },
    })
    if (!isCurrent()) return null
    const lastId = page.at(-1)?.id
    if (page.length && (!Number.isInteger(lastId) || lastId <= afterId)) {
      throw new Error('无法继续读取套卷记录，请稍后重试')
    }
    records.push(...page)
    if (page.length < pageSize) return records
    afterId = lastId
  }
  return null
}
