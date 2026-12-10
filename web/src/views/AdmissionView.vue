<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowLeft,
  Calculator,
  Lock,
  LockOpen,
  Plus,
  Trash2,
  MessagesSquare,
  GraduationCap,
} from 'lucide-vue-next'
import { http } from '../api/http'
import { useToast } from '../composables/useToast'
import { askConfirm } from '../composables/useConfirm'

const router = useRouter()
const { toast } = useToast()

const profile = ref({
  initial_total: null,
  initial_full: 500,
  retest_total: null,
  retest_full: 100,
  initial_weight: 0.6,
  target_total: null,
})
const calcForm = ref({
  initial_score: '',
  retest_score: '',
  initial_full: '',
  retest_full: '',
  initial_weight: '',
})
const calcResult = ref(null)
const choices = ref([])
const newChoice = ref({ school: '', major: '' })
const loading = ref(true)
const savingProfile = ref(false)
const calculating = ref(false)
const simulation = ref({ initial: 0, retest: 0 })
const simulatedPercent = computed(() =>
  (
    (50 * simulation.value.initial) / profile.value.initial_full +
    (50 * simulation.value.retest) / profile.value.retest_full
  ).toFixed(2),
)

function resetSimulation() {
  simulation.value = {
    initial: Math.min(profile.value.initial_full, Math.max(0, profile.value.initial_total ?? 0)),
    retest: Math.min(profile.value.retest_full, Math.max(0, profile.value.retest_total ?? 0)),
  }
}

const targetDiff = computed(() => {
  if (
    !calcResult.value ||
    profile.value.target_total === null ||
    profile.value.target_total === undefined
  )
    return null
  return Math.round((calcResult.value.total - profile.value.target_total) * 100) / 100
})

async function loadAll() {
  loading.value = true
  try {
    const [profileRes, choicesRes] = await Promise.all([
      http.get('/v3/admission/profile'),
      http.get('/v3/admission/choices'),
    ])
    profile.value = { ...profile.value, ...profileRes }
    resetSimulation()
    choices.value = choicesRes
  } catch (e) {
    toast(e.message || '加载失败')
  } finally {
    loading.value = false
  }
}

onMounted(loadAll)

function numOrNull(value) {
  if (value === '' || value === null || value === undefined) return null
  const n = Number(value)
  return Number.isNaN(n) ? null : n
}

async function saveProfile() {
  savingProfile.value = true
  try {
    const body = {
      initial_total: numOrNull(profile.value.initial_total),
      initial_full: Number(profile.value.initial_full) || 500,
      retest_total: numOrNull(profile.value.retest_total),
      retest_full: Number(profile.value.retest_full) || 100,
      initial_weight: Number(profile.value.initial_weight),
      target_total: numOrNull(profile.value.target_total),
    }
    if (body.initial_weight < 0 || body.initial_weight > 1) return toast('初试权重须在 0 到 1 之间')
    profile.value = await http.put('/v3/admission/profile', body)
    resetSimulation()
    toast('档案已保存')
  } catch (e) {
    toast(e.message || '保存失败')
  } finally {
    savingProfile.value = false
  }
}

async function calc() {
  const initialScore = numOrNull(calcForm.value.initial_score)
  const retestScore = numOrNull(calcForm.value.retest_score)
  if (initialScore === null || retestScore === null) return toast('请填写初试与复试分数')
  calculating.value = true
  try {
    calcResult.value = await http.post('/v3/admission/calc', {
      initial_score: initialScore,
      retest_score: retestScore,
      initial_full: numOrNull(calcForm.value.initial_full),
      retest_full: numOrNull(calcForm.value.retest_full),
      initial_weight: numOrNull(calcForm.value.initial_weight),
    })
  } catch (e) {
    calcResult.value = null
    toast(e.message || '换算失败')
  } finally {
    calculating.value = false
  }
}

function fillFromProfile() {
  calcForm.value.initial_score = profile.value.initial_total ?? ''
  calcForm.value.retest_score = profile.value.retest_total ?? ''
  calcForm.value.initial_full = profile.value.initial_full ?? ''
  calcForm.value.retest_full = profile.value.retest_full ?? ''
  calcForm.value.initial_weight = profile.value.initial_weight ?? ''
}

async function addChoice() {
  const school = newChoice.value.school.trim()
  const major = newChoice.value.major.trim()
  if (!school || !major) return toast('请填写院校与专业')
  try {
    const created = await http.post('/v3/admission/choices', { school, major })
    choices.value.push(created)
    newChoice.value = { school: '', major: '' }
    toast('已添加调剂志愿')
  } catch (e) {
    toast(e.message || '添加失败')
  }
}

