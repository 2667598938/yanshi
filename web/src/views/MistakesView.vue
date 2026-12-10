<script setup>
import { ref, computed } from 'vue'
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
import { useMistakesStore } from '../stores/mistakes'
import { useSubjectsStore } from '../stores/subjects'
import { REASON_MAP, REVIEW_INTERVALS, intervalLabel } from '../data/subjects'
import { fmtShort } from '../utils/time'
import { useToast } from '../composables/useToast'
import { db } from '../db'

const router = useRouter()
const mistakes = useMistakesStore()
const subjects = useSubjectsStore()
const { toast } = useToast()

const filterSub = ref('')
const detail = ref(null)
const showAnswer = ref(false)
const reviewBusy = ref(false)
const deleteBusy = ref(false)
const aiImageChoice = ref(null)
const selectedAiImages = ref([])
const search = ref('')
const reviewStatusFilter = ref('all')

const dueList = computed(() => {
  const arr = mistakes.dueReview
  return filterSub.value ? arr.filter((x) => x.subjectId === filterSub.value) : arr
})
const list = computed(() => {
  let arr = mistakes.sorted
  if (filterSub.value) arr = arr.filter((x) => x.subjectId === filterSub.value)
  if (reviewStatusFilter.value !== 'all')
    arr = arr.filter((x) => (reviewStatusFilter.value === 'completed' ? x.mastered : !x.mastered))
  if (search.value.trim()) {
    const q = search.value.trim().toLowerCase()
    arr = arr.filter((x) =>
      [x.content, x.chapter, x.idea, x.analysis, ...(x.tags || [])]
        .join(' ')
        .toLowerCase()
        .includes(q),
    )
  }
  return arr
})

function subjOf(id) {
  return subjects.byId[id] || subjects.byId.other
}
function isDue(m) {
  return !m.mastered && m.nextReviewAt && dueList.value.some((x) => x.id === m.id)
}
function nextLabel(m) {
  if (m.mastered) return null
  const stage = Math.min(m.stage || 0, REVIEW_INTERVALS.length - 1)
  return intervalLabel(REVIEW_INTERVALS[stage])
}
function dueLabel(ms) {
  if (!ms) return ''
  return fmtShort(new Date(ms).toISOString())
}

async function askAi() {
  if (!detail.value) return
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
  try {
    await db.kv.put({
      key: 'ai:draft',
      value: {
        content:
          `请讲解这道错题的考点、解题思路和易错点。\n题目：${m.content || ''}\n我的思路：${m.idea || ''}\n已有解析：${m.analysis || ''}`.slice(
            0,
            4000,
          ),
        images,
      },
    })
    detail.value = null
    aiImageChoice.value = null
    router.push('/ai')
  } catch (e) {
    toast(e.message)
  }
}

function open(m) {
  detail.value = m
  showAnswer.value = false
}
async function remember() {
  if (!detail.value || reviewBusy.value) return
  const m = detail.value
  const willCompleteCycle = m.stage + 1 >= REVIEW_INTERVALS.length
  const next = willCompleteCycle ? null : intervalLabel(REVIEW_INTERVALS[m.stage + 1])
  reviewBusy.value = true
  let result
  try {
    result = await mistakes.review(m.id, true)
  } catch (e) {
    toast(e.message || '复习记录未保存')
    return
  } finally {
    reviewBusy.value = false
  }
  if (!result?.advanced) return toast('本轮已确认或尚未到期，可自由练习；下次到期再推进节点')
  detail.value = mistakes.list.find((x) => x.id === m.id) || null
  toast(willCompleteCycle ? '复习周期已完成' : `${next}后再复习，加油`)
}
async function forget() {
  if (!detail.value || reviewBusy.value) return
  const m = detail.value
  reviewBusy.value = true
  let result
  try {
    result = await mistakes.review(m.id, false)
  } catch (e) {
    toast(e.message || '复习记录未保存')
    return
  } finally {
    reviewBusy.value = false
  }
  if (!result?.advanced) return toast('本轮尚未到期，可先自由练习')
  detail.value = mistakes.list.find((x) => x.id === m.id) || null
  const next = detail.value ? nextLabel(detail.value) : null
  toast(next ? `已回退一个节点，${next}后再复习` : '已回退一个复习节点')
}
async function remove() {
  if (!detail.value || deleteBusy.value) return
  const id = detail.value.id
  deleteBusy.value = true
  try {
    await mistakes.remove(id)
    if (detail.value?.id === id) detail.value = null
    toast('已删除')
  } catch {
    toast('错题删除失败，请重试')
  } finally {
    deleteBusy.value = false
  }
}
function editDetail() {
  router.push({ path: '/mistake/edit', query: { id: detail.value.id } })
  detail.value = null
}
</script>

