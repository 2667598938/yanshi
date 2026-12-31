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

async function uploadKey(blob, slot) {
  const receipt = await attachmentApi.uploadImage(uploadFile(blob), 'mistake', slot)
  if (typeof receipt?.key !== 'string' || !receipt.key.trim()) throw new Error('缺少附件回执')
  return receipt.key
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
      const key = await uploadKey(item, slot)
      scope.assertCurrent()
      out.push(key)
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

// The upload receipt is not a learning-record receipt. Recovery bytes stay in
// this account's IndexedDB, outside JSON commands and the evictable image cache.
const uploadPrefix = 'mistakeUpload:'
const hasKey = (row, key) =>
  fields.some((field) => Array.isArray(row?.[field]) && row[field].includes(key))

async function rememberUploads(db, previous, row) {
  const key = uploadPrefix + row.id
  const originals = (await db.syncMeta.get(key))?.value ?? []
  for (const field of fields) {
    if (!Array.isArray(previous[field])) continue
    for (const [i, blob] of previous[field].entries()) {
      const image = row[field][i]
      if (blob instanceof Blob && typeof image === 'string') {
        originals.push({ image, blob, slot: field + ':' + i + ':' + row.id })
      }
    }
  }
  if (originals.length) await db.syncMeta.put({ key, value: originals })
}

export async function hasUploads(db, id, record) {
  const entry = await db.syncMeta.get(uploadPrefix + id)
  return entry?.value.some((x) => hasKey(record, x.image))
}

export async function releaseUploads(db, id, committed) {
  const key = uploadPrefix + id
  const entry = await db.syncMeta.get(key)
  if (!entry) return
  const keep = entry.value.filter((x) => !hasKey(committed, x.image))
  if (!keep.length) await db.syncMeta.delete(key)
  else if (keep.length !== entry.value.length) await db.syncMeta.put({ key, value: keep })
}

// Only a matched, definitive image rejection can trigger re-upload. Lost
// receipts must replay the existing operation first. A repeat of a live slot
// returns its existing key without charging for another copy.
async function recoveryTarget(db, id, matches) {
  const [item, duplicate] = await db.outbox.where('recordId').equals(id).limit(2).toArray()
  if (duplicate || (await db.syncMeta.get('conflict:' + id))) return
  const key = uploadPrefix + id
  if (!item || !item.record) {
    await db.syncMeta.delete(key)
    return
  }
  const row = await db.mistakes.get(id)
  if (!row || item.type !== 'mistake') return
  const entry = await db.syncMeta.get(key)
  if (!entry) return
  const originals = entry.value.filter((x) => hasKey(row, x.image) || hasKey(item.record, x.image))
  if (!originals.length) {
    await db.syncMeta.delete(key)
    return
  }
  if (originals.length !== entry.value.length) await db.syncMeta.put({ key, value: originals })
  if (!item.imageIssue || !item.retryImages || fields.some((field) => pending(row[field]))) return
  if (!matches(item, 'mistake', row)) return
  return {
    row,
    item,
    originals: originals.filter((x) => hasKey(row, x.image) && hasKey(item.record, x.image)),
  }
}

async function recoverUploads(scope, enqueue, tables, matches) {
  const { db } = scope
  const keys = await db.syncMeta.where('key').startsWith(uploadPrefix).primaryKeys()
  for (const key of keys) {
    scope.assertCurrent()
    const id = key.slice(uploadPrefix.length)
    const before = await db.transaction('rw', tables, () => recoveryTarget(db, id, matches))
    if (!before) continue
    const replacements = new Map()
    try {
      for (const { image, blob, slot } of before.originals) {
        scope.assertCurrent()
        const uploaded = await uploadKey(blob, slot)
        if (uploaded !== image) replacements.set(image, uploaded)
      }
    } catch {
      scope.assertCurrent()
      continue
    }
    scope.assertCurrent()
    await db.transaction('rw', tables, async () => {
      const now = await recoveryTarget(db, id, matches)
      if (
        !now ||
        now.item.id !== before.item.id ||
        now.item.version !== before.item.version ||
        now.item.expectedRevision !== before.item.expectedRevision ||
        JSON.stringify(now.item.record) !== JSON.stringify(before.item.record) ||
        now.row.updatedAt !== before.row.updatedAt ||
        now.row._rev !== before.row._rev
      )
        return
      scope.assertCurrent()
      if (!replacements.size) {
        // An unrelated legacy reference is missing. Do not loop on valid slots.
        await db.outbox.update(now.item.id, { retryImages: undefined })
        return
      }
      const row = { ...now.row }
      for (const field of fields) {
        if (Array.isArray(row[field])) row[field] = row[field].map((x) => replacements.get(x) ?? x)
      }
      const value = now.originals.map((x) => ({
        ...x,
        image: replacements.get(x.image) ?? x.image,
      }))
      await db.syncMeta.put({ key, value })
      await db.mistakes.put(row)
      await enqueue('mistakes', row, now.row)
      scope.assertCurrent()
    })
  }
}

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

export async function flushMistakeImages(enqueue, scope = syncSession(), matches) {
  scope.assertCurrent()
  const uploaded = []
  const { db } = scope
  const tables = [db.mistakes, db.outbox, db.syncMeta]
  if (enqueue && matches) await recoverUploads(scope, enqueue, tables, matches)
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
      if (enqueue) await rememberUploads(db, now.row, row)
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
