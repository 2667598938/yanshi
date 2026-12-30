// Only send the approved candidates, never a list of the user's private drafts.
// Read the live records and every queue representation in the same snapshot.
export async function reclaimPreview(db, summary) {
  if (!Array.isArray(summary?.candidates)) throw new Error('暂时无法核对图片清单，请稍后重试')
  const candidates = new Map()
  for (const image of summary.candidates) {
    if (
      !image ||
      typeof image.key !== 'string' ||
      !image.key ||
      !Number.isSafeInteger(image.size) ||
      image.size < 0
    )
      throw new Error('图片清单无效，请重新读取')
    candidates.set(image.key, image.size)
  }
  function protect(record) {
    for (const field of ['images', 'answerImages']) {
      for (const image of record?.[field] ?? []) {
        candidates.delete(typeof image === 'string' ? image : image?.key)
      }
    }
  }
  if (candidates.size) {
    const { mistakes, outbox, syncMeta, kv } = db
    await db.transaction('r', mistakes, outbox, syncMeta, kv, async () => {
      await mistakes.each(protect)
      await outbox.each((item) => protect(item.record))
      await syncMeta
        .where('key')
        .startsWith('conflict:')
        .each(({ value }) => {
          protect(value?.localRecord)
          protect(value?.serverRecord)
        })
      const batch = (await syncMeta.get('pendingLearningCommand'))?.value
      for (const item of batch?.items ?? []) protect(item.record)
      await kv
        .where('key')
        .startsWith('ai:draft')
        .each((row) => protect(row.value))
    })
  }
  const selected = Array.from(candidates, ([key, size]) => ({ key, size })).slice(0, 500)
  return {
    ...summary,
    candidates: selected,
    held: summary.candidates.length - candidates.size,
    remaining: candidates.size - selected.length,
    orphan_count: selected.length,
    orphan_bytes: selected.reduce((total, item) => total + item.size, 0),
  }
}
