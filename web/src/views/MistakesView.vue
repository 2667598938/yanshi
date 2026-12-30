<script setup>
import { ref, computed, onBeforeUnmount, shallowRef, watch } from 'vue'
import { useRouter } from 'vue-router'
import {
  ChevronLeft,
  Plus,
  Check,
  Trash2,
  Pencil,
  Brain,
  AlarmClock,
  RefreshCw,
  BookOpenCheck,
} from 'lucide-vue-next'
import BlobImage from '../components/BlobImage.vue'
import SubjectIcon from '../components/SubjectIcon.vue'
import { useClockStore } from '../stores/clock'
import { useAuthStore } from '../stores/auth'
import { reviewStage, useMistakesStore } from '../stores/mistakes'
import { useSubjectsStore } from '../stores/subjects'
import { REASON_MAP, REVIEW_INTERVALS, intervalLabel } from '../data/subjects'
import { studyTimeLabel } from '../utils/date'
import { useToast } from '../composables/useToast'
import { useAiDraftTransfer } from '../composables/useAiDraftTransfer'
import { activeAccountId, localAccountScope } from '../db'

const router = useRouter()
const auth = useAuthStore()
const mistakes = useMistakesStore()
const clock = useClockStore()
const subjects = useSubjectsStore()
const { toast } = useToast()

const filterSub = ref('')
const detail = ref(null)
const detailStage = computed(() => (detail.value ? reviewStage(detail.value) : 0))
const showAnswer = ref(false)
const reviewBusy = ref(false)
const deleteBusy = ref(false)
const { transferring: aiBusy, transfer } = useAiDraftTransfer()
const aiImageChoice = ref(null)
const selectedAiImages = ref([])
const search = ref('')
const reviewStatusFilter = ref('all')

const reasonFilter = ref('')
const reasonOptions = computed(() => {
  const values = new Set(mistakes.sorted.map((row) => row.reason).filter(Boolean))
  // An archived custom label may exist only in the history of a saved mistake.
  if (reasonFilter.value) values.add(reasonFilter.value)
  return Array.from(values, (value) => ({ value, label: REASON_MAP[value]?.name || value }))
})

const subset = computed(() => {
  const q = search.value.trim().toLowerCase()
  return mistakes.sorted.filter((row) => {
    if (filterSub.value && row.subjectId !== filterSub.value) return false
    if (reasonFilter.value && row.reason !== reasonFilter.value) return false
    if (!q) return true
    return [row.content, row.chapter, row.idea, row.analysis, ...(row.tags || [])]
      .join(' ')
      .toLowerCase()
      .includes(q)
  })
})
const dueIds = computed(() => new Set(mistakes.dueReview.map((row) => row.id)))
const laterIds = computed(() => new Set(mistakes.laterToday.map((row) => row.id)))
const byDue = (a, b) => a.nextReviewAt - b.nextReviewAt
const dueList = computed(() => subset.value.filter((row) => dueIds.value.has(row.id)).sort(byDue))
const laterList = computed(() =>
  subset.value.filter((row) => laterIds.value.has(row.id)).sort(byDue),
)
const list = computed(() => {
  switch (reviewStatusFilter.value) {
    case 'due':
      return dueList.value
    case 'later':
      return laterList.value
    case 'completed':
      return subset.value.filter((row) => row.mastered)
    case 'open':
      return subset.value.filter((row) => !row.mastered)
    default:
      return subset.value
  }
})
function clearFilters() {
  reviewStatusFilter.value = 'all'
  reasonFilter.value = filterSub.value = search.value = ''
}

// Capture a new scope even when the same account logs in again. A late
// completion must not navigate, close a new detail or reset its busy state.
function bookSession() {
  if (auth.activatingAccount || (auth.user && auth.user.id !== activeAccountId())) return null
  return localAccountScope()
}
const session = shallowRef(bookSession())
function current(s) {
  return !!s && session.value === s && s.isCurrent()
}
function resetBook() {
  session.value = auth.user ? bookSession() : null
  detail.value = aiImageChoice.value = null
  selectedAiImages.value = []
  showAnswer.value = reviewBusy.value = deleteBusy.value = false
  clearFilters()
}
watch(
  [() => auth.user?.id, () => auth.sessionGeneration, () => auth.activatingAccount],
  resetBook,
  {
    flush: 'sync',
  },
)
onBeforeUnmount(() => {
  session.value = null
})

