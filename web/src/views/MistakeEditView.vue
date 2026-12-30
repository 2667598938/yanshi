<script setup>
import { ref, onMounted, onBeforeUnmount, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ChevronLeft, X, NotebookPen } from 'lucide-vue-next'
import MistakeImages from '../components/MistakeImages.vue'
import { localAccountScope } from '../db'
import { useAuthStore } from '../stores/auth'
import MistakeImageCapture from '../components/MistakeImageCapture.vue'
import { useMistakesStore, mistakeVersion } from '../stores/mistakes'
import { useSubjectsStore } from '../stores/subjects'
import { useMistakeDraft } from '../composables/useMistakeDraft'
import { MistakeDraftConflict } from '../utils/mistakeDraft'
import { useMistakeReasons } from '../composables/useMistakeReasons'
import { MISTAKE_REASONS, REVIEW_INTERVALS, intervalLabel } from '../data/subjects'
import { todayKey, mdWeekLabel } from '../utils/date'
import { useToast } from '../composables/useToast'

const router = useRouter()
const route = useRoute()
const mistakes = useMistakesStore()
const subjects = useSubjectsStore()
const { toast } = useToast()

const QUICK_TAGS = ['数一', '408', '英语阅读', '政治', '竞赛', '真题', '高频']

const editingId = ref(null)
const missing = ref(false)
let original
const isPrefilled = ref(false)
const subjectOptions = computed(() => {
  const active = subjects.active
  if (active.some((subject) => subject.id === 'other')) return active
  return [...active, { id: 'other', name: '其他／未分类', color: '#64748b' }]
})
const fSubject = ref('')
const fChapter = ref('')
const fReason = ref('concept')
const tags = ref([])
const images = ref([])
const answerImages = ref([])
const fContent = ref('')
const fIdea = ref('')
const fAnalysis = ref('')
const fDate = ref(todayKey())
const sessionId = ref(null)
const tagInput = ref('')
const { custom: customReasons, notice: reasonNotice } = useMistakeReasons()
const saving = ref(false)
const processing = ref(false)
const questionPhotos = ref(null)
const answerPhotos = ref(null)
const auth = useAuthStore()
const scope = localAccountScope()
const owner = auth.user?.id
const generation = auth.sessionGeneration
let alive = true
onBeforeUnmount(() => {
  alive = false
})
function current() {
  return (
    alive && scope.isCurrent() && auth.user?.id === owner && auth.sessionGeneration === generation
  )
}

const reasonOptions = computed(() => {
  const rows = MISTAKE_REASONS.map((r) => ({ value: r.id, name: r.name }))
  for (const r of customReasons.value) {
    if (!rows.some((x) => x.value === r.name || x.name === r.name))
      rows.push({ value: r.name, name: r.name })
  }
  if (fReason.value && !rows.some((r) => r.value === fReason.value)) {
    rows.push({ value: fReason.value, name: fReason.value })
  }
  return rows
})

const dateLabel = computed(() => {
  if (!fDate.value) return ''
  try {
    return mdWeekLabel(fDate.value)
  } catch {
    return ''
  }
})

onMounted(() => {
  const q = route.query
  if (q.id) {
    const m = mistakes.list.find((x) => x.id === q.id)
    missing.value = !m
    if (m) {
      original = mistakeVersion(m)
      editingId.value = m.id
      fSubject.value = m.subjectId
      fChapter.value = m.chapter
      fReason.value = m.reason
      tags.value = [...(m.tags || [])]
      images.value = [...(m.images || [])]
      answerImages.value = [...(m.answerImages || [])]
      fContent.value = m.content
      fIdea.value = m.idea || ''
      fAnalysis.value = m.analysis || ''
      fDate.value = m.sourceDate
      sessionId.value = m.sessionId
    }
  } else {
    const prefillFields = [
      'subjectId',
      'content',
      'chapter',
      'idea',
      'analysis',
      'date',
      'sessionId',
    ]
    isPrefilled.value = prefillFields.some((field) => Object.hasOwn(q, field))
    const matchedSubject = subjects.active.find((subject) => subject.id === q.subjectId)
    fSubject.value = isPrefilled.value ? matchedSubject?.id || '' : 'other'
    fDate.value = q.date || todayKey()
    sessionId.value = q.sessionId || null
    fContent.value = String(q.content || '').slice(0, 4000)
    fChapter.value = String(q.chapter || '').slice(0, 100)
    fIdea.value = String(q.idea || '').slice(0, 4000)
    fAnalysis.value = String(q.analysis || '').slice(0, 4000)
  }
})

