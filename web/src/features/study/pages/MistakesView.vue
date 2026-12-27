<script setup>
import { ref, computed, watch } from 'vue'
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
import DueQueue from '../components/DueQueue.vue'
import BlobImage from '../../../shared/ui/BlobImage.vue'
import SubjectIcon from '../components/SubjectIcon.vue'
import { useMistakesStore } from '../stores/mistakes'
import { useSubjectsStore } from '../stores/subjects'
import { REASON_MAP, REVIEW_INTERVALS, intervalLabel } from '../data/subjects'
import { fmtShort } from '../../../shared/utils/time'
import { useToast } from '../../../shared/composables/useToast'
import { clockNow } from '../../../shared/utils/clock'
import { useClockStore } from '../../../shared/stores/clock'
import { db, localAccountScope, uid } from '../../../platform/db'
import { syncNow, waitForSync } from '../../../platform/sync/engine'
import { scheduleMistake } from '../api/study'

const router = useRouter()
const mistakes = useMistakesStore()
const subjects = useSubjectsStore()
const { toast } = useToast()

const filterSub = ref('')
const clock = useClockStore()
const detail = ref(null)
const intervals = computed(() => detail.value?.reviewPolicy?.minutes || REVIEW_INTERVALS)
const policy = ref('fixed')
const customMinutes = ref('')
const policyNames = { fixed: '固定八轮', graded: '分级五轮', custom: '自定义' }
const panel = ref(null)
let opener
watch(detail, (current, previous) => {
  if (!current) {
    opener?.focus?.()
    opener = null
  } else if (!previous || current.id !== previous.id) {
    if (!previous) opener = document.activeElement
    panel.value?.focus({ preventScroll: true })
    if (panel.value) panel.value.scrollTop = 0
  }
}, { flush: 'post' })
const showAnswer = ref(false)
const reviewNotice = ref(null)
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
  if (m.reviewPaused) return '复习已暂停'
  if (!m.nextReviewAt) return '未安排复习'
  const remaining = Math.ceil((m.nextReviewAt - Math.max(clock.now, clockNow())) / 60000)
  if (remaining <= 0) return '现在该复习'
  if (remaining >= 60) return dueLabel(m.nextReviewAt) + ' 复习'
  return remaining + ' 分钟后复习'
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

async function changeSchedule(action) {
  const options = {}
  if (action === 'restart') {
    options.policy = policy.value
    if (policy.value === 'custom') {
      const minutes = customMinutes.value.trim().split(/[，,、\s]+/).map(Number)
      if (minutes.length > 8 || minutes.some((v,i) => !Number.isInteger(v) || v < 1 || v > 525600 || (i && v <= minutes[i-1]))) {
        toast('请填写 1 至 8 个递增的间隔分钟数，最长一年')
        return
      }
      options.intervals = minutes
    }
  }
  const item = detail.value
  if (!item || reviewBusy.value) return
  const scope = localAccountScope()
  const revision = item._rev
  let sent = false
  reviewBusy.value = true
  try {
    await waitForSync()
    scope.assertCurrent()
    if (!(await syncNow())) throw new Error('请联网同步后再调整复习排期')
    scope.assertCurrent()
    const latest = await scope.db.mistakes.get(item.id)
    if (
      !revision ||
      latest?._rev !== revision ||
      (await scope.db.outbox.where('recordId').equals(item.id).first()) ||
      (await scope.db.syncMeta.get('conflict:' + item.id))
    ) {
      showReviewResult(item, 'changed')
      return
    }
    scope.assertCurrent()
    if (detail.value !== item) return
    sent = true
    const receipt = await scheduleMistake({
      operation_id: uid('schedule_'),
      mistake_id: item.id,
      expected_revision: revision,
      action,
      ...options,
      ...(action === 'defer'
        ? { due_at: Math.max(Math.floor(clockNow()), item.nextReviewAt) + 86400000 }
        : {}),
    })
    scope.assertCurrent()
    await waitForSync()
    scope.assertCurrent()
    if (!(await syncNow())) throw new Error()
    scope.assertCurrent()
    const current = await scope.db.mistakes.get(item.id)
    if (current?._rev !== receipt.revision) throw new Error()
    if (detail.value === item) {
      await mistakes.load(true)
      scope.assertCurrent()
      if (detail.value === item) showLatest()
    }
    toast({ pause: '复习已暂停', resume: '已恢复原排期', defer: '本轮已延期一天', restart: '已按新周期重新加入复习' }[action])
  } catch (error) {
    if (!scope.isCurrent()) return
    if (sent) {
      await syncNow().catch(() => false)
      if (scope.isCurrent() && detail.value === item) {
        reviewNotice.value = '排期结果需要核对，请联网同步后查看最新内容。'
      }
    } else toast(error.message || '请先同步错题')
  } finally {
    reviewBusy.value = false
  }
}

