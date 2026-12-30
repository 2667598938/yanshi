import { blobToDataUrl } from './image'

function readSnapshot(database) {
  return Promise.all([
    database.subjects.toArray(),
    database.sessions.toArray(),
    database.tasks.toArray(),
    database.mistakes.toArray(),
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
