<script setup>
// 多设备同步冲突裁决：40902 时由 sync/engine 把冲突记录挂起到 syncState.pendingConflicts，
// 本组件弹层让用户选择「保留本机（覆盖云端）」或「采用云端（丢弃本机改动）」，
// 保证冲突可收敛、不再无限重试。
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { syncState, resolveConflict } from '../sync/engine'
import { settingDifferences } from '../utils/settingDiff'
import { cloudVersions } from '../utils/cloudVersions'
import { useSubjectsStore } from '../stores/subjects'
import VerifiedAttachmentImage from './VerifiedAttachmentImage.vue'
import { askConfirm } from '../composables/useConfirm'

const busy = ref(false)
const error = ref('')
const deferred = ref(new Set())
const visible = computed(() => syncState.pendingConflicts.filter((c) => !deferred.value.has(c)))
const hasCopies = ref(false)
const hasOriginals = ref(false)
const subjects = useSubjectsStore()
const versions = computed(() => cloudVersions(visible.value[0], subjects))
const decoded = ref(new Map())
const attemptId = ref(0)
const awaitingImages = computed(() =>
  versions.value.some(
    (version) =>
      version.invalid || version.pictures.some(({ slot, key }) => decoded.value.get(slot) !== key),
  ),
)
function retryPictures() {
  decoded.value.clear()
  attemptId.value++
}
function incompatibleTypes(entry) {
  return (
    entry.ambiguousTypes || (entry.serverRecord?.type && entry.serverRecord.type !== entry.type)
  )
}
let activeChoice
watch(
  () => visible.value[0],
  () => {
    hasCopies.value = false
    hasOriginals.value = false
    retryPictures()
    error.value = ''
    activeChoice?.abort()
    busy.value = false
  },
)
onBeforeUnmount(() => activeChoice?.abort())

async function choose(entry, choice) {
  if (
    busy.value ||
    visible.value[0] !== entry ||
    awaitingImages.value ||
    (choice === 'cloud' && hasOriginals.value)
  )
    return
  const attempt = new AbortController()
  activeChoice = attempt
  const current = () => !attempt.signal.aborted && visible.value[0] === entry
  busy.value = true
  error.value = ''
  try {
    if (entry.invalidSession) {
      const accepted = await askConfirm(
        '确认放弃这条本机无效修改？云端有效版本会保留，若云端没有则删除本机记录。',
        { signal: attempt.signal },
      )
      if (!accepted || !current()) return
    }
    const result = await resolveConflict(entry.id, choice)
    if (!current()) return
    if (result === 'originals') {
      hasOriginals.value = true
      error.value = '本机新增了尚未上传的原图，不能直接丢弃。可保留本机版本并补传，或稍后再处理。'
    }
    if (result === 'copies') {
      hasCopies.value = true
      error.value = '发现其他本机副本，本次选择未生效。所有版本已保留，请先备份并核对。'
    }
    if (result === 'changed') error.value = '其他页面更新了内容，请重新核对后选择。'
  } catch {
    if (current()) error.value = '保存选择失败，两个版本已保留，请重试。'
  } finally {
    if (activeChoice === attempt) {
      activeChoice = null
      busy.value = false
    }
  }
}
</script>

