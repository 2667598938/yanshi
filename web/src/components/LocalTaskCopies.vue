<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { liveQuery } from 'dexie'
import { inspectLocalCopies, resolveLocalCopy } from '../sync/engine'
import { labels, summary, description, details, display } from '../utils/recordDisplay'
import { useTimerStore } from '../stores/timer'
import { useTasksStore } from '../stores/tasks'
import { useSubjectsStore } from '../stores/subjects'
import { useTimeNodesStore } from '../stores/timeNodes'
import { useMistakesStore } from '../stores/mistakes'
import { useProfileStore } from '../stores/profile'
import { useLearningSettingsStore } from '../stores/learningSettings'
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
              {{ labels[key] || key }} · {{ display(key, value, row.record.type, subjects) }}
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
