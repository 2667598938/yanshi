<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { Check } from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'
import { useAppStore } from '../stores/app'
import { useProfileStore } from '../stores/profile'
import { useSchoolsStore } from '../stores/schools'
import { useSubjectsStore } from '../stores/subjects'
import { useToast } from '../composables/useToast'
import { EXAM_DATE } from '../data/schools'

const router = useRouter()
const auth = useAuthStore()
const app = useAppStore()
const profile = useProfileStore()
const catalog = useSchoolsStore()
const subjects = useSubjectsStore()
const { toast } = useToast()

const viewingGuide = auth.user?.onboarding_state === 'done'
const step = ref(viewingGuide ? 4 : 1)
const saving = ref(false)
const examDate = ref(auth.user?.exam_date || app.examDate || EXAM_DATE)
const schoolQuery = ref('')
const selectedSchool = ref(auth.user?.target_school || '')
const subjectName = ref('')
const addedSubjects = ref([])
const dailyGoal = ref(auth.user?.daily_goal_min || app.dailyGoalMin || 300)

const filteredSchools = computed(() => {
  const q = schoolQuery.value.trim()
  const rows = catalog.choices || []
  if (!q) return rows
  return rows.filter((s) => [s.name, s.short, s.city].some((v) => String(v || '').includes(q)))
})
const schoolName = (key) => catalog.nameFor(key) || key

function validExamDate(v) {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(v || '')
  if (!m) return false
  const d = new Date(+m[1], +m[2] - 1, +m[3])
  return d.getFullYear() === +m[1] && d.getMonth() === +m[2] - 1 && d.getDate() === +m[3]
}
async function save(patch) {
  if (saving.value) return false
  saving.value = true
  try {
    await profile.save(patch)
    return true
  } catch (e) {
    toast(e.message || '保存失败，请重试')
    return false
  } finally {
    saving.value = false
  }
}
async function next() {
  if (step.value === 1) {
    if (!validExamDate(examDate.value)) {
      toast('日期格式不对，请选一个有效日期')
      return
    }
    if (!(await save({ exam_date: examDate.value }))) return
    step.value = 2
  } else if (step.value === 2) {
    if (!selectedSchool.value) {
      toast('先选一个梦校，或点右上角跳过')
      return
    }
    if (!(await save({ target_school: selectedSchool.value }))) return
    step.value = 3
  } else if (step.value === 3) {
    const goal = Number(dailyGoal.value)
    if (!Number.isInteger(goal) || goal < 1 || goal > 1440) {
      toast('每日目标请填 1–1440 分钟')
      return
    }
    if (!(await save({ daily_goal_min: goal }))) return
    step.value = 4
  }
}
async function addSubject() {
  const name = subjectName.value.trim()
  if (!name) {
    toast('先输入科目名称')
    return
  }
  if (addedSubjects.value.includes(name) || subjects.active.some((s) => s.name === name)) {
    toast('这个科目已经有了')
    return
  }
  try {
    await subjects.add({ name, color: '#6366f1', icon: 'book' })
    addedSubjects.value.push(name)
    subjectName.value = ''
  } catch (e) {
    toast(e.message || '添加失败，请重试')
  }
}
async function finish() {
  if (viewingGuide) return router.replace('/me/account')
  if (!(await save({ onboarding_state: 'done' }))) return
  router.replace('/')
}
async function skip() {
  if (!(await save({ onboarding_state: 'skipped' }))) return
  router.replace('/')
}
onMounted(() => {
  if (!viewingGuide) return catalog.load()
})
</script>

