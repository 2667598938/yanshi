// 只进本人独立库的本地元数据，绝不进入学习同步队列。每个页面独立写入，
// 按内容版本清除，避免一个标签页的旧确认删除另一标签页的新输入。
export function examDrafts(scope, owner) {
  const table = scope.db.syncMeta
  const prefix = 'strict-exam:' + owner + ':'
  function valid(row) {
    return (
      row?.key?.startsWith(prefix) &&
      typeof row.answer === 'string' &&
      row.answer.length <= 10000 &&
      typeof row.version === 'string' &&
      typeof row.attempt === 'string' &&
      Number.isInteger(row.revision)
    )
  }
  return {
    async list() {
      scope.assertCurrent()
      const rows = await table.where('key').startsWith(prefix).toArray()
      scope.assertCurrent()
      return rows.filter(valid)
    },
    make(row, answer, key) {
      return {
        key: key || prefix + crypto.randomUUID(),
        version: crypto.randomUUID(),
        attempt: row.attempt_id,
        revision: row.revision,
        subject: row.subject,
        year: row.year,
        answer,
      }
    },
    async put(entry) {
      scope.assertCurrent()
      if (!valid(entry)) throw new Error('本机答题稿格式无效')
      await table.put(entry)
    },
    async remove(entry) {
      scope.assertCurrent()
      if (!valid(entry)) return
      await scope.db.transaction('rw', table, async () => {
        if ((await table.get(entry.key))?.version === entry.version) await table.delete(entry.key)
      })
    },
  }
}