function subjOf(id) {
  return subjects.byId[id] || subjects.byId.other
}
function isDue(m) {
  return !m.mastered && dueIds.value.has(m.id)
}
function dueLabel(ms) {
  return studyTimeLabel(ms, { withDate: true })
}
function scheduleLabel(m) {
  if (isDue(m)) return '现在该复习'
  const when = dueLabel(m.nextReviewAt)
  if (!when) return '尚无排期'
  const remaining = Math.ceil((m.nextReviewAt - clock.now) / 60000)
  return remaining > 0 && remaining < 60 ? `${remaining} 分钟后复习` : `${when} 复习`
}

async function askAi() {
  if (!detail.value || aiBusy.value || !current(session.value)) return
  const m = detail.value
  const images = [...(m.images || []), ...(m.answerImages || [])]
  if (images.length > 4) {
    aiImageChoice.value = { mistake: m, images }
    selectedAiImages.value = [0, 1, 2, 3]
    return
  }
  await sendAiDraft(m, images)
}
async function confirmAiImages() {
  const choice = aiImageChoice.value
  if (!choice || selectedAiImages.value.length > 4) return
  await sendAiDraft(
    choice.mistake,
    selectedAiImages.value.map((i) => choice.images[i]),
  )
}
async function sendAiDraft(m, images) {
  const s = session.value
  if (!current(s) || aiBusy.value || detail.value !== m) return
  const content = `请讲解这道错题的考点、解题思路和易错点。\n题目：${m.content || ''}\n我的思路：${m.idea || ''}\n已有解析：${m.analysis || ''}`
  const saved = await transfer(s, { content: content.slice(0, 4000), images })
  if (!saved || !current(s) || detail.value !== m) return
  detail.value = null
  aiImageChoice.value = null
  router.push('/ai')
}

function open(m) {
  if (!current(session.value) || !mistakes.list.includes(m)) return
  detail.value = m
  showAnswer.value = false
}
async function rate(remembered) {
  const s = session.value
  const m = detail.value
  if (!current(s) || !m || reviewBusy.value || deleteBusy.value || !isDue(m)) return
  const stage = reviewStage(m)
  reviewBusy.value = true
  try {
    const result = await mistakes.review(m.id, remembered, m)
    if (!current(s) || detail.value !== m) return
    if (result?.conflict) return toast('这道题有同步冲突，请先处理后再确认复习。')
    detail.value = mistakes.list.find((x) => x.id === m.id) || null
    if (!detail.value) return toast('这道题已被删除')
    if (!result?.advanced) return toast('本轮已变更或尚未到期，请核对最新排期。')
    if (detail.value.mastered) return toast('复习周期已完成')
    const next = intervalLabel(REVIEW_INTERVALS[detail.value.stage])
    toast(!remembered && stage > 0 ? `已回退一个节点，${next}后再复习` : `${next}后再复习，加油`)
  } catch (e) {
    if (current(s) && detail.value === m) toast(e.message || '复习记录未保存')
  } finally {
    if (current(s)) reviewBusy.value = false
  }
}
async function remove() {
  const s = session.value
  if (!current(s) || !detail.value || deleteBusy.value || reviewBusy.value) return
  const shown = detail.value
  deleteBusy.value = true
  try {
    const status = await mistakes.remove(shown.id, shown)
    if (!current(s) || detail.value !== shown) return
    if (status === 'conflict') return toast('这道题有同步冲突，请先处理后再删除。')
    if (status === 'changed') {
      detail.value = mistakes.list.find((row) => row.id === shown.id) || null
      showAnswer.value = false
      return toast('错题已变更，请核对最新内容和复习进度后再删除。')
    }
    detail.value = null
    toast(status === 'missing' ? '这道题已被删除' : '已删除')
  } catch {
    if (current(s) && detail.value === shown) toast('错题删除失败，请重试')
  } finally {
    if (current(s)) deleteBusy.value = false
  }
}
function editDetail() {
  if (!current(session.value) || !detail.value) return
  router.push({ path: '/mistake/edit', query: { id: detail.value.id } })
  detail.value = null
}
</script>