<template>
  <div class="ub-page ub-page--narrow c-shell onboarding">
    <header class="ub-page-head ob-head">
      <div>
        <div class="c-nav-title">{{ viewingGuide ? '使用指引' : '新手引导' }}</div>
        <div v-if="!viewingGuide" class="ub-subtitle c-nav-sub">花 2 分钟，把研时调成你的样子</div>
      </div>
      <button
        v-if="!viewingGuide"
        class="ub-btn ub-btn--ghost ub-btn--sm ob-skip"
        :disabled="saving"
        @click="skip"
      >
        跳过
      </button>
    </header>
    <p v-if="!viewingGuide" class="ob-progress">第 {{ step }} 步 / 共 4 步</p>
    <div v-if="!viewingGuide" class="ub-progress ob-track" aria-hidden="true">
      <span class="ub-progress__bar" :style="{ width: (step / 4) * 100 + '%' }"></span>
    </div>

    <section v-if="step === 1" class="ub-card ub-card--lg ub-arrive ob-step ob-step-1">
      <h1>先定一个考试日期</h1>
      <p class="ob-hint">首页倒计时就按这个日期算，以后随时可以在首页改。</p>
      <label class="ub-label cfg-label" for="ob-exam-date">考研初试日期</label>
      <input id="ob-exam-date" v-model="examDate" class="ob-exam-date ub-input" type="date" />
      <button
        class="ub-btn ub-btn--primary-grad ub-btn--block ob-next"
        :disabled="saving"
        @click="next"
      >
        下一步
      </button>
    </section>

    <section v-else-if="step === 2" class="ub-card ub-card--lg ub-arrive ob-step ob-step-2">
      <h1>你的梦校是哪所？</h1>
      <p class="ob-hint">首页和梦校墙都会围着它转；以后可以在梦校墙里换。</p>
      <input
        v-model="schoolQuery"
        class="ob-school-search ub-input"
        type="search"
        placeholder="搜学校名字或城市，如：复旦 / 上海"
        aria-label="搜索院校"
      />
      <div class="ob-school-list">
        <button
          v-for="s in filteredSchools"
          :key="s.key"
          type="button"
          class="ob-school-item"
          :class="{ on: selectedSchool === s.key }"
          @click="selectedSchool = s.key"
        >
          <span
            >{{ s.name }}<small>{{ s.city }}</small></span
          >
          <Check v-if="selectedSchool === s.key" :size="16" />
        </button>
        <p v-if="!filteredSchools.length" class="ob-empty">没找到这所学校，换个关键词试试。</p>
      </div>
      <p v-if="selectedSchool" class="ob-picked">已选：{{ schoolName(selectedSchool) }}</p>
      <button
        class="ub-btn ub-btn--primary-grad ub-btn--block ob-next"
        :disabled="saving"
        @click="next"
      >
        下一步
      </button>
    </section>

    <section v-else-if="step === 3" class="ub-card ub-card--lg ub-arrive ob-step ob-step-3">
      <h1>科目和每日目标</h1>
      <p class="ob-hint">先加一个最常学的科目；每天想专注多久，默认 300 分钟（5 小时）。</p>
      <div class="ob-two-col">
        <div class="ob-field">
          <label class="ub-label cfg-label" for="ob-subject-name">科目</label>
          <div class="ob-subject-row">
            <input
              id="ob-subject-name"
              v-model="subjectName"
              class="ob-subject-name ub-input"
              maxlength="20"
              placeholder="如：数学"
              @keyup.enter="addSubject"
            />
            <button
              class="ub-btn ub-btn--secondary ob-subject-add"
              :disabled="saving"
              @click="addSubject"
            >
              添加
            </button>
          </div>
          <p v-if="addedSubjects.length" class="ob-picked">已加：{{ addedSubjects.join('、') }}</p>
          <p v-else-if="subjects.active.length" class="ob-picked">
            已有 {{ subjects.active.length }} 个科目：{{
              subjects.active.map((s) => s.name).join('、')
            }}
          </p>
        </div>
        <div class="ob-field">
          <label class="ub-label cfg-label" for="ob-daily-goal">每日专注目标（分钟）</label>
          <input
            id="ob-daily-goal"
            v-model.number="dailyGoal"
            class="ob-daily-goal ub-input"
            type="number"
            min="1"
            max="1440"
          />
          <p class="ob-goal-hint">建议从 120–300 分钟开始，按实际状态再调。</p>
        </div>
      </div>
      <button
        class="ub-btn ub-btn--primary-grad ub-btn--block ob-next"
        :disabled="saving"
        @click="next"
      >
        下一步
      </button>
    </section>

    <section v-else class="ub-card ub-card--lg ub-arrive ob-step ob-step-4">
      <h1>研时能帮你什么</h1>
      <ul class="ob-features">
        <li><strong>专注</strong>：番茄钟一键开始，25 分钟一段，攒下今天的专注时长。</li>
        <li><strong>任务</strong>：每天列三件小事，做完打勾，进度看得见。</li>
        <li><strong>错题</strong>：纯文字记录，按艾宾浩斯曲线提醒你到期复习。</li>
        <li><strong>统计</strong>：今日、本周、连续天数，一眼看到自己走了多远。</li>
        <li><strong>AI</strong>：AI 助教读你的真实学习记录，帮你复盘、给建议。</li>
      </ul>
      <button
        class="ub-btn ub-btn--primary-grad ub-btn--block ob-finish"
        :disabled="saving"
        @click="finish"
      >
        {{ viewingGuide ? '返回设置' : '开始学习' }}
      </button>
    </section>
  </div>