<template>
  <div class="ub-page ub-arrive mistakes-page">
  <div class="ub-page-head">
    <button class="ub-icon-btn" @click="router.back()"><ChevronLeft :size="20" /></button>
    <div>
      <div class="ub-title">错题本</div>
      <div class="ub-subtitle">错题不是失败，是下次上岸的台阶</div>
    </div>
  </div>

  <div class="mistake-workspace">
    <div class="page-main">
      <!-- 待复习提醒 -->
      <div class="due-card" :class="{ hot: dueList.length }">
        <div class="due-ic"><AlarmClock :size="22" /></div>
        <div class="due-txt">
          <div class="due-num ub-num">{{ dueList.length }} 道待复习</div>
          <div class="due-cap">
            {{ dueList.length ? '按艾宾浩斯节奏，今天该看这些' : '今天没有到期的复习，继续保持' }}
          </div>
        </div>
      </div>

      <!-- 科目筛选 -->
      <div class="filter-row">
        <button class="ub-pill" :class="{ 'is-active': !filterSub }" @click="filterSub = ''">全部</button>
        <button
          v-for="s in subjects.active"
          :key="s.id"
          class="ub-pill"
          :class="{ 'is-active': filterSub === s.id }"
          :style="filterSub === s.id ? { background: s.color } : {}"
          @click="filterSub = filterSub === s.id ? '' : s.id"
        >
          <SubjectIcon :name="s.icon" :size="13" />{{ s.name }}
        </button>
      </div>

      <!-- 错题列表 -->
      <input
        v-model="search"
        class="ub-input"
        placeholder="搜索题目、章节、思路或标签"
        aria-label="搜索错题"
      />
      <select v-model="reviewStatusFilter" class="ub-select mt8" aria-label="复习状态">
        <option value="all">全部复习状态</option>
        <option value="open">仍需复习</option>
        <option value="completed">复习周期已完成</option>
      </select>
      <div v-if="!list.length" class="empty-card">
        <Brain :size="30" />
        <div>{{ mistakes.sorted.length ? '没有符合当前筛选的错题' : '还没有错题，专注结束后可一键收录' }}</div>
        <button v-if="mistakes.sorted.length" type="button" class="ub-btn ub-btn--secondary ub-btn--sm clear-filter" @click="filterSub = ''; search = ''; reviewStatusFilter = 'all'">清除筛选</button>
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
              >第 {{ detail.stage + 1 }} / {{ REVIEW_INTERVALS.length }} 轮复习</span
            >
            <span class="stage-next">{{
              isDue(detail) ? '现在该复习' : `${nextLabel(detail)}后复习`
            }}</span>
          </template>
        </div>
        <div class="stage-track" role="progressbar" aria-label="错题复习周期" aria-valuemin="0" :aria-valuemax="REVIEW_INTERVALS.length" :aria-valuenow="detail.mastered ? REVIEW_INTERVALS.length : Math.max(0, Math.min(REVIEW_INTERVALS.length, detail.stage))">
          <div
            v-for="n in REVIEW_INTERVALS.length"
            :key="n"
            class="stage-seg"
            :class="{ on: detail.mastered || n - 1 < detail.stage }"
          ></div>
        </div>

        <div class="reason-line">
          {{ REASON_MAP[detail.reason]?.name || detail.reason }}
          <span v-for="t in detail.tags" :key="t" class="dk-tag">{{ t }}</span>
        </div>

        <div v-if="detail.content" class="dk-content">{{ detail.content }}</div>
        <button
          class="ub-btn ub-btn--secondary ub-btn--block mt8"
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
            class="ub-btn ub-btn--primary ub-btn--block"
            :disabled="reviewBusy || !isDue(detail)"
            @click="remember"
          >
            <Check :size="18" />
            <span v-if="detail.stage + 1 >= REVIEW_INTERVALS.length">记住了，完成本轮复习</span>
            <span v-else
              >记住了，{{ intervalLabel(REVIEW_INTERVALS[detail.stage + 1]) }}后复习</span
            >
          </button>
          <button
            class="ub-btn ub-btn--ghost ub-btn--block mt8"
            :disabled="reviewBusy || !isDue(detail)"
            @click="forget"
          >
            <RefreshCw :size="16" />还没记住，回退上一个节点
          </button>
        </div>

        <button class="ub-btn ub-btn--secondary ub-btn--block mt8" @click="askAi">让 AI 讲讲这道题</button>
        <div class="row-actions">
          <button class="ra-btn" @click="editDetail"><Pencil :size="15" />编辑</button>
          <button class="ra-btn danger" :disabled="deleteBusy" @click="remove">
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
      <button class="ub-btn ub-btn--primary" @click="confirmAiImages">携带选中图片去 AI</button>
      <button class="ub-btn ub-btn--secondary" @click="aiImageChoice = null">取消</button>
    </div>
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
.ub-icon-btn {
  width: 36px;
  height: 36px;
  border-radius: 10px;
  border: 1px solid var(--ub-border);
  background: var(--ub-surface);
  color: var(--ub-ink);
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
  background: var(--ub-surface);
  border-radius: 18px;
  padding: 16px 18px;
  box-shadow: var(--ub-shadow-card);
}
.due-card.hot {
  background: linear-gradient(135deg, var(--ub-warning-soft), var(--ub-warning-soft));
}
.due-ic {
  width: 44px;
  height: 44px;
  border-radius: 13px;
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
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
  color: var(--ub-sub);
  margin-top: 2px;
}
.filter-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  padding: 14px 2px 4px;
}
.ub-pill {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  border: 1.5px solid var(--ub-border);
  background: var(--ub-surface);
  color: var(--ub-sub);
  font-size: 14px;
  font-weight: 600;
  padding: 7px 13px;
  border-radius: 999px;
  white-space: nowrap;
  cursor: pointer;
}
.ub-pill.is-active {
  color: var(--ub-surface);
  border-color: transparent;
  background: var(--ub-blue);
}
.empty-card {
  margin-top: 24px;
  text-align: center;
  color: var(--ub-faint);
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
  background: var(--ub-surface);
  border-radius: 16px;
  padding: 12px;
  box-shadow: var(--ub-shadow-card);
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
  background: var(--ub-surface-soft);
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
  color: var(--ub-sub);
}
.mk-due {
  margin-left: auto;
  font-size: 12px;
  font-weight: 700;
  color: var(--ub-surface);
  background: var(--ub-danger);
  padding: 2px 8px;
  border-radius: 999px;
}
.mk-ok {
  margin-left: auto;
  font-size: 12px;
  font-weight: 700;
  color: var(--ub-success);
  display: inline-flex;
  align-items: center;
  gap: 3px;
}
.mk-next {
  margin-left: auto;
  font-size: 12px;
  color: var(--ub-faint);
}
.mk-content {
  font-size: 14px;
  color: var(--ub-sub);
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
  color: var(--ub-danger);
  background: var(--ub-danger-soft);
  padding: 2px 8px;
  border-radius: 999px;
}
.mk-tag {
  font-size: 12px;
  color: var(--ub-blue);
  background: var(--ub-surface-soft);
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
  background: linear-gradient(115deg, var(--ub-blue-deep), var(--ub-blue-bright));
  color: var(--ub-surface);
  box-shadow: 0 12px 24px var(--ub-blue);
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
  background: var(--ub-surface);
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
  background: var(--ub-surface-soft);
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
  color: var(--ub-danger);
  font-size: 14px;
}
.master-badge {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--ub-success);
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
  background: var(--ub-border);
}
.stage-seg.on {
  background: var(--ub-success);
}
.reason-line {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: 14px;
  font-size: 14px;
  font-weight: 700;
  color: var(--ub-danger);
}
.dk-tag {
  font-size: 12px;
  font-weight: 600;
  color: var(--ub-blue);
  background: var(--ub-surface-soft);
  padding: 2px 8px;
  border-radius: 999px;
}
.dk-content {
  margin-top: 12px;
  font-size: 14px;
  color: var(--ub-ink);
  line-height: 1.65;
  background: var(--ub-surface);
  border-radius: 12px;
  padding: 12px 14px;
}
.dk-block {
  margin-top: 12px;
  background: var(--ub-surface);
  border-radius: 12px;
  padding: 12px 14px;
}
.dk-label {
  font-size: 12px;
  color: var(--ub-faint);
  margin-bottom: 4px;
}
.dk-text {
  font-size: 14px;
  color: var(--ub-ink);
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
  border: 1px solid var(--ub-border);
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
  border: 1px solid var(--ub-border);
  background: var(--ub-surface);
  border-radius: 12px;
  padding: 11px;
  font-size: 14px;
  font-weight: 600;
  color: var(--ub-sub);
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  cursor: pointer;
}
.ra-btn.danger {
  color: var(--ub-danger);
  border-color: var(--ub-danger);
}</style>