const sameSession = computed(() => auth.user?.id === owner && auth.sessionGeneration === generation)
const {
  state: draft,
  restore,
  discard,
  prepare,
  failure,
  stop,
} = useMistakeDraft(
  {
    fSubject,
    fChapter,
    fReason,
    tags,
    images,
    answerImages,
    fContent,
    fIdea,
    fAnalysis,
    fDate,
    tagInput,
  },
  { scope, auth, saving, manual: () => !route.query.id && !isPrefilled.value },
)

const blocked = computed(() => saving.value || processing.value || draft.busy || draft.conflict)
const invalidSubject = computed(
  () => !editingId.value && !subjectOptions.value.some((subject) => subject.id === fSubject.value),
)

function addTag(t) {
  const v = (t || '').trim()
  if (!v || tags.value.includes(v)) return
  if (tags.value.length >= 8) {
    toast('最多 8 个标签')
    return
  }
  tags.value.push(v)
  tagInput.value = ''
}
function removeTag(t) {
  tags.value = tags.value.filter((x) => x !== t)
}

function applyExtraction(extraction) {
  if (!current() || blocked.value) return
  fContent.value = extraction.content
  if (extraction.reason) fReason.value = extraction.reason
}

async function save() {
  if (blocked.value || missing.value || !current()) return
  if (!fContent.value.trim() && !images.value.length) {
    toast('请写下题干或笔记，或添加题目图')
    return
  }
  if (invalidSubject.value) {
    toast('请先选择所属科目')
    return
  }
  saving.value = true
  try {
    // 先保存本机图片与记录，补传由同步队列完成，不让网络请求阻塞收录。
    const payload = {
      subjectId: fSubject.value,
      chapter: fChapter.value.trim(),
      reason: fReason.value,
      tags: tags.value,
      content: fContent.value.trim(),
      idea: fIdea.value.trim(),
      analysis: fAnalysis.value.trim(),
      images: images.value,
      answerImages: answerImages.value,
      sourceDate: fDate.value,
    }
    if (editingId.value) {
      const result = await mistakes.update(editingId.value, payload, original)
      if (!current()) return
      if (result === 'missing' || result === 'changed') {
        toast(
          (result === 'missing' ? '原错题已不存在' : '原错题已在其他页面更新') +
            '，未覆盖。当前草稿仍保留，请先复制需要的内容。',
        )
        return
      }
      toast('已更新错题')
    } else {
      payload.sessionId = sessionId.value
      const handle = draft.active ? await prepare() : undefined
      if (!current()) return
      if (handle) await mistakes.add(payload, handle)
      else await mistakes.add(payload)
      stop()
      if (!current()) return
      toast(`已收录，将在 ${intervalLabel(REVIEW_INTERVALS[0])}后提醒复习`)
    }
    await router.push('/mistakes')
  } catch (error) {
    if (!current()) return
    if (error instanceof MistakeDraftConflict) {
      failure(error)
      return
    }
    console.error('错题保存失败', error)
    toast('保存失败，请重试。填写的内容仍保留在当前页')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <!-- 上传提示不替代本人和小组隐私鉴权 -->
  <div class="nav">
    <button class="back-btn" @click="router.back()"><ChevronLeft :size="20" /></button>
    <div>
      <div class="nav-title">{{ editingId || missing ? '编辑错题' : '记一道错题' }}</div>
      <div class="nav-sub">填写文字或添加题目图，保存后安排复习</div>
    </div>
  </div>

  <div v-if="!sameSession" class="page" role="alert">登录已变更，请重新打开错题本。</div>
  <div v-else-if="missing" class="page">
    <p role="alert">未找到原错题。请确认当前账号，或联网同步后重新打开。</p>
    <router-link to="/mistakes">返回错题本</router-link>
  </div>
  <div v-else class="page" :inert="saving || draft.busy">
    <div v-if="draft.message || (!draft.active && draft.choices.length)" class="draft-box">
      <span role="status">{{ draft.message }}</span>
      <button
        v-if="draft.active && !draft.conflict"
        type="button"
        class="draft-discard"
        :disabled="blocked"
        @click="discard"
      >
        丢弃草稿
      </button>
      <template v-if="!draft.active">
        <div v-for="entry in draft.choices" :key="entry.key" class="draft-choice">
          <span>本机草稿 · {{ entry.date }}</span>
          <button
            type="button"
            class="draft-restore"
            :disabled="blocked"
            @click="restore(entry.key)"
          >
            继续填写
          </button>
        </div>
      </template>
    </div>
    <p class="field-hint">
      题图和解析图仅自己可见。可在对应输入框粘贴截图，或选择 JPG、PNG、WebP，每张不超过 5
      MB。离线保存后，联网自动同步。<router-link to="/disclaimer">查看免责声明</router-link>
    </p>
    <div class="card">
      <div class="f-label">所属科目</div>
      <div class="pill-row">
        <button
          v-for="s in subjectOptions"
          :key="s.id"
          type="button"
          class="pill"
          :class="{ active: fSubject === s.id }"
          :aria-pressed="fSubject === s.id"
          :style="fSubject === s.id ? { background: s.color } : {}"
          @click="fSubject = s.id"
        >
          <span class="dot" :style="{ background: fSubject === s.id ? '#fff' : s.color }"></span
          >{{ s.name }}
        </button>
      </div>

      <p v-if="invalidSubject" class="field-hint">请先选择所属科目，再保存错题。</p>

      <div class="f-label">章节 / 知识点</div>
      <input
        v-model="fChapter"
        class="input"
        placeholder="如：极限与连续、进程调度"
        maxlength="30"
      />

      <div class="f-label">错误原因</div>
      <p v-if="reasonNotice" class="field-hint" role="status">{{ reasonNotice }}</p>
      <div class="pill-row">
        <button
          v-for="r in reasonOptions"
          :key="r.value"
          class="pill"
          :class="{ active: fReason === r.value }"
          :style="fReason === r.value ? { background: 'var(--tomato)' } : {}"
          @click="fReason = r.value"
        >
          {{ r.name }}
        </button>
      </div>
    </div>

    <div class="card">
      <div class="f-label">标签</div>
      <div class="tag-box">
        <span v-for="t in tags" :key="t" class="tag on">
          {{ t }}<button @click="removeTag(t)"><X :size="12" /></button>
        </span>
        <input
          v-model="tagInput"
          class="tag-input"
          placeholder="回车添加"
          @keyup.enter="addTag(tagInput)"
        />
      </div>
      <div class="pill-row quick">
        <button
          v-for="t in QUICK_TAGS"
          :key="t"
          class="pill"
          :class="{ used: tags.includes(t) }"
          @click="addTag(t)"
        >
          {{ t }}
        </button>
      </div>
    </div>

    <div class="card mk-main-card">
      <MistakeImageCapture
        :replacing="!!fContent.trim()"
        :disabled="blocked"
        :images="images"
        :attach="(file) => questionPhotos.add([file])"
        @apply="applyExtraction"
      />
      <div class="f-label">题干摘要 / 笔记</div>
      <textarea
        v-model="fContent"
        @paste="questionPhotos.paste($event)"
        class="big-input"
        rows="3"
        placeholder="题目、正确思路、自己卡在哪……"
      ></textarea>

      <MistakeImages
        ref="questionPhotos"
        v-model="images"
        label="题目图"
        :disabled="blocked"
        @busy="processing = $event"
      />

      <details class="advanced" :open="!!(fIdea || fAnalysis || answerImages.length)">
        <summary>补充思路、解析和解析图（可选）</summary>
        <div class="f-label">主要思路</div>
        <textarea
          v-model="fIdea"
          @paste="answerPhotos.paste($event)"
          class="big-input"
          rows="2"
          placeholder="这道题的关键切入点、为什么这么做"
        ></textarea>

        <div class="f-label">答案解析</div>
        <textarea
          v-model="fAnalysis"
          @paste="answerPhotos.paste($event)"
          class="big-input"
          rows="3"
          placeholder="标准答案或自己的解析，便于复习时对照"
        ></textarea>
        <MistakeImages
          ref="answerPhotos"
          v-model="answerImages"
          label="解析图"
          :disabled="blocked"
          @busy="processing = $event"
        />
      </details>

      <div class="f-label">归到哪一天</div>
      <input v-model="fDate" type="date" class="input" />
      <div v-if="dateLabel" class="date-hint">归到 {{ dateLabel }}</div>
    </div>

    <div class="mk-save-bar">
      <button
        class="btn btn-tomato btn-block"
        :disabled="blocked"
        :aria-busy="blocked"
        @click="save"
      >
        <NotebookPen :size="18" />{{
          processing ? '正在处理图片…' : saving ? '保存中…' : editingId ? '保存修改' : '收录错题'
        }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.draft-box,
.draft-choice {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 6px;
}
.draft-box {
  font-size: 13px;
  padding: 6px 14px;
  background: var(--card, white);
  border: 1px solid var(--line);
  border-radius: 12px;
  margin-bottom: 10px;
}
.draft-choice {
  width: 100%;
}
.draft-box button {
  font: inherit;
  font-weight: 600;
  background: none;
  border: none;
  cursor: pointer;
  color: var(--primary);
  padding: 10px 0;
}
.draft-box .draft-discard {
  color: var(--tomato);
}

.back-btn {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  border: 1px solid var(--line);
  background: #fff;
  color: var(--ink);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
}
.f-label {
  font-size: 14px;
  font-weight: 700;
  margin: 12px 0 8px;
}
.date-hint {
  font-size: 13px;
  color: var(--primary);
  margin-top: 6px;
}
.pill-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.f-label:first-child {
  margin-top: 0;
}
.tag-box {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  border: 1.5px solid var(--line);
  border-radius: 12px;
  padding: 9px;
}
.tag {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  font-size: 14px;
  font-weight: 600;
  padding: 4px 6px 4px 10px;
  border-radius: 999px;
  background: #f1eefd;
  color: var(--purple);
}
.tag button {
  border: none;
  background: none;
  color: var(--purple);
  cursor: pointer;
  display: flex;
  align-items: center;
}
.tag-input {
  flex: 1;
  min-width: 90px;
  border: none;
  outline: none;
  font-size: 14px;
  font-family: inherit;
  padding: 4px;
}
.pill-row.quick {
  margin-top: 10px;
}
.pill.used {
  opacity: 0.45;
}
.big-input {
  width: 100%;
  border: 1.5px solid var(--line);
  border-radius: 12px;
  padding: 11px 14px;
  font-size: 14px;
  font-family: inherit;
  resize: none;
  outline: none;
  background: #f8fafc;
}
.big-input:focus {
  border-color: var(--primary);
}
.page {
  max-width: 760px;
  margin: 0 auto;
  padding-bottom: 88px;
}
.advanced {
  margin-top: 14px;
  border-top: 1px dashed var(--line);
  padding-top: 10px;
}
.advanced summary {
  font-size: 13px;
  font-weight: 700;
  color: var(--sub);
  cursor: pointer;
}
.advanced[open] summary {
  margin-bottom: 4px;
}
.mk-save-bar {
  position: sticky;
  bottom: 10px;
  z-index: 2;
  padding-top: 8px;
  background: linear-gradient(180deg, rgba(247, 248, 250, 0), var(--bg, #f7f8fa) 32%);
}
.mk-save-bar .btn-tomato {
  background: var(--primary-grad);
  box-shadow: 0 8px 20px rgba(79, 70, 229, 0.24);
}
@media (min-width: 960px) {
  .nav {
    max-width: 760px;
    margin: 0 auto;
    padding-left: 0;
    padding-right: 0;
    padding-top: 28px;
  }
  .mk-save-bar {
    background: transparent;
  }
}
@media (max-width: 600px) {
  .page {
    max-width: none;
    padding-bottom: calc(128px + env(safe-area-inset-bottom));
  }
  /* 全局 .app-main.no-tab .page（34px）会以更高特异度压过上面这条
     128px 规则；但本页底部是 fixed 保存栏，且祖先 .workspace-section
     带 transform，保存栏锚定在内容底部而非视口，34px 不够让开它——
     新加的日期提示（约 27px）正好被盖住。这里用同等祖先限定把
     128px 顶回来，只作用于本页。 */
  .app-main.no-tab .page {
    padding-bottom: calc(128px + env(safe-area-inset-bottom));
  }
  .mk-save-bar {
    position: fixed;
    left: 0;
    right: 0;
    bottom: 0;
    padding: 10px 16px calc(10px + env(safe-area-inset-bottom));
    background: linear-gradient(180deg, rgba(247, 248, 250, 0), rgba(247, 248, 250, 0.94) 34%);
    backdrop-filter: blur(8px);
    -webkit-backdrop-filter: blur(8px);
  }
  .mk-save-bar .btn {
    max-width: 760px;
    margin: 0 auto;
    min-height: 46px;
    box-shadow: 0 12px 26px rgba(79, 70, 229, 0.24);
  }
}
</style>
