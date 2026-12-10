<script setup>
import { reactive, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useLearningSettingsStore } from '../stores/learningSettings'
import { useToast } from '../composables/useToast'
const store = useLearningSettingsStore()
const router = useRouter()
const { toast } = useToast()
const form = reactive({ ...store.value })
const saving = ref(false)
function step(key, delta, min, max) {
  form[key] = Math.max(min, Math.min(max, (Number(form[key]) || 0) + delta))
}
function setVal(key, value) {
  form[key] = value
}
onMounted(async () => {
  await store.load()
  Object.assign(form, store.value)
})
async function save() {
  if (saving.value) return
  saving.value = true
  const { focusMin, shortBreakMin, longBreakMin, longBreakEvery } = form
  try {
    await store.save({ focusMin, shortBreakMin, longBreakMin, longBreakEvery })
    toast('设置已保存，联网后同步')
    router.back()
  } catch (error) {
    toast(error.message || '保存失败，请重试')
  } finally {
    saving.value = false
  }
}
</script>
<template>
  <div class="ub-page ub-page--narrow c-shell">
    <div class="ub-page-head c-nav">
      <button class="ub-btn ub-btn--ghost ub-btn--sm" @click="router.back()">返回</button>
      <div class="c-nav-title">专注与休息设置</div>
    </div>
    <div class="c-body ub-arrive">
      <form class="ub-card ub-card--lg settings-form" @submit.prevent="save">
        <div class="field">
          <div class="field-head">
            <span class="ub-label f-label">默认专注时长</span
            ><span class="ub-field-hint field-hint">一次专注多久，5–180 分钟</span>
          </div>
          <div class="stepper">
            <button
              type="button"
              aria-label="专注时长减 5 分钟"
              @click="step('focusMin', -5, 5, 180)"
            >
              −</button
            ><span class="ub-num">{{ form.focusMin }} 分钟</span
            ><button
              type="button"
              aria-label="专注时长加 5 分钟"
              @click="step('focusMin', 5, 5, 180)"
            >
              ＋
            </button>
          </div>
          <div class="pill-row">
            <button
              v-for="v in [25, 45, 60, 90]"
              :key="v"
              type="button"
              class="ub-pill"
              :class="{ active: form.focusMin === v }"
              @click="setVal('focusMin', v)"
            >
              {{ v }} 分钟
            </button>
          </div>
        </div>
        <div class="field">
          <div class="field-head">
            <span class="ub-label f-label">短休息</span
            ><span class="ub-field-hint field-hint">专注一次后的小歇，1–60 分钟</span>
          </div>
          <div class="stepper">
            <button
              type="button"
              aria-label="短休息减 1 分钟"
              @click="step('shortBreakMin', -1, 1, 60)"
            >
              −</button
            ><span class="ub-num">{{ form.shortBreakMin }} 分钟</span
            ><button
              type="button"
              aria-label="短休息加 1 分钟"
              @click="step('shortBreakMin', 1, 1, 60)"
            >
              ＋
            </button>
          </div>
          <div class="pill-row">
            <button
              v-for="v in [5, 10]"
              :key="v"
              type="button"
              class="ub-pill"
              :class="{ active: form.shortBreakMin === v }"
              @click="setVal('shortBreakMin', v)"
            >
              {{ v }} 分钟
            </button>
          </div>
        </div>
        <div class="field">
          <div class="field-head">
            <span class="ub-label f-label">长休息</span
            ><span class="ub-field-hint field-hint">攒够几次后的大歇，1–180 分钟</span>
          </div>
          <div class="stepper">
            <button
              type="button"
              aria-label="长休息减 5 分钟"
              @click="step('longBreakMin', -5, 1, 180)"
            >
              −</button
            ><span class="ub-num">{{ form.longBreakMin }} 分钟</span
            ><button
              type="button"
              aria-label="长休息加 5 分钟"
              @click="step('longBreakMin', 5, 1, 180)"
            >
              ＋
            </button>
          </div>
          <div class="pill-row">
            <button
              v-for="v in [15, 20, 30]"
              :key="v"
              type="button"
              class="ub-pill"
              :class="{ active: form.longBreakMin === v }"
              @click="setVal('longBreakMin', v)"
            >
              {{ v }} 分钟
            </button>
          </div>
        </div>
        <div class="field">
          <div class="field-head">
            <span class="ub-label f-label">每完成几次后长休息</span
            ><span class="ub-field-hint field-hint">1–8 次，比如每 4 次专注歇一次大的</span>
          </div>
          <div class="stepper">
            <button type="button" aria-label="次数减 1" @click="step('longBreakEvery', -1, 1, 8)">
              −</button
            ><span class="ub-num">{{ form.longBreakEvery }} 次</span
            ><button type="button" aria-label="次数加 1" @click="step('longBreakEvery', 1, 1, 8)">
              ＋
            </button>
          </div>
          <div class="pill-row">
            <button
              v-for="v in [2, 3, 4]"
              :key="v"
              type="button"
              class="ub-pill"
              :class="{ active: form.longBreakEvery === v }"
              @click="setVal('longBreakEvery', v)"
            >
              {{ v }} 次
            </button>
          </div>
        </div>
        <p>休息不计入专注时长；休息结束后等待你手动开始下一次专注。</p>
        <button class="ub-btn ub-btn--primary-grad ub-btn--block" :disabled="saving">
          {{ saving ? '保存中…' : '保存设置' }}
        </button>
      </form>
    </div>
  </div>
