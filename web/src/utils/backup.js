import { blobToDataUrl } from './image'

async function readMistakes(database) {
  const rows = await database.mistakes.toArray()
  if (!database.syncMeta) return rows
  // An upload key may be reclaimed before its record is acknowledged. Read
  // originals with the same snapshot, scoped to this account and mistake.
  const pending = await database.syncMeta.bulkGet(rows.map((row) => 'mistakeUpload:' + row.id))
  return rows.map((row, index) => {
    const entry = pending[index]
    if (!entry) return row
    if (!Array.isArray(entry.value)) throw new Error('待同步图片信息损坏')
    const originals = new Map(entry.value.map(({ image, blob }) => [image, blob]))
    const copy = { ...row }
    for (const field of ['images', 'answerImages']) {
      copy[field] = (row[field] || []).map((key) => {
        // Match the current key, never a stale slot after removal or reordering.
        if (typeof key !== 'string' || !originals.has(key)) return key
        const blob = originals.get(key)
        if (
          !blob?.size ||
          blob.size > 5 * 1024 * 1024 ||
          !['image/jpeg', 'image/png', 'image/webp'].includes(blob.type)
        )
          throw new Error('待同步原图无效或过大')
        return blob
      })
    }
    return copy
  })
}

function readSnapshot(database) {
  return Promise.all([
    database.subjects.toArray(),
    database.sessions.toArray(),
    database.tasks.toArray(),
    readMistakes(database),
    database.kv?.get?.('learning-settings'),
    database.kv?.get?.('profile'),
    database.timeNodes?.toArray?.(),
  ])
}

// 所有本地题图和解析图都可序列化后才生成备份；读取失败时不产出残缺文件。
export async function buildBackup(database, settings) {
  // 图片编码可以跨越账号切换。先在同一个只读事务中取齐所有表，编码时不再读库。
  const ownerId = database.name?.match(/_u(\d+)$/)?.[1] || null
  const tables = ['subjects', 'sessions', 'tasks', 'mistakes', 'kv', 'timeNodes']
  if (database.syncMeta) tables.push('syncMeta')
  const [subjects, sessions, tasks, rows, learningSettings, profile, timeNodes] =
    await (database.transaction
      ? database.transaction('r', tables, () => readSnapshot(database))
      : readSnapshot(database))
  const mistakes = []
  for (const row of rows) {
    const item = { ...row }
    for (const field of ['images', 'answerImages']) {
      item[field] = await Promise.all(
        (row[field] || []).map((image) =>
          typeof image === 'string' ? image : blobToDataUrl(image),
        ),
      )
    }
    mistakes.push(item)
  }
  return {
    app: 'yanshi',
    version: 5,
    exportedAt: new Date().toISOString(),
    settings,
    ownerId,
    learningSettings: learningSettings?.value || null,
    profile: profile?.value || null,
    subjects,
    sessions,
    tasks,
    mistakes,
    timeNodes: timeNodes || [],
  }
}