<style scoped>
.clear-filter { margin-top:10px; min-height:40px; }
/* ===== Unbound 全站补齐（A 组学习类）：与批准页同一套令牌/共享类 =====
   页面骨架、标题层级、焦点、触控、弹层与减少动态在此收口；
   颜色一律 var(--ub-*)，深色随令牌切换，不写页面级深色色值。 */
.ub-page {
  min-height: calc(100dvh - var(--tabbar-h, 0px));
}
.ub-page-head {
  justify-content: flex-start;
  align-items: flex-start;
}
.ub-page-head > div {
  flex: 1;
  min-width: 0;
}
.ub-title {
  font-size: clamp(24px, 3vw, 32px);
}
.ub-page-head .ub-icon-btn {
  width: var(--ub-touch-min);
  height: var(--ub-touch-min);
  flex: none;
}
.ub-subtitle {
  margin-top: var(--ub-space-1);
  font-size: var(--ub-text-sm);
  line-height: var(--ub-leading-snug);
}
.ub-label {
  display: block;
  margin: var(--ub-space-4) 0 var(--ub-space-2);
}
.ub-field > .ub-label,
.ub-field > span {
  margin: 0;
}
:where(button, a, input, select, textarea, summary, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
input[type='checkbox'],
input[type='radio'],
input[type='range'] {
  accent-color: var(--ub-blue);
}
.sheet {
  background: var(--ub-surface);
  color: var(--ub-ink);
  border: 1px solid var(--ub-border);
  box-shadow: var(--ub-shadow-raised);
}
.sheet-title {
  font-size: var(--ub-text-xl);
  font-weight: var(--ub-weight-heading);
  letter-spacing: var(--ub-tracking-tight);
  color: var(--ub-ink);
}
.mask {
  background: rgba(15, 23, 42, 0.42);
}
@media (prefers-reduced-motion: reduce) {
  :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}

.mistake-workspace > .page-main {
  min-width: 0;
}
.workspace-placeholder {
  background: var(--ub-surface);
  border: 1px dashed var(--ub-border);
  border-radius: var(--ub-radius-xl);
  color: var(--ub-sub);
  box-shadow: none;
}
.clear-filter {
  margin-top: var(--ub-space-3);
}
.mistakes-page .fab-add.fab-add {
  background: linear-gradient(115deg, var(--ub-blue-deep), var(--ub-blue-bright));
  color: #fff;
  box-shadow: var(--ub-shadow-primary-lg);
  animation: none;
}
@media (min-width: 960px) {
  .mistake-workspace {
    padding-inline: 0;
  }
}
</style>