function showReviewResult(m, reason) {
  if (detail.value !== m) return
  if (reason === 'missing') {
    detail.value = null
    toast('这道错题已不在当前错题本中')
    return
  }
  if (reason === 'changed' || reason === 'completed') {
    reviewNotice.value =
      reason === 'changed' ? '这道错题已更新，本次未推进复习。' : '复习周期已完成，本次未重复记录。'
    return
  }
  toast('本轮尚未到期，可先自由练习')
}
function showLatest() {
  const latest = mistakes.list.find((x) => x.id === detail.value?.id)
  if (latest) open(latest)
  else showReviewResult(detail.value, 'missing')
}
function open(m) {
  policy.value = 'fixed'
  customMinutes.value = ''
  reviewNotice.value = null
  detail.value = m
  showAnswer.value = false
}
async function remember() {
  if (!detail.value || reviewBusy.value) return
  const m = detail.value
  const willCompleteCycle = m.stage + 1 >= intervals.value.length
  const next = willCompleteCycle ? null : intervalLabel(intervals.value[m.stage + 1])
  reviewBusy.value = true
  let result
  try {
    result = await mistakes.review(m.id, true, m)
  } catch (e) {
    toast(e.message || '复习记录未保存')
    return
  } finally {
    reviewBusy.value = false
  }
  if (detail.value !== m) return
  if (!result?.advanced) return showReviewResult(m, result?.reason)
  detail.value = mistakes.list.find((x) => x.id === m.id) || null
  toast(willCompleteCycle ? '复习周期已完成' : `${next}后再复习，加油`)
}
async function forget() {
  if (!detail.value || reviewBusy.value) return
  const m = detail.value
  reviewBusy.value = true
  let result
  try {
    result = await mistakes.review(m.id, false, m)
  } catch (e) {
    toast(e.message || '复习记录未保存')
    return
  } finally {
    reviewBusy.value = false
  }
  if (detail.value !== m) return
  if (!result?.advanced) return showReviewResult(m, result?.reason)
  detail.value = mistakes.list.find((x) => x.id === m.id) || null
  const prefix = m.stage > 0 ? '已回退一轮' : '保留在第一轮'
  toast(detail.value ? `${prefix}，${nextLabel(detail.value)}` : prefix)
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
function resetFilters() {
  filterSub.value = ""
  search.value = ""
  reviewStatusFilter.value = "all"
}
</script>

<template>
  <div class="nav">
    <button aria-label="返回" class="back-btn" @click="router.back()"><ChevronLeft :size="20" /></button>
    <div>
      <div class="nav-title">错题本</div>
      <div class="nav-sub">按到期时间复习，先独立作答再看解析</div>
    </div>
  </div>

  <div class="mistake-workspace unbound-r2">
    <div class="page">
      <!-- 待复习提醒 -->
      <div class="due-card" :class="{ hot: dueList.length }">
        <div class="due-ic"><AlarmClock :size="22" /></div>
        <div class="due-txt">
          <div class="due-num tnum">{{ dueList.length }} 道待复习</div>
          <div class="due-cap">
            {{ dueList.length ? '最早到期的题优先，答完可直接进入下一题' : '当前没有到期的错题' }}
          </div>
        </div>
        <button v-if="dueList.length" class="btn btn-primary review-begin" @click="open(dueList[0])">开始复习</button>
      </div>

      <DueQueue :reviewing="!!detail" @open="open" />

      <!-- 科目筛选 -->
      <div class="filter-row">
        <button class="fpill" :aria-pressed="!filterSub" :class="{ on: !filterSub }" @click="filterSub = ''">全部</button>
        <button
          v-for="s in subjects.active"
          :key="s.id"
          class="fpill"
          :class="{ on: filterSub === s.id }"
          :aria-pressed="filterSub === s.id"
          @click="filterSub = filterSub === s.id ? '' : s.id"
        >
          {{ s.name }}
        </button>
      </div>

      <!-- 错题列表 -->
      <input
        v-model="search"
        class="input"
        placeholder="搜索题目、章节、思路或标签"
        aria-label="搜索错题"
      />
      <select v-model="reviewStatusFilter" class="select mt8" aria-label="复习状态">
        <option value="all">全部复习状态</option>
        <option value="open">仍需复习</option>
        <option value="completed">复习周期已完成</option>
      </select>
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
          @click="resetFilters"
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
      <div ref="panel" class="sheet" role="dialog" aria-label="错题详情" tabindex="-1" @keydown.esc.stop="detail = null">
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
              >第 {{ detail.stage + 1 }} / {{ intervals.length }} 轮复习</span
            >
            <span class="stage-next">{{
              isDue(detail) ? '现在该复习' : nextLabel(detail)
            }}</span>
          </template>
        </div>
        <div
          class="stage-track"
          role="progressbar"
          aria-label="错题复习周期"
          aria-valuemin="0"
          :aria-valuemax="intervals.length"
          :aria-valuenow="
            detail.mastered
              ? intervals.length
              : Math.max(0, Math.min(intervals.length, detail.stage))
          "
        >
          <div
            v-for="n in intervals.length"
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

        <div v-if="reviewNotice" role="status">
          <p>{{ reviewNotice }}</p>
          <button type="button" class="btn btn-ghost" @click="showLatest">查看最新内容</button>
        </div>
        <div v-else-if="!detail.mastered" class="review-actions">
          <p v-if="detail.reviewPaused">已暂停，恢复后沿用原排期，复习记录保留。</p>
          <p v-else-if="!isDue(detail)">未到下一轮复习时间，可随时自由练习，不推进排期节点。</p>
          <button
            class="btn btn-primary btn-block"
            :disabled="reviewBusy || !isDue(detail)"
            @click="remember"
          >
            <Check :size="18" />
            <span v-if="detail.stage + 1 >= intervals.length">记住了，完成本轮复习</span>
            <span v-else
              >记住了，{{ intervalLabel(intervals[detail.stage + 1]) }}后复习</span
            >
          </button>
          <button
            class="btn btn-ghost btn-block mt8"
            :disabled="reviewBusy || !isDue(detail)"
            @click="forget"
          >
            <RefreshCw :size="16" />还没记住，回退上一个节点
          </button>
        </div>

        <div v-if="!detail.mastered && detail.nextReviewAt && !reviewNotice" class="schedule-actions">
          <button
            class="btn btn-outline"
            :disabled="reviewBusy"
            @click="changeSchedule(detail.reviewPaused ? 'resume' : 'pause')"
          >{{ detail.reviewPaused ? '恢复复习' : '暂停复习' }}</button>
          <button
            v-if="!detail.reviewPaused"
            class="btn btn-outline"
            :disabled="reviewBusy"
            @click="changeSchedule('defer')"
          >本轮延期一天</button>
        </div>
        <p v-if="detail.reviewPolicy" class="field-hint">
          第 {{ detail.reviewPolicy.cycle }} 个周期 · {{ policyNames[detail.reviewPolicy.kind] }} · 版本 {{ detail.reviewPolicy.version }}
          · 间隔 {{ intervals.join('、') }} 分钟
        </p>
        <details v-if="(detail.mastered || detail.reviewPaused) && !reviewNotice" class="mt8">
          <summary>重新加入复习</summary>
          <p>保留原周期和作答历史，从确认时起安排新周期。</p>
          <label>新周期策略
            <select v-model="policy" class="input" :disabled="reviewBusy">
              <option value="fixed">固定八轮 · 5 分钟起</option>
              <option value="graded">分级五轮 · 1、3、7、14、30 天</option>
              <option value="custom">自定义间隔</option>
            </select>
          </label>
          <label v-if="policy === 'custom'">间隔分钟数（递增，最多 8 轮）
            <input v-model="customMinutes" class="input" placeholder="例如 10,45,120" :disabled="reviewBusy" />
          </label>
          <button type="button" class="btn btn-outline btn-block mt8" :disabled="reviewBusy" @click="changeSchedule('restart')">
            确认开启新周期
          </button>
        </details>
        <button class="btn btn-outline btn-block mt8" @click="askAi">让 AI 讲讲这道题</button>
        <button class="btn btn-primary btn-block" v-if="!isDue(detail) && dueList.length && !reviewNotice && !reviewBusy" @click="open(dueList[0])">下一道待复习题 · 剩余 {{dueList.length}}</button>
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
      <button class="btn btn-primary" @click="confirmAiImages">携带选中图片去 AI</button>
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
  white-space: pre-wrap;
  overflow-wrap: anywhere;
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
  overflow-wrap: anywhere;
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
.schedule-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 8px;
}
.schedule-actions .btn {
  flex: 1 0 auto;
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
  justify-content: center;
  min-height: 44px;
  padding-inline: 10px;
  box-shadow: none;
  border: 1px solid var(--line);
  border-radius: 11px;
  background: var(--card);
  white-space: normal;
  overflow-wrap: anywhere;
}
.unbound-r2 .fpill.on {
  background: var(--primary);
  color: white;
}
.unbound-r2 button.fab-add {
  background: var(--primary);
  box-shadow: 0 4px 12px #12365229;
  border-radius: 14px;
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
    flex-wrap: wrap;
    gap: 5px;
  }
  .unbound-r2 .fpill {
    flex: 1 1 auto;
    padding-inline: 6px;
    min-width: 44px;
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

<style scoped>
.due-card { flex-wrap:wrap; gap:12px; }
.due-txt { min-width:135px; flex:1; }
.review-begin { flex-shrink:0; }
</style>