async function toggleLock(choice) {
  try {
    const updated = choice.locked
      ? await http.post(`/v3/admission/choices/${choice.id}/unlock`, {})
      : await http.post(`/v3/admission/choices/${choice.id}/lock`, {})
    const idx = choices.value.findIndex((c) => c.id === choice.id)
    if (idx >= 0) choices.value[idx] = updated
    toast(updated.locked ? '志愿已锁定' : '志愿已解锁')
  } catch (e) {
    toast(e.message || '操作失败')
  }
}

async function removeChoice(choice) {
  if (!(await askConfirm(`删除调剂志愿「${choice.school} · ${choice.major}」？`))) return
  try {
    await http.del(`/v3/admission/choices/${choice.id}`)
    choices.value = choices.value.filter((c) => c.id !== choice.id)
    toast('已删除')
  } catch (e) {
    toast(e.message || '删除失败')
  }
}

function fmtDate(value) {
  if (!value) return ''
  return String(value).slice(0, 10)
}
</script>

<template>
  <div class="ub-page ub-page--narrow ub-arrive ad-shell">
    <div class="ub-page-head ad-nav">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div>
        <div class="ub-title">复试与调剂工作台</div>
        <div class="ub-subtitle">出分后第二战场：先算分，再定志愿</div>
      </div>
    </div>

    <div class="ad-page">
      <section class="ub-card ad-simulation" aria-label="初复试 5:5 模拟">
        <div class="ad-sec-head">
          <h2 class="ad-sec-title">初复试加权模拟（5:5）</h2>
          <output class="ub-num" aria-live="polite">{{ simulatedPercent }} 分</output>
        </div>
        <label
          >初试得分 <strong>{{ simulation.initial }} / {{ profile.initial_full }}</strong>
          <input
            v-model.number="simulation.initial"
            type="range"
            min="0"
            :max="profile.initial_full"
            :disabled="loading"
          />
        </label>
        <label
          >复试得分 <strong>{{ simulation.retest }} / {{ profile.retest_full }}</strong>
          <input
            v-model.number="simulation.retest"
            type="range"
            min="0"
            :max="profile.retest_full"
            :disabled="loading"
          />
        </label>
      </section>
      <section class="ub-card">
        <div class="ad-sec-head">
          <div>
            <div class="ad-sec-title"><Calculator :size="16" />初复试加权计算器</div>
            <div class="ad-sec-sub">
              各科先折算成百分制再加权，综合总分再按初试满分折回，便于与目标总分比较。换算为纯计算，不写库。
            </div>
          </div>
        </div>
        <div class="ad-form-grid">
          <label class="ad-field">
            <span>初试得分</span>
            <input
              v-model="calcForm.initial_score"
              type="number"
              min="0"
              class="ub-input"
              placeholder="如：380"
            />
          </label>
          <label class="ad-field">
            <span>复试得分</span>
            <input
              v-model="calcForm.retest_score"
              type="number"
              min="0"
              class="ub-input"
              placeholder="如：85"
            />
          </label>
          <label class="ad-field">
            <span>初试满分（留空用档案值）</span>
            <input
              v-model="calcForm.initial_full"
              type="number"
              min="1"
              class="ub-input"
              placeholder="如：500"
            />
          </label>
          <label class="ad-field">
            <span>复试满分（留空用档案值）</span>
            <input
              v-model="calcForm.retest_full"
              type="number"
              min="1"
              class="ub-input"
              placeholder="如：100"
            />
          </label>
          <label class="ad-field">
            <span>初试权重 0–1（留空用档案值）</span>
            <input
              v-model="calcForm.initial_weight"
              type="number"
              min="0"
              max="1"
              step="0.05"
              class="ub-input"
              placeholder="如：0.6"
            />
          </label>
        </div>
        <div class="ad-actions">
          <button class="ub-btn ub-btn--primary" :disabled="calculating" @click="calc">
            {{ calculating ? '换算中…' : '换算综合总分' }}
          </button>
          <button class="ub-btn ub-btn--ghost" @click="fillFromProfile">从档案填入分数</button>
        </div>
        <div v-if="calcResult" class="ad-result">
          <div class="ad-result-row">
            <span>折合综合总分</span><strong class="ub-num">{{ calcResult.total }}</strong>
          </div>
          <div class="ad-result-row">
            <span>加权百分制</span
            ><strong class="ub-num">{{ calcResult.weighted_percent }} 分</strong>
          </div>
          <div class="ad-result-row">
            <span>初试权重</span
            ><span class="ub-num"
              >{{ calcResult.initial_weight }}（初试满分 {{ calcResult.initial_full }} · 复试满分
              {{ calcResult.retest_full }}）</span
            >
          </div>
          <div
            v-if="profile.target_total !== null && profile.target_total !== undefined"
            class="ad-result-row"
          >
            <span>目标总分 {{ profile.target_total }}</span>
            <strong v-if="targetDiff > 0" class="ad-good">高于目标 {{ targetDiff }} 分</strong>
            <strong v-else-if="targetDiff < 0" class="ad-bad"
              >低于目标 {{ Math.abs(targetDiff) }} 分</strong
            >
            <strong v-else class="ad-good">刚好达到目标总分</strong>
          </div>
          <div v-else class="ad-result-note">未设目标总分，可在下方档案里填写后对比。</div>
        </div>
      </section>

      <section class="ub-card">
        <div class="ad-sec-title">我的档案</div>
        <div class="ad-sec-sub">保存后换算时留空的满分与权重默认取这里的值。</div>
        <div class="ad-form-grid">
          <label class="ad-field">
            <span>初试总分</span>
            <input
              v-model="profile.initial_total"
              type="number"
              min="0"
              class="ub-input"
              placeholder="如：380"
            />
          </label>
          <label class="ad-field">
            <span>初试满分</span>
            <input
              v-model="profile.initial_full"
              type="number"
              min="1"
              class="ub-input"
              placeholder="500"
            />
          </label>
          <label class="ad-field">
            <span>复试总分</span>
            <input
              v-model="profile.retest_total"
              type="number"
              min="0"
              class="ub-input"
              placeholder="如：85"
            />
          </label>
          <label class="ad-field">
            <span>复试满分</span>
            <input
              v-model="profile.retest_full"
              type="number"
              min="1"
              class="ub-input"
              placeholder="100"
            />
          </label>
          <label class="ad-field">
            <span>初试权重 0–1</span>
            <input
              v-model="profile.initial_weight"
              type="number"
              min="0"
              max="1"
              step="0.05"
              class="ub-input"
              placeholder="0.6"
            />
          </label>
          <label class="ad-field">
            <span>我的目标总分</span>
            <input
              v-model="profile.target_total"
              type="number"
              min="0"
              class="ub-input"
              placeholder="如：390"
            />
          </label>
        </div>
        <div class="ad-actions">
          <button class="ub-btn ub-btn--primary" :disabled="savingProfile" @click="saveProfile">
            {{ savingProfile ? '保存中…' : '保存档案' }}
          </button>
        </div>
      </section>

      <section class="ub-card">
        <div class="ad-sec-head">
          <div>
            <div class="ad-sec-title"><GraduationCap :size="16" />调剂志愿锁定期</div>
            <div class="ad-sec-sub">锁定后志愿进入锁定态，提醒自己不再摇摆；可随时解锁。</div>
          </div>
        </div>
        <form class="ad-choice-form" @submit.prevent="addChoice">
          <label class="ad-field">
            <span>院校</span>
            <input
              v-model="newChoice.school"
              class="ub-input"
              maxlength="100"
              placeholder="如：复旦大学"
            />
          </label>
          <label class="ad-field">
            <span>专业</span>
            <input
              v-model="newChoice.major"
              class="ub-input"
              maxlength="200"
              placeholder="如：计算机技术"
            />
          </label>
          <button type="button" class="ub-btn ub-btn--secondary ub-btn--sm" @click="addChoice">
            <Plus :size="14" />添加志愿
          </button>
        </form>
        <div v-if="choices.length" class="ad-choices">
          <div
            v-for="choice in choices"
            :key="choice.id"
            class="ad-choice"
            :class="{ locked: choice.locked }"
          >
            <span class="ad-choice-ic"><GraduationCap :size="17" /></span>
            <div class="ad-choice-main">
              <strong>{{ choice.school }} · {{ choice.major }}</strong>
              <span v-if="choice.locked">已锁定 · {{ fmtDate(choice.locked_at) }}</span>
              <span v-else>未锁定</span>
            </div>
            <button
              class="ub-btn--sm"
              :class="choice.locked ? 'ub-btn ub-btn--ghost' : 'ub-btn ub-btn--primary'"
              @click="toggleLock(choice)"
            >
              <Lock v-if="!choice.locked" :size="13" />{{ choice.locked ? '解锁' : '锁定'
              }}<LockOpen v-if="choice.locked" :size="13" />
            </button>
            <button class="ad-act danger" @click="removeChoice(choice)">
              <Trash2 :size="13" />删
            </button>
          </div>
        </div>
        <div v-else-if="!loading" class="ad-empty-note">
          还没有调剂志愿，先加一个心仪的院校专业。
        </div>
      </section>

      <router-link class="ub-card ad-mock-link" to="/ai?scene=interview">
        <span class="ad-mock-ic"><MessagesSquare :size="19" /></span>
        <span class="ad-mock-main">
          <strong>复试模拟面试官</strong>
          <small
            >去 AI 助教做模拟面试：打开后让 AI
            扮演面试官提问、追问并点评回答。本页不直接面试，模拟在 AI 助教里进行。</small
          >
        </span>
        <span class="ad-mock-go">去模拟面试 →</span>
      </router-link>
    </div>
  </div>
