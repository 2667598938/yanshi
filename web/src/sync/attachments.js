// 离线图片补传：把错题题目图/解析图里尚未上传的 Blob 先传附件，成功后再同步记录
import { syncSession } from './session'
import { attachmentApi } from '../api'

// 备份里的 Blob 没有文件名。服务端会一起核对格式、MIME 和扩展名。
function uploadFile(item) {
  if (item instanceof File) return item
  const type = item?.type || 'image/jpeg'
  const extension = { 'image/png': 'png', 'image/webp': 'webp' }[type] || 'jpg'
  return new File([item], `mistake.${extension}`, { type })
}

async function uploadList(list, scope, id, field) {
  const out = []
  let stop = false
  for (const [index, item] of list.entries()) {
    if (typeof item === 'string') {
      out.push(item)
      continue
    }
    try {
      scope.assertCurrent()
      // Stable across reloads, concurrent tabs and outbox rollbacks. The server
      // binds this slot to the authenticated uploader and the submitted bytes.
      const slot = `${field}:${index}:${id}`
      const res = await attachmentApi.uploadImage(uploadFile(item), 'mistake', slot)
      scope.assertCurrent()
      out.push(res.key)
    } catch (e) {
      scope.assertCurrent()
      out.push(item)
      // 网络/服务不可用：保留 Blob，下次同步继续补传
      if (![400, 413, 415, 422].includes(e.status)) {
        stop = true
        out.push(...list.slice(index + 1))
        break
      }
    }
  }
  return { out, stop }
}

const fields = ['images', 'answerImages']
const pending = (list) => Array.isArray(list) && list.some((item) => typeof item !== 'string')

async function currentUpload(db, id) {
  const row = await db.mistakes.get(id)
  if (!row || !fields.some((field) => pending(row[field]))) return null
  if (await db.syncMeta.get(`conflict:${id}`)) return null
  // A concurrent edit to a different copy does not change the first token.
  // Wait for the sync engine to reconcile duplicates before binding any keys.
  const [queued, other] = await db.outbox.where('recordId').equals(id).limit(2).toArray()
  if (other) return null
  if (queued && !queued.record) return null
  return { row, version: queued?.version, queueId: queued?.id }
}

export async function flushMistakeImages(enqueue, scope = syncSession()) {
  scope.assertCurrent()
  const uploaded = []
  const { db } = scope
  const tables = [db.mistakes, db.outbox, db.syncMeta]
  const ids = await db.mistakes
    .filter((row) => fields.some((field) => pending(row[field])))
    .primaryKeys()
  for (const id of ids) {
    scope.assertCurrent()
    const before = await db.transaction('r', tables, () => currentUpload(db, id))
    if (!before) continue
    const patch = {}
    let stop = false
    // 上传期间不持有 IndexedDB 写锁，允许继续编辑、复习和删除。
    for (const field of fields) {
      if (!pending(before.row[field])) continue
      const res = await uploadList(before.row[field], scope, id, field)
      patch[field] = res.out
      stop ||= res.stop
    }
    const saved = await db.transaction('rw', tables, async () => {
      scope.assertCurrent()
      const now = await currentUpload(db, id)
      // 同大小的替换图也会产生新的待发版本，旧结果不得写回。
      if (
        !now ||
        now.queueId !== before.queueId ||
        now.version !== before.version ||
        now.row._rev !== before.row._rev ||
        now.row.updatedAt !== before.row.updatedAt
      )
        return null
      // 另一窗口可能只补传了部分图片，保留它已经写入的键。
      const row = { ...now.row }
      for (const field of Object.keys(patch)) {
        row[field] = now.row[field].map((item, i) =>
          typeof item === 'string' ? item : patch[field][i],
        )
      }
      const failed = fields.some((field) => pending(row[field]))
      await db.mistakes.put(row)
      // Keep queued keys aligned with partial progress. readyChanges still
      // waits for every Blob, and a failed retry alone creates no new version.
      const advanced = Object.keys(patch).some((field) =>
        row[field].some(
          (item, i) => typeof item === 'string' && typeof now.row[field][i] !== 'string',
        ),
      )
      if (enqueue && (!failed || advanced)) await enqueue('mistakes', row, now.row)
      scope.assertCurrent()
      return failed ? null : row
    })
    if (saved) uploaded.push(saved)
    // 单张图片被拒绝时保留该图，继续处理其他错题。
    if (stop) break
  }
  scope.assertCurrent()
  return uploaded
}
