import { blobToDataUrl } from './image'

// v5 is a local learning backup, not an account archive. Never serialize an entire
// profile, storage namespace or arbitrary database record.
const fields = {
  subjects: 'id name color icon order archived builtin createdAt updatedAt',
  sessions:
    'id source subjectId mode activityType learningContent taskId plannedMin actualSec status end_reason startedAt endedAt pauseAccum maxPauseMs date note createdAt updatedAt validation_issue conflict_flag conflict_duration_sec',
  tasks:
    'id title source subjectId phase dayPeriod acceptCriteria dueDate scheduledDay originalScheduledDay estimatedMin done doneAt createdAt updatedAt',
  mistakes:
    'id subjectId chapter reason content idea analysis sessionId sourceDate stage mastered nextReviewAt createdAt updatedAt',
  timeNodes: 'id',
  node: 'node_name target_date show_on_home custom_msg',
  history: 'date remembered at fromStage intervalMinutes stage',
  focusDay: 'version zone boundary',
  profile:
    'nickname target_school signature figure_id daily_goal_min exam_date notify_enabled custom_motto onboarding_state',
  preferences:
    'bulletEnabled bulletText focusMin shortBreakMin longBreakMin longBreakEvery majorTrack planningBudgetMin',
  settings: 'dailyGoalMin',
}
function pick(source, keys) {
  return Object.fromEntries(
    keys
      .split(' ')
      .filter(
        (k) =>
          Object.hasOwn(source || {}, k) &&
          (source[k] === null || ['string', 'number', 'boolean'].includes(typeof source[k])),
      )
      .map((k) => [k, source[k]]),
  )
}
function strings(value) {
  return Array.isArray(value) ? value.filter((v) => typeof v === 'string') : []
}
function session(row) {
  const item = pick(row, fields.sessions)
  if (row.focusDay) item.focusDay = pick(row.focusDay, fields.focusDay)
  if (Array.isArray(row.pauseIntervals))
    item.pauseIntervals = row.pauseIntervals
      .filter((p) => Array.isArray(p) && p.length === 2 && p.every(Number.isSafeInteger))
      .map((p) => [...p])
  else if (row.pauseIntervals === null) item.pauseIntervals = null
  return item
}
export async function buildBackup(database, settings = {}) {
  const [subjects, sessions, tasks, rows, nodes, learning, profile] = await Promise.all([
    database.subjects.toArray(),
    database.sessions.toArray(),
    database.tasks.toArray(),
    database.mistakes.toArray(),
    database.timeNodes?.toArray?.(),
    database.kv?.get?.('learning-settings'),
    database.kv?.get?.('profile'),
  ])
  const mistakes = []
  for (const row of rows) {
    const item = pick(row, fields.mistakes)
    if (row.tags) item.tags = strings(row.tags)
    if (Array.isArray(row.history)) item.history = row.history.map((h) => pick(h, fields.history))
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
    settings:
      profile?.value?.daily_goal_min === undefined
        ? pick(settings, fields.settings)
        : pick({ dailyGoalMin: profile.value.daily_goal_min }, fields.settings),
    ownerId: database.name?.match(/_u(\d+)$/)?.[1] || null,
    learningSettings: learning?.value ? pick(learning.value, fields.preferences) : null,
    profile: profile?.value ? pick(profile.value, fields.profile) : null,
    subjects: subjects.map((row) => ({
      ...pick(row, fields.subjects),
      ...(row.tags ? { tags: strings(row.tags) } : {}),
    })),
    sessions: sessions.map(session),
    tasks: tasks.map((row) => pick(row, fields.tasks)),
    mistakes,
    timeNodes: (nodes || []).map((row) => ({
      ...pick(row, fields.timeNodes),
      value: pick(row.value, fields.node),
    })),
  }
}

// A real DB handle and currency check share one scope; final check and browser
// hand-off are synchronous, so an account switch cannot interleave them.
export async function exportScopedBackup(scope, download) {
  scope.assertCurrent()
  const payload = await buildBackup(scope.db)
  scope.assertCurrent()
  download(payload)
}
