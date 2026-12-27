<script setup>
import { ref, onMounted, computed } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import { ChevronLeft, Check, X, NotebookPen } from 'lucide-vue-next'
import BlobImage from '../../../shared/ui/BlobImage.vue'
import MistakeImageCapture from '../components/MistakeImageCapture.vue'
import { useMistakesStore } from '../stores/mistakes'
import { useSubjectsStore } from '../stores/subjects'
import { loadTypes } from '../utils/errorTypeCache'
import { MISTAKE_REASONS, REVIEW_INTERVALS, intervalLabel } from '../data/subjects'
import { todayKey, mdWeekLabel } from '../../../shared/utils/date'
import { useToast } from '../../../shared/composables/useToast'

import { takePaperMistake } from '../utils/paperDraft'

const router = useRouter()
const route = useRoute()
const mistakes = useMistakesStore()
const subjects = useSubjectsStore()
const { toast } = useToast()

const QUICK_TAGS = ['数一', '408', '英语阅读', '政治', '竞赛', '真题', '高频']

const editingId = ref(null)
const isPrefilled = ref(false)
const subjectOptions = computed(() => {
  const active = subjects.active
  if (!isPrefilled.value || active.length) return active
  return [{ id: 'other', name: '其他／未分类', color: '#64748b' }]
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
const customReasons = ref([])
const cachedReasons = ref(false)
const saving = ref(false)
const committed = ref(false)

const reasonOptions = computed(() => {
  const rows = MISTAKE_REASONS.map((r) => ({ value: r.id, name: r.name }))
  for (const r of customReasons.value) rows.push({ value: r.name, name: r.name })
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

onMounted(async () => {
  try {
    const data = await loadTypes()
    cachedReasons.value = !!data.cached
    customReasons.value = data.custom || []
  } catch {
    customReasons.value = []
  }
})

onMounted(() => {
  const q = route.query
  if (q.id) {
    const m = mistakes.list.find((x) => x.id === q.id)
    if (m) {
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
    const paper = takePaperMistake(q.paper)
    if (paper) {
      isPrefilled.value = true
      const matched = subjects.active.filter(s => s.name === paper.subject)
      fSubject.value = matched.length === 1 ? matched[0].id : ''
      fChapter.value = paper.weak_point || ''
      fReason.value = paper.error_reason || 'other'
      tags.value = ['真题', String(paper.year) + '年', '第' + paper.attempt + '次']
      return
    }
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
    fSubject.value = isPrefilled.value
      ? matchedSubject?.id || ''
      : subjects.active[0]?.id || 'other'
    fDate.value = q.date || todayKey()
    sessionId.value = q.sessionId || null
    fContent.value = String(q.content || '').slice(0, 4000)
    fChapter.value = String(q.chapter || '').slice(0, 100)
    fIdea.value = String(q.idea || '').slice(0, 4000)
    fAnalysis.value = String(q.analysis || '').slice(0, 4000)
  }
})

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

function removeImg(i) {
  images.value.splice(i, 1)
}
function removeAnswerImg(i) {
  answerImages.value.splice(i, 1)
}

function applyExtraction(extraction) {
  fContent.value = extraction.content
  fReason.value = extraction.reason
}

async function returnToList() {
  try {
    if (!(await router.replace('/mistakes'))) return
  } catch {
    // Navigating does not participate in the completed IndexedDB transaction.
  }
  toast('已保存到本机，未能返回错题本。可重试返回，不用再次收录。')
}

async function save() {
  if (saving.value) return
  if (committed.value) {
    saving.value = true
    try {
      await returnToList()
    } finally {
      saving.value = false
    }
    return
  }
  // P2：纯文字记录，不再支持上传新图片；题干必填。
  if (!fContent.value.trim()) {
    toast('请先写下题干或笔记')
    return
  }
  if (isPrefilled.value && !subjectOptions.value.some((subject) => subject.id === fSubject.value)) {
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
      await mistakes.update(editingId.value, payload)
      toast('已更新错题')
    } else {
      payload.sessionId = sessionId.value
      await mistakes.add(payload)
      toast(`已收录，将在 ${intervalLabel(REVIEW_INTERVALS[0])}后提醒复习`)
    }
    // A saved form is no longer a draft. Back should return to the study activity.
    committed.value = true
    await returnToList()
  } catch (error) {
    console.error('错题保存失败', error)
    toast('保存失败，请重试；填写的内容仍保留在当前页')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <!-- 上传提示不替代本人和小组隐私鉴权 -->
  <div class="nav">
    <button aria-label="返回" class="back-btn" @click="router.back()"><ChevronLeft :size="20" /></button>
    <div>
      <div class="nav-title">{{ editingId ? '编辑错题' : '记一道错题' }}</div>
      <div class="nav-sub">文字记录 + 错因 + 标签，按艾宾浩斯提醒</div>
    </div>
  </div>

  <div v-if="committed" class="page">
    <p role="status">已保存到本机。</p>
    <button class="btn btn-tomato btn-block" :disabled="saving" @click="save">返回错题本</button>
  </div>
  <div v-else class="page">
    <p class="field-hint">
      错题以纯文字记录。AI 截图识别需启用支持图片的模型，此前已上传的图片仍可查看。<router-link
        to="/disclaimer"
        >查看免责声明</router-link
      >；隐私模式可停止小组查看。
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

      <p v-if="isPrefilled && !fSubject" class="field-hint">请先选择所属科目，再保存错题。</p>

      <div class="f-label">章节 / 知识点</div>
      <input
        v-model="fChapter"
        class="input"
        placeholder="如：极限与连续、进程调度"
        maxlength="30"
      />

      <div class="f-label">错误原因</div>
      <div class="pill-row">
        <small v-if="cachedReasons">当前使用上次同步的错因</small>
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

    <!-- 此前已上传的图片：只查看、可删除，不再提供上传入口 -->
    <div v-if="images.length" class="card">
      <div class="f-label">此前上传的题目图（仅查看）</div>
      <div class="img-grid">
        <div v-for="(b, i) in images" :key="i" class="img-cell">
          <BlobImage
            :blob="typeof b === 'string' ? null : b"
            :src="typeof b === 'string' ? b : ''"
          />
          <button class="img-del" @click="removeImg(i)"><X :size="14" /></button>
        </div>
      </div>
    </div>

    <div v-if="answerImages.length" class="card">
      <div class="f-label">此前上传的解析图（仅查看）</div>
      <div class="img-grid">
        <div v-for="(b, i) in answerImages" :key="i" class="img-cell">
          <BlobImage
            :blob="typeof b === 'string' ? null : b"
            :src="typeof b === 'string' ? b : ''"
          />
          <button class="img-del" @click="removeAnswerImg(i)"><X :size="14" /></button>
        </div>
      </div>
    </div>

    <div class="card mk-main-card">
      <MistakeImageCapture :replacing="!!fContent.trim()" @apply="applyExtraction" />
      <div class="f-label">题干摘要 / 笔记</div>
      <textarea
        v-model="fContent"
        class="big-input"
        rows="3"
        placeholder="题目、正确思路、自己卡在哪……"
      ></textarea>

      <details class="advanced" :open="!!(fIdea || fAnalysis)">
        <summary>补充思路与解析（可选）</summary>
        <div class="f-label">主要思路</div>
        <textarea
          v-model="fIdea"
          class="big-input"
          rows="2"
          placeholder="这道题的关键切入点、为什么这么做"
        ></textarea>

        <div class="f-label">答案解析</div>
        <textarea
          v-model="fAnalysis"
          class="big-input"
          rows="3"
          placeholder="标准答案或自己的解析，便于复习时对照"
        ></textarea>
      </details>

      <div class="f-label">归到哪一天</div>
      <input v-model="fDate" type="date" class="input" />
      <div v-if="dateLabel" class="date-hint">归到 {{ dateLabel }}</div>
    </div>

    <div class="mk-save-bar">
      <button class="btn btn-tomato btn-block" :disabled="saving" :aria-busy="saving" @click="save">
        <NotebookPen :size="18" />{{ saving ? '保存中…' : editingId ? '保存修改' : '收录错题' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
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
.img-grid {
  display: grid;
  grid-template-columns: repeat(3, 1fr);
  gap: 9px;
}
.img-cell {
  position: relative;
  aspect-ratio: 1;
  border-radius: 12px;
  overflow: hidden;
  background: #f1f5f9;
}
.img-cell img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.img-del {
  position: absolute;
  top: 4px;
  right: 4px;
  width: 22px;
  height: 22px;
  border-radius: 50%;
  border: none;
  background: rgba(15, 23, 42, 0.55);
  color: #fff;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.img-add {
  aspect-ratio: 1;
  border: 1.5px dashed var(--faint);
  border-radius: 12px;
  background: #f8fafc;
  color: var(--faint);
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 5px;
  font-size: 14px;
  cursor: pointer;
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