<template>
  <div class="nav">
    <button class="back-btn" @click="router.back()"><ChevronLeft :size="20" /></button>
    <div>
      <div class="nav-title">错题本</div>
      <div class="nav-sub">复习安排按北京时间显示</div>
    </div>
  </div>

  <div v-if="session" class="mistake-workspace unbound-r2">
    <div class="page">
      <!-- 待复习提醒 -->
      <div class="due-card" :class="{ hot: dueList.length }">
        <div class="due-ic"><AlarmClock :size="22" /></div>
        <div class="due-txt">
          <div class="due-num tnum">{{ dueList.length }} 道待复习</div>
          <div v-if="laterList.length" class="due-cap">
            今天稍后 {{ laterList.length }} 道，下一次
            {{ studyTimeLabel(laterList[0].nextReviewAt) }}
          </div>
          <div v-else class="due-cap">
            {{ dueList.length ? '已到期，含之前尚未复习的题目' : '当前范围今天暂无复习安排' }}
          </div>
        </div>
      </div>

      <!-- 科目筛选 -->
      <div class="filter-row">
        <button class="fpill" :class="{ on: !filterSub }" @click="filterSub = ''">全部</button>
        <button
          v-for="s in subjects.active"
          :key="s.id"
          class="fpill"
          :class="{ on: filterSub === s.id }"
          :style="filterSub === s.id ? { background: s.color } : {}"
          @click="filterSub = filterSub === s.id ? '' : s.id"
        >
          <SubjectIcon :name="s.icon" :size="13" />{{ s.name }}
        </button>
      </div>

      <!-- 错题列表 -->
      <input
        v-model="search"
        class="input"
        placeholder="搜索题目、章节、思路或标签"
        aria-label="搜索错题"
      />
      <div class="review-filters mt8">
        <select v-model="reviewStatusFilter" class="select" aria-label="复习状态">
          <option value="all">全部复习状态</option>
          <option value="due">现在待复习（{{ dueList.length }}）</option>
          <option value="later">今天稍后（{{ laterList.length }}）</option>
          <option value="open">仍需复习</option>
          <option value="completed">复习周期已完成</option>
        </select>
        <select v-model="reasonFilter" class="select" aria-label="错误原因">
          <option value="">全部错因</option>
          <option v-for="reason in reasonOptions" :key="reason.value" :value="reason.value">
            {{ reason.label }}
          </option>
        </select>
      </div>
      <div v-if="!list.length" class="empty-card">
        <Brain :size="30" />
        <div>
          {{
            mistakes.sorted.length ? '没有符合当前筛选的错题' : '还没有错题，专注结束后可一键收录'
          }}
        </div>
        <button
          v-if="mistakes.sorted.length"
          type="button"
          class="btn btn-outline btn-sm ub-clear-filter"
          @click="clearFilters"
        >
          清除筛选
        </button>
      </div>

      <div class="mk-list">
        <div
          v-for="m in list"
          :key="m.id"
          class="mk-card"
          :class="{ mastered: m.mastered }"
          role="button"
          tabindex="0"
          :aria-label="`复习错题：${m.content || m.chapter || '图片错题'}`"
          @keydown.enter.self.prevent="open(m)"
          @keydown.space.self.prevent="open(m)"
          @click="open(m)"
        >
          <div v-if="m.images?.length" class="mk-thumb">
            <BlobImage
              :blob="typeof m.images[0] === 'string' ? null : m.images[0]"
              :src="typeof m.images[0] === 'string' ? m.images[0] : ''"
            />
          </div>
          <div class="mk-body">
            <div class="mk-line1">
              <span class="mk-subj" :style="{ color: subjOf(m.subjectId)?.color }">
                <SubjectIcon :name="subjOf(m.subjectId)?.icon" :size="12" />
                {{ subjOf(m.subjectId)?.name }}
              </span>
              <span v-if="m.chapter" class="mk-chap">{{ m.chapter }}</span>
              <span v-if="isDue(m)" class="mk-due">复习</span>
              <span v-else-if="m.mastered" class="mk-ok">
                <BookOpenCheck :size="12" />复习周期已完成
              </span>
              <span v-else class="mk-next">{{ dueLabel(m.nextReviewAt) }}</span>
            </div>
            <div v-if="m.content" class="mk-content">{{ m.content }}</div>
            <div class="mk-line2">
              <span class="mk-reason">{{ REASON_MAP[m.reason]?.name || m.reason }}</span>
              <span v-for="t in (m.tags || []).slice(0, 3)" :key="t" class="mk-tag">{{ t }}</span>
            </div>
          </div>
        </div>
      </div>

      <button class="fab-add" aria-label="记一道错题" @click="router.push('/mistake/edit')">
        <Plus :size="19" /><span>记错题</span>
      </button>
    </div>

    <!-- 详情 -->
    <div v-if="detail" class="mask mistake-detail-mask" @click.self="detail = null">
      <div class="sheet">
        <div class="detail-head">
          <span class="mk-subj" :style="{ color: subjOf(detail.subjectId)?.color }">
            <SubjectIcon :name="subjOf(detail.subjectId)?.icon" :size="14" />
            {{ subjOf(detail.subjectId)?.name }}
          </span>
          <span v-if="detail.chapter" class="dk-chap">{{ detail.chapter }}</span>
          <button class="x-btn" aria-label="关闭错题详情" @click="detail = null">
            <ChevronLeft :size="20" />
          </button>
        </div>

        <div class="stage-row">
          <span v-if="detail.mastered" class="master-badge">
            <Check :size="13" />复习周期已完成
          </span>
          <template v-else>
            <span class="stage-text"
              >第 {{ detailStage + 1 }} / {{ REVIEW_INTERVALS.length }} 轮复习</span
            >
            <span class="stage-next">{{ scheduleLabel(detail) }}</span>
          </template>
        </div>
        <div
          class="stage-track"
          role="progressbar"
          aria-label="错题复习周期"
          aria-valuemin="0"
          :aria-valuemax="REVIEW_INTERVALS.length"
          :aria-valuenow="
            detail.mastered
              ? REVIEW_INTERVALS.length
              : Math.max(0, Math.min(REVIEW_INTERVALS.length, detailStage))
          "
        >
          <div
            v-for="n in REVIEW_INTERVALS.length"
            :key="n"
            class="stage-seg"
            :class="{ on: detail.mastered || n - 1 < detailStage }"
          ></div>
        </div>

        <div class="reason-line">
          {{ REASON_MAP[detail.reason]?.name || detail.reason }}
          <span v-for="t in detail.tags" :key="t" class="dk-tag">{{ t }}</span>
        </div>

        <div v-if="detail.content" class="dk-content">{{ detail.content }}</div>
        <button
          class="btn btn-outline btn-block mt8"
          :aria-expanded="showAnswer"
          @click="showAnswer = !showAnswer"
        >
          {{ showAnswer ? '收起思路与解析' : '先独立尝试，再查看思路与解析' }}
        </button>
        <div v-if="showAnswer && detail.idea" class="dk-block">
          <div class="dk-label">主要思路</div>
          <div class="dk-text">{{ detail.idea }}</div>
        </div>
        <div v-if="showAnswer && detail.analysis" class="dk-block">
          <div class="dk-label">答案解析</div>
          <div class="dk-text">{{ detail.analysis }}</div>
        </div>

        <div v-if="detail.images?.length" class="dk-imgs">
          <BlobImage
            v-for="(b, i) in detail.images"
            :key="`q${i}`"
            :blob="typeof b === 'string' ? null : b"
            :src="typeof b === 'string' ? b : ''"
            class="dk-img"
          />
        </div>
        <div v-if="showAnswer && detail.answerImages?.length" class="dk-imgs">
          <BlobImage
            v-for="(b, i) in detail.answerImages"
            :key="`a${i}`"
            :blob="typeof b === 'string' ? null : b"
            :src="typeof b === 'string' ? b : ''"
            class="dk-img"
          />
        </div>

        <div v-if="!detail.mastered" class="review-actions">
          <p v-if="!isDue(detail)">未到下一轮复习时间，可随时自由练习，不推进排期节点。</p>
          <button
            class="btn btn-primary btn-block"
            :disabled="reviewBusy || deleteBusy || !isDue(detail)"
            @click="rate(true)"
          >
            <Check :size="18" />
            <span v-if="detailStage + 1 >= REVIEW_INTERVALS.length">记住了，完成本轮复习</span>
            <span v-else>记住了，{{ intervalLabel(REVIEW_INTERVALS[detailStage + 1]) }}后复习</span>
          </button>
          <button
            class="btn btn-ghost btn-block mt8"
            :disabled="reviewBusy || deleteBusy || !isDue(detail)"
            @click="rate(false)"
          >
            <RefreshCw :size="16" />还没记住，{{
              detailStage > 0 ? '回退上一个节点' : '5 分钟后再试'
            }}
          </button>
        </div>

        <button class="btn btn-outline btn-block mt8" :disabled="aiBusy" @click="askAi">
          让 AI 讲讲这道题
        </button>
        <div class="row-actions">
          <button class="ra-btn" @click="editDetail"><Pencil :size="15" />编辑</button>
          <button class="ra-btn danger" :disabled="deleteBusy || reviewBusy" @click="remove">
            <Trash2 :size="15" />删除
          </button>
        </div>
      </div>
    </div>
    <aside v-if="!detail" class="workspace-placeholder">
      <BookOpenCheck :size="32" />
      <h3>选择一道错题，开始复习</h3>
      <p>在左侧选择题目，在这里查看题图、思路与解析。</p>
    </aside>
  </div>
  <div v-if="aiImageChoice" class="mask" @click.self="aiImageChoice = null">
    <div class="sheet ai-image-picker">
      <h3>选择要发给 AI 的图片</h3>
      <p>
        这道题共有
        {{ aiImageChoice.images.length }}
        张题图/解析图，单次最多发送4张。请选好关键图片；也可全部取消，仅发送文字。
      </p>
      <label v-for="(img, i) in aiImageChoice.images" :key="i">
        <input
          v-model="selectedAiImages"
          type="checkbox"
          :value="i"
          :disabled="!selectedAiImages.includes(i) && selectedAiImages.length >= 4"
        />
        {{ i < (aiImageChoice.mistake.images?.length || 0) ? '题目图' : '解析图' }} {{ i + 1 }}
        <BlobImage
          :blob="typeof img === 'string' ? null : img"
          :src="typeof img === 'string' ? img : ''"
        />
      </label>
      <button class="btn btn-primary" :disabled="aiBusy" @click="confirmAiImages">
        携带选中图片去 AI
      </button>
      <button class="btn btn-outline" @click="aiImageChoice = null">取消</button>
    </div>
  </div>
