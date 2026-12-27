import { activeAccountId, localAccountScope } from '../../../platform/db'
import { errorTypeApi } from '../../../api'

const key = 'confirmed-error-types-v1'
const generations = new WeakMap()

// Only keep server-confirmed choices. This cache never enqueues a sync command.
export async function saveTypes(scope, presets, custom) {
  if (!activeAccountId() || !scope.isCurrent()) return
  generations.set(scope.db, (generations.get(scope.db) || 0) + 1)
  const copy = (items) => items.map(({ id, name }) => ({ id, name }))
  try {
    await scope.db.kv.put({ key, presets: copy(presets), custom: copy(custom) })
  } catch {
    // A failed local write must not encourage repeating a successful mutation.
    await scope.db.kv.delete(key).catch(() => {})
  }
}

export async function loadTypes() {
  const scope = localAccountScope()
  const generation = generations.get(scope.db)
  let data
  try {
    data = await errorTypeApi.list()
  } catch (error) {
    if (!scope.isCurrent() || !activeAccountId() || (error.status && error.status < 500))
      throw error
    const saved = await scope.db.kv.get(key)
    scope.assertCurrent()
    if (!saved) throw error
    return { ...saved, cached: true }
  }
  scope.assertCurrent()
  if (generation !== generations.get(scope.db)) {
    const saved = await scope.db.kv.get(key)
    scope.assertCurrent()
    if (saved) return saved
  }
  await saveTypes(scope, data.presets || [], data.custom || [])
  scope.assertCurrent()
  return data
}