<template>
  <div v-if="visible.length" class="cf-mask">
    <div
      v-for="c in visible.slice(0, 1)"
      :key="c.id"
      class="cf-card"
      role="dialog"
      aria-modal="true"
    >
      <small v-if="visible.length > 1" class="pending-count"
        >还有 {{ visible.length }} 项需要确认</small
      >
      <div class="cf-title">
        {{ c.invalidSession ? '计时校验未通过' : '同步冲突' }} · {{ c.label }}
      </div>
      <div v-if="incompatibleTypes(c)">
        <p class="cf-desc" role="alert">
          不同类型的学习记录使用了同一编号「{{
            c.id
          }}」。已保留原有内容，请先备份并核对。其他记录可继续同步。
        </p>
        <button class="cf-btn cloud" @click="deferred.add(c)">稍后处理</button>
      </div>
      <template v-else>
        <p class="cf-desc">
          <template v-if="c.invalidSession"
            >{{ c.message }}。本机记录已挂起且不计入统计，其他记录仍可同步。</template
          ><template v-else
            >这条{{
              c.label
            }}在另一台设备上被改动过，与本机待同步内容不一致。请选择保留哪一份。</template
          >
        </p>
        <div v-if="c.type === 'task'" class="versions">
          <div
            v-for="(version, label) in { 本机: c.localRecord, 云端: c.serverRecord }"
            :key="label"
          >
            <b>{{ label }}</b>
            <div v-if="version">
              <strong>{{ version.title }}</strong>
              <small
                >{{ version.done ? '已完成' : '未完成' }} ·
                {{ version.dueDate ? '截止 ' + version.dueDate : '无截止日' }} ·
                {{ version.scheduledDay ? '排期 ' + version.scheduledDay : '待排' }}</small
              >
              <small v-if="version.estimatedMin">预计 {{ version.estimatedMin }} 分钟</small>
              <small v-if="version.acceptCriteria">验收要求 · {{ version.acceptCriteria }}</small>
            </div>
            <span v-else>已删除</span>
          </div>
        </div>
        <div v-else-if="versions.length" :key="attemptId" class="versions">
          <div v-for="version in versions" :key="version.side">
            <b>{{ version.side }}</b>
            <div class="entry">
              <strong>{{ version.title }}</strong>
              <small v-for="field in version.fields" :key="field.key">
                {{ field.label }} · {{ field.value }}
              </small>
              <figure v-for="picture in version.pictures" :key="picture.slot">
                <figcaption>{{ picture.label }}</figcaption>
                <VerifiedAttachmentImage
                  mistake
                  :image-key="picture.key"
                  @decoded="decoded.set(picture.slot, $event)"
                  @unavailable="decoded.delete(picture.slot)"
                >
                  <small>图片无法读取</small>
                </VerifiedAttachmentImage>
              </figure>
            </div>
          </div>
        </div>
        <div v-else class="cf-hint">
          <span class="chip" :class="{ del: !c.localRecord }">
            本机：{{ c.localRecord ? '已修改' : '已删除' }}
          </span>
          <span class="chip" :class="{ del: !c.serverRecord }">
            云端：{{ c.serverRecord ? '已修改' : '已删除' }}
          </span>
        </div>
        <div v-if="c.type === 'preferences' || c.type === 'profile'" class="versions">
          <div v-for="field in settingDifferences(c)" :key="field.key" class="setting">
            <strong>{{ field.label }}</strong>
            <b>本机</b><span>{{ field.local }}</span> <b>云端</b><span>{{ field.cloud }}</span>
          </div>
        </div>
        <p v-if="awaitingImages" class="cf-desc" role="status">
          图片尚未全部显示，已保留两份记录。
          <button type="button" class="retry-pictures" @click="retryPictures">重新加载图片</button>
        </p>
        <button
          v-if="awaitingImages || hasOriginals"
          type="button"
          :disabled="busy"
          class="defer"
          @click="deferred.add(c)"
        >
          稍后处理
        </button>
        <p v-if="error" class="cf-desc" role="alert">{{ error }}</p>
        <button v-if="hasCopies" class="cf-btn cloud" @click="deferred.add(c)">稍后处理</button>
        <div v-else class="cf-actions">
          <button
            class="cf-btn cloud"
            :disabled="busy || awaitingImages || hasOriginals"
            @click="choose(c, 'cloud')"
          >
            {{ c.invalidSession ? '确认后放弃本机无效修改' : '用云端' }}
            <small>{{
              c.invalidSession ? '云端有效版本保留；云端无此项则删除本机记录' : '丢弃本机改动'
            }}</small>
          </button>
          <button
            v-if="!c.invalidSession"
            class="cf-btn local"
            :disabled="busy || awaitingImages"
            @click="choose(c, 'local')"
          >
            保留本机
            <small>覆盖云端</small>
          </button>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.cf-mask {
  position: fixed;
  inset: 0;
  z-index: 9999;
  background: rgba(21, 36, 60, 0.42);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  padding: 20px;
  backdrop-filter: blur(2px);
}
.cf-card {
  width: 100%;
  max-width: 420px;
  box-sizing: border-box;
  max-height: 100%;
  overflow: auto;
  overflow-wrap: anywhere;
  background: var(--card);
  border-radius: var(--radius);
  box-shadow: 0 12px 36px rgba(22, 41, 77, 0.22);
  padding: 20px 18px 18px;
}
.cf-title {
  font-size: 16px;
  font-weight: 700;
  color: var(--night);
  margin-bottom: 8px;
}
.cf-desc {
  margin: 0 0 14px;
  font-size: 14px;
  color: var(--sub);
  line-height: 1.6;
}
.versions {
  display: grid;
  gap: 8px;
  margin-bottom: 16px;
}
.versions > div {
  display: grid;
  grid-template-columns: 3em minmax(0, 1fr);
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  font-size: 14px;
  line-height: 1.5;
  color: var(--night);
}
.entry {
  min-width: 0;
  white-space: pre-wrap;
}
.entry figure {
  margin: 8px 0 0;
}
.entry img {
  display: block;
  max-width: 100%;
  height: auto;
  border-radius: 8px;
}
.defer,
.retry-pictures {
  color: var(--primary-deep);
  min-height: 44px;
  font-size: 14px;
}
.setting strong {
  grid-column: 1 / -1;
  margin-bottom: 4px;
}
.setting span {
  white-space: pre-wrap;
}
.versions b {
  color: var(--primary-deep);
}
.versions small,
.pending-count {
  display: block;
  color: var(--sub);
  margin-top: 3px;
}
.cf-hint {
  display: flex;
  gap: 8px;
  margin-bottom: 18px;
  flex-wrap: wrap;
}
.chip {
  font-size: 14px;
  padding: 4px 10px;
  border-radius: 999px;
  background: #eef4fb;
  color: var(--primary-deep);
  border: 1px solid var(--line);
}
.chip.del {
  background: #fdeeed;
  color: var(--tomato-deep);
}
.cf-actions {
  display: flex;
  gap: 10px;
}
.cf-btn {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 2px;
  padding: 11px 8px;
  border-radius: var(--radius-sm);
  border: none;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  line-height: 1.3;
}
.cf-btn small {
  font-size: 12px;
  font-weight: 400;
  opacity: 0.82;
}
.cf-btn.cloud {
  background: #eef2f7;
  color: var(--sub);
}
.cf-btn.local {
  background: var(--primary);
  color: #fff;
}
.cf-btn.local:active {
  background: var(--primary-deep);
}
.cf-btn.cloud:active {
  background: #e2e9f1;
}
</style>