</template>

<style scoped>
.ai-image-picker {
  overflow: auto;
  max-height: 80dvh;
}
.ai-image-picker label {
  display: block;
  margin: 8px 0;
  font-size: 14px;
}
.ai-image-picker :deep(img) {
  display: block;
  max-width: 100%;
  max-height: 140px;
  object-fit: contain;
}
.ai-image-picker p {
  font-size: 14px;
  line-height: 1.7;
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
.due-card {
  display: flex;
  align-items: center;
  gap: 13px;
  background: #fff;
  border-radius: 18px;
  padding: 16px 18px;
  box-shadow: var(--shadow-soft);
}
.due-card.hot {
  background: linear-gradient(135deg, #fff7ed, #ffe9d6);
}
.due-ic {
  width: 44px;
  height: 44px;
  border-radius: 13px;
  background: rgba(240, 168, 48, 0.18);
  color: var(--accent-deep);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.due-num {
  font-size: 16px;
  font-weight: 800;
}
.due-cap {
  font-size: 14px;
  color: var(--sub);
  margin-top: 2px;
}
.review-filters {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}
.review-filters select {
  min-width: 0;
  width: 100%;
  text-overflow: ellipsis;
}
@media (max-width: 380px) {
  .review-filters {
    grid-template-columns: minmax(0, 1fr);
  }
}
.filter-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 14px 2px 4px;
}
.fpill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border: 1.5px solid var(--line);
  background: #fff;
  color: var(--sub);
  font-size: 14px;
  font-weight: 600;
  padding: 7px 13px;
  border-radius: 999px;
  white-space: nowrap;
  cursor: pointer;
}
.fpill.on {
  color: #fff;
  border-color: transparent;
  background: var(--primary);
}
.empty-card {
  margin-top: 24px;
  text-align: center;
  color: var(--faint);
  font-size: 14px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}
.mk-list {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
  /* 浮动“记错题”按钮（.fab-add，高 50px）固定在视口右下角，
     手机端底边在底栏上方 18px、桌面端底边 24px，顶边分别在
     视口底 136px / 74px 处；页面底部留白（手机 94px / 桌面 36px）
     只够让开底栏，不够让开按钮，最后一条卡片滑到底时底部
     约 40px 会被盖住。这里给列表容器补足留白（按钮高 + 间距，
     再加安全区），让最后一条卡片能完全滑到按钮上方；按钮
     本身的位置与样式不动。 */
  padding-bottom: calc(96px + env(safe-area-inset-bottom));
}
.mk-card {
  display: flex;
  gap: 12px;
  background: #fff;
  border-radius: 16px;
  padding: 12px;
  box-shadow: var(--shadow-soft);
  cursor: pointer;
}
.mk-card.mastered {
  opacity: 0.62;
}
.mk-thumb {
  width: 64px;
  height: 64px;
  border-radius: 12px;
  overflow: hidden;
  flex-shrink: 0;
  background: #f1f5f9;
}
.mk-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}
.mk-body {
  flex: 1;
  min-width: 0;
}
.mk-line1 {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.mk-subj {
  font-size: 14px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.mk-chap {
  font-size: 14px;
  color: var(--sub);
}
.mk-due {
  margin-left: auto;
  font-size: 12px;
  font-weight: 700;
  color: #fff;
  background: var(--tomato);
  padding: 2px 8px;
  border-radius: 999px;
}
.mk-ok {
  margin-left: auto;
  font-size: 12px;
  font-weight: 700;
  color: var(--green);
  display: inline-flex;
  align-items: center;
  gap: 3px;
}
.mk-next {
  margin-left: auto;
  font-size: 12px;
  color: var(--faint);
}
.mk-content {
  font-size: 14px;
  color: var(--sub);
  margin-top: 5px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.mk-line2 {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-top: 6px;
  flex-wrap: wrap;
}
.mk-reason {
  font-size: 12px;
  color: var(--tomato-deep);
  background: #fdecec;
  padding: 2px 8px;
  border-radius: 999px;
}
.mk-tag {
  font-size: 12px;
  color: var(--purple);
  background: #f1eefd;
  padding: 2px 8px;
  border-radius: 999px;
}
.fab-add {
  position: fixed;
  right: max(20px, calc(50% - 260px + 20px));
  bottom: calc(20px + env(safe-area-inset-bottom));
  height: 50px;
  min-width: 112px;
  padding: 0 18px;
  border-radius: 999px;
  border: none;
  background: var(--primary-grad);
  color: #fff;
  box-shadow: 0 12px 24px rgba(79, 70, 229, 0.34);
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  font-size: 14px;
  font-weight: 700;
  cursor: pointer;
  z-index: 30;
}
@media (max-width: 520px) {
  .fab-add {
    right: 20px;
  }
}
@media (min-width: 960px) {
  .fab-add {
    right: 28px;
    bottom: 24px;
  }
}

/* 详情弹层 */
.mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.45);
  display: flex;
  align-items: flex-end;
  justify-content: center;
  z-index: 150;
}
.sheet {
  width: 100%;
  max-width: 520px;
  background: #fff;
  border-radius: 22px 22px 0 0;
  padding: 20px 18px calc(22px + env(safe-area-inset-bottom));
  max-height: 88vh;
  overflow-y: auto;
}
.detail-head {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.dk-chap {
  font-size: 14px;
  font-weight: 600;
}
.x-btn {
  margin-left: auto;
  border: none;
  background: #f1f5f9;
  width: 32px;
  height: 32px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
}
.stage-row {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 14px;
  font-size: 14px;
  font-weight: 600;
}
.stage-next {
  margin-left: auto;
  color: var(--tomato-deep);
  font-size: 14px;
}
.master-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--green);
  font-weight: 700;
}
.stage-track {
  display: flex;
  gap: 5px;
  margin: 10px 0 4px;
}
.stage-seg {
  flex: 1;
  height: 6px;
  border-radius: 3px;
  background: var(--line);
}
.stage-seg.on {
  background: var(--green);
}
.reason-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 14px;
  font-size: 14px;
  font-weight: 700;
  color: var(--tomato-deep);
}
.dk-tag {
  font-size: 12px;
  font-weight: 600;
  color: var(--purple);
  background: #f1eefd;
  padding: 2px 8px;
  border-radius: 999px;
}
.dk-content {
  margin-top: 12px;
  font-size: 14px;
  color: var(--ink);
  line-height: 1.65;
  background: #f8fafc;
  border-radius: 12px;
  padding: 12px 14px;
}
.dk-block {
  margin-top: 12px;
  background: #f8fafc;
  border-radius: 12px;
  padding: 12px 14px;
}
.dk-label {
  font-size: 12px;
  color: var(--faint);
  margin-bottom: 4px;
}
.dk-text {
  font-size: 14px;
  color: var(--ink);
  line-height: 1.65;
  white-space: pre-wrap;
}
.dk-imgs {
  margin-top: 12px;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.dk-img {
  width: 100%;
  border-radius: 12px;
  border: 1px solid var(--line);
}
.review-actions {
  margin-top: 18px;
}
.row-actions {
  display: flex;
  gap: 10px;
  margin-top: 12px;
}
.ra-btn {
  flex: 1;
  border: 1px solid var(--line);
  background: #fff;
  border-radius: 12px;
  padding: 11px;
  font-size: 14px;
  font-weight: 600;
  color: var(--sub);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  cursor: pointer;
}
.ra-btn.danger {
  color: var(--red);
  border-color: #f3d1d1;
}
</style>

<style scoped>
/* Unbound R2: local presentation only; existing data/store contracts remain authoritative. */
@keyframes ub-r2-rise {
  from {
    opacity: 0;
    transform: translateY(5px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
@keyframes ub-r2-grow-x {
  from {
    transform: scaleX(0);
  }
  to {
    transform: scaleX(1);
  }
}
@keyframes ub-r2-grow-y {
  from {
    transform: scaleY(0);
  }
  to {
    transform: scaleY(1);
  }
}
@media (prefers-reduced-motion: reduce) {
  .unbound-r2 :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
.unbound-r2 {
  --ub-panel: var(--card, #fff);
  --ub-stroke: var(--line, #e2e8f0);
  --ub-blue: var(--primary, #2866d2);
  --ub-muted: var(--sub, #64748b);
  min-width: 0;
}
.unbound-r2 :is(button, a, input, select, textarea, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-blue);
  outline-offset: 3px;
}
.unbound-r2 .glass-card {
  background: var(--ub-panel);
  border: 1px solid var(--ub-stroke);
  border-radius: 18px;
  box-shadow: 0 4px 20px #243a5e08;
  backdrop-filter: none;
}
.unbound-r2 .page-head h1 {
  color: var(--ink);
  font-size: clamp(24px, 3vw, 32px);
  letter-spacing: -0.035em;
  font-weight: 650;
}
.unbound-r2 .page-head .sub {
  color: var(--ub-muted);
  line-height: 1.65;
}
.unbound-r2 .glass-card h2 {
  color: var(--ink);
  font-weight: 650;
}
.unbound-r2 .summary-row {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(132px, 1fr));
  gap: 10px;
}
.unbound-r2 .summary-item {
  min-width: 0;
  padding: 14px;
  border: 1px solid var(--ub-stroke);
  border-radius: 12px;
}
.unbound-r2 .summary-item strong {
  font-size: clamp(18px, 2.5vw, 26px);
  color: var(--ink);
  font-variant-numeric: tabular-nums;
  overflow-wrap: anywhere;
}
.unbound-r2 .summary-label,
.unbound-r2 .hint {
  color: var(--ub-muted);
}
.unbound-r2 .field :is(input, select, textarea),
.unbound-r2 .list-head select {
  background: var(--ub-panel);
  color: var(--ink);
  border-color: var(--ub-stroke);
  min-height: 44px;
}
.unbound-r2 :is(.btn-primary, .btn-ghost, .btn-danger) {
  min-height: 40px;
}
.unbound-r2 .btn-primary {
  background: var(--ub-blue);
}
.unbound-r2 .empty {
  padding: 30px 12px;
  color: var(--ub-muted);
}
@media (max-width: 520px) {
  .unbound-r2 .summary-row {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .unbound-r2 .summary-item {
    padding: 11px;
  }
  .unbound-r2 .glass-card {
    padding: 14px;
  }
  .unbound-r2 .field :is(input, textarea, select) {
    font-size: 16px;
  }
}
.unbound-r2 .due-card {
  border: 1px solid var(--ub-stroke);
  background: var(--ub-panel);
  box-shadow: 0 4px 18px #243a5e08;
}
.unbound-r2 .due-card.hot {
  background: var(--ub-panel);
  border-inline-start: 4px solid #d99a45;
}
.unbound-r2 .due-num {
  font-size: 22px;
  letter-spacing: -0.025em;
}
.unbound-r2 .filter-row {
  gap: 6px;
  padding-block: 14px;
}
.unbound-r2 .fpill {
  min-height: 38px;
}
.unbound-r2 .mk-list {
  display: grid;
  gap: 10px;
}
.unbound-r2 .mk-card {
  border: 1px solid var(--ub-stroke);
  border-radius: 15px;
  background: var(--ub-panel);
  transition:
    border-color 0.2s,
    box-shadow 0.2s;
}
.unbound-r2 .mk-card.mastered {
  border-inline-start: 3px solid #269b82;
}
.unbound-r2 .mk-body {
  min-width: 0;
}
.unbound-r2 .mk-content {
  overflow-wrap: anywhere;
}
.unbound-r2 .stage-seg.on {
  background: #269b82;
  transform-origin: left;
  animation: ub-r2-grow-x 0.35s both;
}
.unbound-r2 .dk-block {
  border-inline-start: 3px solid var(--ub-blue);
  padding: 12px;
  border-radius: 9px;
  animation: ub-r2-rise 0.22s both;
}
@media (hover: hover) and (pointer: fine) {
  .unbound-r2 .mk-card:hover {
    border-color: var(--ub-blue);
    box-shadow: 0 5px 15px #245cb910;
  }
}
@media (max-width: 520px) {
  .unbound-r2 .mk-card {
    padding: 12px;
  }
  .unbound-r2 .filter-row {
    overflow-x: auto;
    flex-wrap: nowrap;
    scrollbar-width: thin;
  }
}
</style>

<style scoped>
.unbound-r2 .mk-card.mastered {
  opacity: 1;
}
.ub-clear-filter {
  margin-top: 10px;
  min-height: 40px;
}
</style>
