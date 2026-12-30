<script setup>
import { reactive, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useLearningSettingsStore } from '../stores/learningSettings'
import { localSessionScope } from '../stores/localSessionScope'
import { useToast } from '../composables/useToast'
const store = useLearningSettingsStore()
const scope = localSessionScope()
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
  if (scope.current()) Object.assign(form, store.value)
})
async function save() {
  if (saving.value) return
  saving.value = true
  const { focusMin, shortBreakMin, longBreakMin, longBreakEvery } = form
  try {
    scope.assertWritable()
    await store.save({ focusMin, shortBreakMin, longBreakMin, longBreakEvery })
    if (!scope.current()) return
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
  <div>
    <div class="nav">
      <button class="btn btn-ghost" @click="router.back()">返回</button>
      <div class="nav-title">专注与休息设置</div>
    </div>
    <div class="page">
      <form class="card settings-form" @submit.prevent="save">
        <div class="field">
          <div class="field-head">
            <span class="f-label">默认专注时长</span
            ><span class="field-hint">一次专注多久，5–180 分钟</span>
          </div>
          <div class="stepper">
            <button
              type="button"
              aria-label="专注时长减 5 分钟"
              @click="step('focusMin', -5, 5, 180)"
            >
              −</button
            ><span class="tnum">{{ form.focusMin }} 分钟</span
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
              class="pill"
              :class="{ active: form.focusMin === v }"
              @click="setVal('focusMin', v)"
            >
              {{ v }} 分钟
            </button>
          </div>
        </div>
        <div class="field">
          <div class="field-head">
            <span class="f-label">短休息</span
            ><span class="field-hint">专注一次后的小歇，1–60 分钟</span>
          </div>
          <div class="stepper">
            <button
              type="button"
              aria-label="短休息减 1 分钟"
              @click="step('shortBreakMin', -1, 1, 60)"
            >
              −</button
            ><span class="tnum">{{ form.shortBreakMin }} 分钟</span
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
              class="pill"
              :class="{ active: form.shortBreakMin === v }"
              @click="setVal('shortBreakMin', v)"
            >
              {{ v }} 分钟
            </button>
          </div>
        </div>
        <div class="field">
          <div class="field-head">
            <span class="f-label">长休息</span
            ><span class="field-hint">攒够几次后的大歇，1–180 分钟</span>
          </div>
          <div class="stepper long-break-stepper" role="group" aria-label="长休息时长">
            <button
              type="button"
              aria-label="长休息减 5 分钟"
              @click="step('longBreakMin', -5, 1, 180)"
            >
              −5
            </button>
            <button
              type="button"
              aria-label="长休息减 1 分钟"
              @click="step('longBreakMin', -1, 1, 180)"
            >
              −1
            </button>
            <span class="tnum" aria-live="polite">{{ form.longBreakMin }} 分钟</span>
            <button
              type="button"
              aria-label="长休息加 1 分钟"
              @click="step('longBreakMin', 1, 1, 180)"
            >
              ＋1
            </button>
            <button
              type="button"
              aria-label="长休息加 5 分钟"
              @click="step('longBreakMin', 5, 1, 180)"
            >
              ＋5
            </button>
          </div>
          <div class="pill-row">
            <button
              v-for="v in [15, 20, 30]"
              :key="v"
              type="button"
              class="pill"
              :class="{ active: form.longBreakMin === v }"
              @click="setVal('longBreakMin', v)"
            >
              {{ v }} 分钟
            </button>
          </div>
        </div>
        <div class="field">
          <div class="field-head">
            <span class="f-label">每完成几次后长休息</span
            ><span class="field-hint">1–8 次，比如每 4 次专注歇一次大的</span>
          </div>
          <div class="stepper">
            <button type="button" aria-label="次数减 1" @click="step('longBreakEvery', -1, 1, 8)">
              −</button
            ><span class="tnum">{{ form.longBreakEvery }} 次</span
            ><button type="button" aria-label="次数加 1" @click="step('longBreakEvery', 1, 1, 8)">
              ＋
            </button>
          </div>
          <div class="pill-row">
            <button
              v-for="v in [2, 3, 4]"
              :key="v"
              type="button"
              class="pill"
              :class="{ active: form.longBreakEvery === v }"
              @click="setVal('longBreakEvery', v)"
            >
              {{ v }} 次
            </button>
          </div>
        </div>
        <p>休息不计入专注时长；休息结束后等待你手动开始下一次专注。</p>
        <button class="btn btn-primary btn-block" :disabled="saving">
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
  color: var(--sub);
  line-height: 1.6;
}
.field {
  display: grid;
  gap: 10px;
  padding-bottom: 18px;
  border-bottom: 1px solid var(--line);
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
  color: var(--faint);
}
.stepper {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1.5px solid var(--line);
  border-radius: 12px;
  padding: 4px;
  background: #fff;
  justify-self: start;
}
.stepper button {
  width: 38px;
  height: 38px;
  border: none;
  border-radius: 9px;
  background: #f1f4fa;
  color: var(--primary);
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
.long-break-stepper {
  display: grid;
  width: min(100%, 280px);
  box-sizing: border-box;
  grid-template-columns: 1fr 1fr minmax(70px, 2fr) 1fr 1fr;
  min-width: 0;
}
.long-break-stepper button {
  width: 100%;
  min-width: 0;
  padding: 0;
  font-size: 15px;
}
.long-break-stepper span {
  min-width: 0;
  white-space: nowrap;
}
.pill-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
</style>