</template>

<style scoped>
.ad-simulation label {
  display: block;
  margin-top: 12px;
  font-size: 13px;
  color: var(--ub-sub);
}
.ad-simulation label strong {
  float: right;
  color: var(--ub-blue-deep);
}
.ad-simulation input {
  display: block;
  width: 100%;
  accent-color: var(--ub-blue);
}
.ad-simulation output {
  color: var(--ub-blue-deep);
  font-size: 21px;
  font-weight: 750;
}
.ad-shell {
  min-width: 0;
}
.ub-icon-btn {
  border: none;
  background: var(--ub-surface);
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: grid;
  place-items: center;
  color: var(--ub-sub);
  cursor: pointer;
  box-shadow: var(--ub-shadow-card);
  flex-shrink: 0;
}
.ad-page {
  max-width: 960px;
  margin: 0 auto;
  display: grid;
  gap: 18px;
}
.ad-sec-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.ad-sec-title {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 15px;
  font-weight: 800;
}
.ad-sec-sub {
  font-size: 12px;
  line-height: 1.6;
  color: var(--ub-faint);
  margin-top: 4px;
}
.ad-form-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  margin-top: 14px;
}
.ad-field > span {
  display: block;
  margin-bottom: 6px;
  font-size: 13px;
  color: var(--ub-sub);
}
.ad-actions {
  display: flex;
  gap: 10px;
  margin-top: 14px;
  flex-wrap: wrap;
}
.ad-result {
  margin-top: 16px;
  border: 1px solid var(--ub-border);
  border-radius: 14px;
  padding: 14px 16px;
  background: var(--ub-surface);
  display: grid;
  gap: 8px;
}
.ad-result-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  font-size: 13px;
}
.ad-result-row span {
  color: var(--ub-sub);
}
.ad-result-row strong {
  font-size: 15px;
  font-variant-numeric: tabular-nums;
}
.ad-good {
  color: var(--ub-success);
}
.ad-bad {
  color: var(--ub-danger);
}
.ad-result-note {
  font-size: 12px;
  color: var(--ub-faint);
}
.ad-choice-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr) auto;
  gap: 10px;
  align-items: end;
  margin-top: 14px;
}
.ad-choices {
  display: grid;
  gap: 10px;
  margin-top: 14px;
}
.ad-choice {
  display: flex;
  align-items: center;
  gap: 10px;
  border: 1px solid var(--ub-border);
  border-radius: 14px;
  padding: 12px;
}
.ad-choice.locked {
  border-color: var(--ub-blue);
  background: var(--ub-surface-soft);
}
.ad-choice-ic {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: var(--ub-surface-soft);
  color: var(--ub-blue);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.ad-choice-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.ad-choice-main strong {
  font-size: 14px;
}
.ad-choice-main span {
  font-size: 12px;
  color: var(--ub-faint);
}
.ad-choice.locked .ad-choice-main span {
  color: var(--ub-blue);
  font-weight: 700;
}
.ad-act {
  border: none;
  background: transparent;
  color: var(--ub-blue);
  font-size: 12px;
  padding: 5px 4px;
  display: inline-flex;
  align-items: center;
  gap: 2px;
  cursor: pointer;
}
.ad-act.danger {
  color: var(--ub-danger);
}
.ad-empty-note {
  margin-top: 10px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ub-faint);
}
.ad-mock-link {
  display: flex;
  align-items: center;
  gap: 14px;
  text-decoration: none;
  color: var(--ub-ink);
  background: linear-gradient(135deg, var(--ub-surface-soft), var(--ub-surface));
}
.ad-mock-ic {
  width: 44px;
  height: 44px;
  border-radius: 13px;
  background: var(--ub-surface);
  color: var(--ub-blue);
  display: grid;
  place-items: center;
  flex-shrink: 0;
  box-shadow: var(--ub-shadow-card);
}
.ad-mock-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 3px;
}
.ad-mock-main strong {
  font-size: 15px;
}
.ad-mock-main small {
  font-size: 12px;
  line-height: 1.6;
  color: var(--ub-sub);
}
.ad-mock-go {
  flex-shrink: 0;
  font-size: 13px;
  font-weight: 700;
  color: var(--ub-blue);
  white-space: nowrap;
}
@media (min-width: 960px) {
  .ad-nav {
    padding-top: 28px;
    max-width: 960px;
    margin: 0 auto;
  }
}
@media (max-width: 760px) {
  .ad-form-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .ad-choice-form {
    grid-template-columns: 1fr;
  }
  .ad-mock-go {
    display: none;
  }
}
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

.ad-act {
  min-height: var(--ub-touch-min);
}
input[type='range'] {
  min-height: var(--ub-touch-min);
}
</style>
