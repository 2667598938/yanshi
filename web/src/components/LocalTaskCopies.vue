<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { liveQuery } from 'dexie'
import { inspectLocalCopies, resolveLocalCopy } from '../sync/engine'
import { fmtClock } from '../utils/date'
import { useTimerStore } from '../stores/timer'
import { useTasksStore } from '../stores/tasks'
import { useSubjectsStore } from '../stores/subjects'
import { useTimeNodesStore } from '../stores/timeNodes'
import { useMistakesStore } from '../stores/mistakes'
import { useProfileStore } from '../stores/profile'
import { useLearningSettingsStore } from '../stores/learningSettings'
import { settingLabels, displaySetting } from '../utils/settingDiff'
import { PHASE_MAP, REASON_MAP } from '../data/subjects'
import { askConfirm } from '../composables/useConfirm'
import VerifiedAttachmentImage from './VerifiedAttachmentImage.vue'
import { useToast } from '../composables/useToast'

const props = defineProps({ captureScope: { type: Function, required: true } })
const scope = props.captureScope()
const tasks = useTasksStore()
const subjects = useSubjectsStore()
const settings = { preferences: useLearningSettingsStore(), profile: useProfileStore() }
const targets = {
  session: { table: 'sessions', store: useTimerStore(), listKey: 'sessions' },
  mistake: { table: 'mistakes', store: useMistakesStore() },
  task: { table: 'tasks', store: tasks },
  subject: { table: 'subjects', store: subjects },
  timeNode: { table: 'timeNodes', store: useTimeNodesStore() },
}
const { toast } = useToast()
const groups = ref([])
const busy = ref(false)
const error = ref('')
let confirmation
const previews = ref(new Map())
const imageVersions = new Map()
const imageFields = { images: '题目图', answerImages: '解析图' }

function showImages(group, open) {
  if (!group.imageKeys) return
  if (open) previews.value.set(group.id, new Map())
  else previews.value.delete(group.id)
}

function previewResult(group, slot, key) {
  const preview = previews.value.get(group.id)
  if (!preview || !scope.isCurrent()) return
  if (key) preview.set(slot, key)
  else preview.delete(slot)
}

function hasOriginals(group) {
  return group.imageKeys?.some((image) => image instanceof Blob)
}

function viewedImages(group) {
  if (!group.imageKeys) return []
  const preview = previews.value.get(group.id)
  if (!preview) return null
  const loaded = []
  for (const row of group.rows) {
    for (const field of Object.keys(imageFields)) {
      for (const [index, key] of (row.record?.[field] || []).entries()) {
        if (preview.get(row.id + ':' + field + ':' + index) !== key) return null
        loaded.push(key)
      }
    }
  }
  return loaded
}

const subscription = liveQuery(() => inspectLocalCopies(scope.db)).subscribe({
  next(value) {
    if (!scope.isCurrent()) return
    // A changed copy needs a fresh disclosure and fresh image load events.
    const previous = new Map(groups.value.map((group) => [group.id, group]))
    const images = value.filter((group) => group.imageKeys)
    for (const id of imageVersions.keys()) {
      if (!images.some((group) => group.id === id)) {
        imageVersions.delete(id)
        previews.value.delete(id)
      }
    }
    for (const group of images) {
      if (JSON.stringify(previous.get(group.id)) !== JSON.stringify(group)) {
        previews.value.delete(group.id)
        imageVersions.set(group.id, Symbol())
      }
    }
    groups.value = value
  },
  error() {
    if (scope.isCurrent()) error.value = '未能读取本机待同步版本，请重新打开此页。'
  },
})
onBeforeUnmount(() => {
  subscription.unsubscribe()
  confirmation?.abort()
})