</template>

<style scoped>
.ob-two-col {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 16px;
  align-items: start;
}
.ob-field {
  min-width: 0;
}
.ob-field .cfg-label {
  margin-top: 0;
}
.ob-goal-hint {
  margin: 7px 0 0;
  font-size: 12px;
  line-height: 1.6;
  color: var(--ub-faint);
}
@media (max-width: 600px) {
  .ob-two-col {
    grid-template-columns: 1fr;
    gap: 4px;
  }
}
.onboarding {
  max-width: 620px;
}
.ob-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.ob-progress {
  margin: 12px 0 6px;
  font-size: 13px;
  color: var(--ub-sub);
}
.ob-track {
  margin-bottom: 16px;
}

.ob-step h1 {
  font-size: 18px;
  margin: 0 0 6px;
}
.ob-hint {
  font-size: 14px;
  color: var(--ub-sub);
  margin: 0 0 14px;
}
.ob-step .ob-next,
.ob-step .ob-finish {
  margin-top: 16px;
}
.ob-school-list {
  display: grid;
  gap: 8px;
  margin-top: 12px;
  max-height: 320px;
  overflow-y: auto;
}
.ob-school-item {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 10px 12px;
  border: 1.5px solid var(--ub-hairline);
  border-radius: 12px;
  background: var(--ub-surface);
  font-size: 14px;
  font-weight: 700;
  cursor: pointer;
  text-align: left;
}
.ob-school-item small {
  font-weight: 400;
  color: var(--ub-sub);
  margin-left: 6px;
}
.ob-school-item.on {
  border-color: var(--ub-blue);
  background: var(--ub-blue-soft);
  color: var(--ub-link);
}
.ob-empty {
  font-size: 14px;
  color: var(--ub-sub);
  text-align: center;
}
.ob-picked {
  font-size: 14px;
  color: var(--ub-link);
  margin: 10px 0 0;
}
.ob-subject-row {
  display: flex;
  gap: 8px;
}
.ob-subject-row .ub-input {
  flex: 1;
  min-width: 0;
}
.ob-features {
  margin: 0 0 4px;
  padding-left: 18px;
  display: grid;
  gap: 10px;
  font-size: 14px;
  line-height: 1.7;
}

/* Unbound C 组：页面骨架（规范 §7） */
.c-shell {
  padding-bottom: calc(var(--tabbar-h) + 42px + env(safe-area-inset-bottom));
}
.c-nav {
  justify-content: flex-start;
}
.c-nav-title {
  font-size: clamp(20px, 2.6vw, 26px);
  font-weight: 650;
  letter-spacing: -0.02em;
  line-height: 1.25;
  color: var(--ub-ink);
}
.c-nav .c-nav-sub {
  margin-top: 2px;
  font-size: var(--ub-text-sm);
}
.c-shell :is(button, a, input, select, textarea, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
@media (prefers-reduced-motion: reduce) {
  .c-shell :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}

.onboarding {
  max-width: 620px;
}
.ob-head {
  margin-bottom: 8px;
}
.ob-progress {
  color: var(--ub-sub);
  font-size: 13px;
  font-variant-numeric: tabular-nums;
}
.ob-step h1 {
  font-size: 20px;
  font-weight: 650;
  letter-spacing: -0.02em;
  color: var(--ub-ink);
}
.ob-hint {
  color: var(--ub-sub);
  font-size: 15px;
}
.cfg-label {
  display: block;
  margin: 14px 0 6px;
}
.ob-field .cfg-label {
  margin-top: 0;
}
.ob-school-item {
  min-height: 52px;
  padding: 12px 14px;
  border: 1px solid var(--ub-hairline);
  background: var(--ub-surface);
  color: var(--ub-ink);
  font-size: 15px;
  font-weight: 600;
  border-radius: 12px;
}
.ob-school-item small {
  color: var(--ub-sub);
}
.ob-school-item.on {
  border-color: var(--ub-border-strong);
  background: var(--ub-blue-soft);
  color: var(--ub-link);
}
.ob-empty {
  color: var(--ub-sub);
  padding: 16px;
}
.ob-picked {
  color: var(--ub-link);
  font-weight: 600;
  font-size: 14px;
}
.ob-subject-row .ub-input {
  flex: 1;
  min-width: 0;
}
.ob-goal-hint {
  color: var(--ub-faint);
  font-size: 12px;
}
.ob-features {
  color: var(--ub-ink);
  font-size: 15px;
}
</style>