</template>
<style scoped>
.settings-form {
  display: grid;
  gap: 20px;
  padding: 20px;
}
.settings-form p {
  font-size: 14px;
  color: var(--ub-sub);
  line-height: 1.6;
}
.field {
  display: grid;
  gap: 10px;
  padding-bottom: 18px;
  border-bottom: 1px solid var(--ub-hairline);
}
.field:last-of-type {
  border-bottom: none;
  padding-bottom: 0;
}
.field-head {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.f-label {
  font-size: 15px;
  font-weight: 700;
}
.field-hint {
  font-size: 13px;
  color: var(--ub-faint);
}
.stepper {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1.5px solid var(--ub-hairline);
  border-radius: 12px;
  padding: 4px;
  background: var(--ub-surface);
  justify-self: start;
}
.stepper button {
  width: 38px;
  height: 38px;
  border: none;
  border-radius: 9px;
  background: var(--ub-field-soft);
  color: var(--ub-blue);
  font-size: 18px;
  font-weight: 700;
  cursor: pointer;
}
.stepper span {
  min-width: 84px;
  text-align: center;
  font-size: 15px;
  font-weight: 700;
}
.pill-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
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
.c-shell .c-nav,
.c-shell .c-body {
  width: 100%;
  max-width: 760px;
  margin-inline: auto;
}

.settings-form {
  padding: 24px;
}
.field {
  border-bottom-color: var(--ub-hairline);
}
.f-label {
  font-size: 15px;
  font-weight: 650;
  color: var(--ub-ink);
}
.field-hint {
  font-size: 13px;
  color: var(--ub-faint);
}
.stepper {
  border: 1px solid var(--ub-hairline);
  background: var(--ub-surface);
  border-radius: 12px;
}
.stepper button {
  width: 44px;
  height: 44px;
  background: var(--ub-field-soft);
  color: var(--ub-link);
  border-radius: 9px;
}
.stepper span {
  color: var(--ub-ink);
  font-variant-numeric: tabular-nums;
}
.ub-pill.active {
  background: var(--ub-blue-deep);
  border-color: transparent;
  color: #fff;
  box-shadow: var(--ub-shadow-primary);
}
.settings-form p {
  color: var(--ub-sub);
  font-size: 14px;
}
</style>