const labels = {
  ...settingLabels,
  subjectId: '科目',
  chapter: '章节',
  reason: '错因',
  idea: '思路',
  analysis: '解析',
  sessionId: '关联专注记录',
  taskId: '关联任务',
  deviceId: '记录设备',
  startedAt: '开始时间',
  endedAt: '结束时间',
  date: '学习日',
  plannedMin: '计划时长',
  actualSec: '实际专注',
  pauseAccum: '累计暂停',
  maxPauseMs: '最长暂停',
  activityType: '活动类型',
  learningContent: '学习内容',
  note: '笔记',
  end_reason: '结束原因',
  sourceDate: '来源日期',
  stage: '已完成阶段',
  nextReviewAt: '下次复习',
  updatedAt: '修改时间',
  history: '复习历史',
  phase: '阶段',
  scheduledDay: '排期',
  originalScheduledDay: '原排期',
  dayPeriod: '时段',
  estimatedMin: '预计分钟',
  acceptCriteria: '验收要求',
  dueDate: '截止日',
  createdAt: '创建时间',
  doneAt: '完成时间',
  source: '来源',
  icon: '图标',
  color: '颜色',
  tags: '标签',
  order: '排序',
  builtin: '内置科目',
  show_on_home: '首页显示',
  custom_msg: '自定义寄语',
}
function name(record) {
  if (record.type === 'preferences') return '专注 ' + record.value.focusMin + ' 分钟'
  if (record.type === 'profile') return record.value.nickname || '资料更新'
  if (record.type === 'session')
    return (
      record.date +
      (record.mode === 'timer' ? ' · 倒计时' : ' · 正计时') +
      ' · ' +
      fmtClock(record.actualSec)
    )
  if (record.type === 'mistake') return record.content || '图片错题'
  if (record.type === 'subject') return record.name
  if (record.type === 'timeNode') return record.value.node_name
  return record.title
}
function description(record) {
  if (settings[record.type]) return name(record)
  if (record.type === 'session')
    return name(record) + (record.status === 'done' ? ' · 已完成' : ' · 提前结束')
  if (record.type === 'mistake') return name(record) + (record.mastered ? ' · 已掌握' : ' · 待复习')
  if (record.type === 'timeNode') return name(record) + ' · ' + record.value.target_date
  if (record.type === 'subject') return name(record) + (record.archived ? ' · 已归档' : ' · 使用中')
  return name(record) + (record.done ? ' · 已完成' : ' · 未完成')
}
function summary(group) {
  const first = group.rows.find((row) => row.record)
  return first ? group.label + ' · ' + name(first.record) : '已删除的' + group.label
}
function details(record) {
  if (settings[record.type]) {
    const entries = Object.entries(record.value)
    if (record.updatedAt) entries.push(['updatedAt', record.updatedAt])
    return entries
  }
  const headings = {
    session: ['type', 'id', 'mode', 'status'],
    mistake: ['type', 'id', 'content', 'mastered', 'images', 'answerImages'],
    task: ['type', 'id', 'title', 'done'],
    subject: ['type', 'id', 'name', 'archived'],
    timeNode: ['node_name', 'target_date'],
  }
  const fields = record.type === 'timeNode' ? record.value : record
  return Object.entries(fields).filter(
    ([key, value]) =>
      !headings[record.type].includes(key) &&
      value != null &&
      value !== '' &&
      !(key === 'doneAt' && !value),
  )
}
function display(key, value, type) {
  if (settings[type]) return displaySetting(key, value)
  if (type === 'session') {
    if (['startedAt', 'endedAt', 'createdAt'].includes(key))
      return new Date(value).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) + '（北京时间）'
    if (key === 'actualSec') return value + ' 秒'
    if (key === 'plannedMin') return value + ' 分钟'
    if (key === 'pauseAccum' || key === 'maxPauseMs') return value + ' 毫秒'
    if (key === 'end_reason')
      return {
        completed: '完成',
        abandoned: '主动结束',
        timeout: '计时超时',
        pause_timeout: '暂停超时',
      }[value]
  }
  if (type === 'mistake') {
    if (key === 'reason') return REASON_MAP[value]?.name || value
    const time = (ms) =>
      new Date(ms).toLocaleString('zh-CN', { timeZone: 'Asia/Shanghai' }) + '（北京时间）'
    if (['createdAt', 'updatedAt', 'nextReviewAt'].includes(key)) return time(value)
    if (key === 'history')
      return (
        value
          .map((entry) =>
            [
              entry.date,
              time(entry.at),
              '第 ' + (entry.fromStage + 1) + ' 阶段',
              entry.intervalMinutes && entry.intervalMinutes + ' 分钟',
              entry.remembered ? '记住了' : '需巩固',
            ]
              .filter(Boolean)
              .join(' · '),
          )
          .join('\n') || '无'
      )
  }
  if (key === 'builtin' || key === 'show_on_home') return value ? '是' : '否'
  if (key === 'tags' && Array.isArray(value)) return value.join('、') || '无'
  if (key === 'subjectId') return subjects.byId[value]?.name || value
  if (key === 'phase') return PHASE_MAP[value]?.name || value
  if (key === 'source' && value === 'guest_local') return '游客记录'
  if (['createdAt', 'doneAt'].includes(key) && typeof value === 'number' && value > 0)
    return new Date(value).toLocaleString('zh-CN')
  if (key === 'dayPeriod')
    return { morning: '上午', afternoon: '下午', evening: '晚上' }[value] || value
  return value
}

async function choose(group, row, index) {
  if (busy.value || !scope.isCurrent() || !viewedImages(group)) return
  busy.value = true
  confirmation = new AbortController()
  const stop = watch(groups, (value) => {
    const next = value.find((item) => item.id === group.id)
    if (JSON.stringify(next) !== JSON.stringify(group)) confirmation.abort()
  })
  try {
    const title = row.record ? description(row.record) : summary(group)
    const shortTitle = [...title].length > 40 ? [...title].slice(0, 40).join('') + '…' : title
    const action = row.record ? '保留版本 ' + (index + 1) : '保持删除'
    const deletion = !row.record && row.expectedRevision ? '同步后也会删除对应的云端记录。' : ''
    const warning =
      hasOriginals(group) && group.current !== row.id
        ? '本机尚未上传的原图也将一并丢弃，无法恢复。'
        : ''
    const accepted = await askConfirm(
      `确认${action}「${shortTitle}」？此${group.label}的其他本机版本将被丢弃。${deletion}${warning}若云端已有更改，同步时会再请你核对。`,
      { signal: confirmation.signal, confirmLabel: '确认选择', danger: true },
    )
    if (!accepted || confirmation.signal.aborted || !scope.isCurrent()) return
    const images = viewedImages(group)
    if (!images) return toast('请重新核对图片')
    const saved = await resolveLocalCopy(scope, group, row.id, images)
    if (!scope.isCurrent()) return
    if (!saved) return toast('内容已变化，请重新核对。')
    if (settings[group.type]) {
      await settings[group.type].load(true)
      if (!scope.isCurrent()) return
    } else {
      const { table, store, listKey = 'list' } = targets[group.type]
      const rows = await scope.db[table].toArray()
      if (!scope.isCurrent()) return
      store[listKey] = rows
    }
    toast('已保留所选版本，待同步')
  } catch {
    if (scope.isCurrent()) toast('请重新打开此页核对本机版本')
  } finally {
    stop()
    confirmation = null
    busy.value = false
  }
}
</script>

<template>
  <p v-if="error" role="alert">{{ error }}</p>
  <section v-if="groups.length" class="card copies" aria-label="本机版本核对">
    <h3>{{ groups.length }} 条记录有多个本机版本</h3>
    <p>其他记录可继续同步。请展开记录，核对后选择要保留的版本。</p>
    <template v-for="group in groups" :key="group.id">
      <details
        v-if="group.rows"
        :key="imageVersions.get(group.id)"
        @toggle="showImages(group, $event.target.open)"
      >
        <summary>{{ summary(group) }} · {{ group.rows.length }} 个版本</summary>
        <p v-if="group.rows[0].expectedRevision">
          这些修改都基于云端第
          {{ group.rows[0].expectedRevision }} 版。若云端有更新，同步时会再次请你核对。
        </p>
        <p v-if="hasOriginals(group)">本机原图尚未上传。保留当前版本后，联网时会自动补传。</p>
        <p v-if="group.imageKeys && !viewedImages(group)" role="status">
          请核对全部图片，已上传的图片需要联网查看。图片未加载完整时保留所有版本，收起后再展开可重试。
        </p>
        <div v-for="(row, index) in group.rows" :key="row.id" class="version">
          <small>版本 {{ index + 1 }}{{ row.id === group.current ? ' · 本机当前版本' : '' }}</small>
          <template v-if="row.record">
            <strong>{{ description(row.record) }}</strong>
            <span v-for="[key, value] in details(row.record)" :key="key">
              {{ labels[key] || key }} · {{ display(key, value, row.record.type) }}
            </span>
            <template v-if="group.imageKeys && previews.has(group.id)">
              <template v-for="(label, field) in imageFields" :key="field">
                <figure v-for="(key, i) in row.record[field]" :key="key + ':' + i">
                  <figcaption>
                    {{ label }} {{ i + 1 }}{{ typeof key === 'string' ? '' : ' · 本机原图' }}
                  </figcaption>
                  <VerifiedAttachmentImage
                    mistake
                    :image-key="key"
                    @decoded="previewResult(group, row.id + ':' + field + ':' + i, $event)"
                    @unavailable="previewResult(group, row.id + ':' + field + ':' + i, null)"
                  >
                    <small>图片无法读取</small>
                  </VerifiedAttachmentImage>
                </figure>
              </template>
            </template>
          </template>
          <strong v-else>已删除</strong>
          <button
            type="button"
            class="btn btn-ghost"
            :disabled="busy || !viewedImages(group)"
            @click="choose(group, row, index)"
          >
            {{ row.record ? '保留版本 ' + (index + 1) : '保持删除' }}
          </button>
        </div>
      </details>
      <p v-else>{{ group.label }}的本机版本已保留，暂时无法在此选择。请勿清除本机数据。</p>
    </template>
  </section>
</template>

<style scoped>
.copies {
  margin-bottom: 12px;
  padding: 16px;
  font-size: 14px;
  overflow-wrap: anywhere;
}
.copies h3 {
  margin: 0;
  font-size: 16px;
}
.copies p,
.version small {
  color: var(--sub);
}
.copies summary {
  cursor: pointer;
  padding: 12px 0;
  color: var(--primary-deep);
  font-weight: 600;
}
.version strong,
.version span {
  white-space: pre-wrap;
}
.version {
  display: grid;
  gap: 6px;
  padding: 12px 0;
  line-height: 1.5;
  border-top: 1px solid var(--line);
}
.version span {
  font-size: 13px;
}
.version figure {
  margin: 0;
  min-width: 0;
  font-size: 13px;
}
.version img {
  display: block;
  max-width: 100%;
  height: auto;
  border-radius: 8px;
}
.version button {
  justify-self: start;
  min-height: 44px;
}
</style>
