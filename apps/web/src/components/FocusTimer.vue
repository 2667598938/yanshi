<script setup lang="ts">
import { computed } from 'vue'
import {
  CUSTOM_MINUTES_MAX,
  CUSTOM_MINUTES_MIN,
  useFocusStore,
  type FocusMode,
} from '../stores/focus'

/**
 * 专注计时器视图（PLAN-05）：番茄钟（25 分钟专注 + 5 分钟休息）、自定义倒计时、
 * 正计时。全部状态在 focus store（时间戳基准、跨路由、刷新可恢复），
 * 组件只做展示与操作入口——不在组件里累计秒数，也就没有父子状态不同步的旧缺陷。
 */
const props = defineProps<{ disabled?: boolean }>()
const focus = useFocusStore()

const modes: { key: FocusMode; text: string }[] = [
  { key: 'pomodoro', text: '番茄钟' },
  { key: 'countdown', text: '倒计时' },
  { key: 'stopwatch', text: '正计时' },
]

const display = computed(() => {
  const total =
    focus.mode === 'stopwatch' ? focus.displaySeconds : focus.remainingSeconds
  const minutes = Math.floor(total / 60)
  const seconds = total % 60
  return `${String(minutes).padStart(2, '0')}:${String(seconds).padStart(2, '0')}`
})

const hasSegment = computed(() => focus.segmentId !== '' && (focus.running || focus.displaySeconds > 0))

function onStart() {
  focus.start()
}

/** 手动结束当前段：专注/倒计时/正计时生成精确到秒的证据；休息段直接结束。 */
function onEndSegment() {
  focus.endSegment()
}

function onCustomInput(event: Event) {
  const raw = (event.target as HTMLInputElement).value
  if (raw.trim() === '') {
    focus.setCustomMinutes(NaN)
    return
  }
  focus.setCustomMinutes(Number(raw))
}

const evidenceText = computed(() => {
  const e = focus.evidence
  if (!e) return ''
  const minutes = Math.floor(e.seconds / 60)
  const seconds = e.seconds % 60
  const head = e.mode === 'pomodoro' ? '本段专注' : e.mode === 'countdown' ? '本段倒计时' : '本段正计时'
  return `${head} ${minutes} 分 ${seconds} 秒（${e.seconds} 秒）`
})
</script>

<template>
  <div class="timer">
    <div class="timer-modes" role="tablist" aria-label="计时模式">
      <button
        v-for="item in modes"
        :key="item.key"
        class="timer-mode"
        :class="{ active: focus.mode === item.key }"
        type="button"
        role="tab"
        :aria-selected="focus.mode === item.key"
        :disabled="props.disabled || focus.running"
        @click="focus.switchMode(item.key)"
      >
        {{ item.text }}
      </button>
    </div>

    <p class="timer-label">
      {{ focus.label
      }}{{
        focus.mode === 'pomodoro'
          ? focus.pomodoroPhase === 'focus'
            ? '（25 分钟，结束后自动进入 5 分钟休息）'
            : '（5 分钟，结束后回到专注）'
          : ''
      }}
      <template v-if="focus.mode === 'pomodoro' && focus.cycles > 0"> · 已完成 {{ focus.cycles }} 轮</template>
    </p>
    <p class="timer-display" role="timer" aria-live="off">{{ display }}</p>

    <div class="timer-track" aria-hidden="true">
      <span class="timer-fill" :style="{ width: focus.progress + '%' }"></span>
    </div>

    <label v-if="focus.mode === 'countdown'" class="timer-custom">
      <span class="field-label">倒计时长（分钟，{{ CUSTOM_MINUTES_MIN }}–{{ CUSTOM_MINUTES_MAX }} 整数）</span>
      <input
        class="input"
        type="number"
        :min="CUSTOM_MINUTES_MIN"
        :max="CUSTOM_MINUTES_MAX"
        step="1"
        :value="focus.customMinutes"
        :disabled="focus.running"
        :aria-invalid="focus.customMinutesError ? 'true' : 'false'"
        @input="onCustomInput"
      />
      <span v-if="focus.customMinutesError" class="timer-error" role="alert">{{ focus.customMinutesError }}</span>
    </label>

    <div class="timer-actions">
      <button
        v-if="!focus.running"
        class="btn btn-primary"
        type="button"
        :disabled="props.disabled || (focus.mode === 'countdown' && !!focus.customMinutesError)"
        @click="onStart"
      >
        {{ focus.displaySeconds > 0 ? '继续' : '开始' }}
      </button>
      <button v-else class="btn btn-ghost" type="button" @click="focus.pause()">暂停</button>
      <button
        v-if="hasSegment"
        class="btn btn-ghost"
        type="button"
        :disabled="props.disabled"
        @click="onEndSegment"
      >
        结束本段
      </button>
      <button
        v-if="focus.mode === 'pomodoro' && focus.pomodoroPhase === 'break'"
        class="btn btn-ghost"
        type="button"
        :disabled="props.disabled"
        @click="focus.skipBreak()"
      >
        跳过休息
      </button>
      <button
        class="btn btn-ghost"
        type="button"
        :disabled="props.disabled || (!focus.running && focus.displaySeconds === 0)"
        @click="focus.reset()"
      >
        重置
      </button>
    </div>

    <p v-if="focus.evidence" class="timer-finished">
      {{ evidenceText }}，尚未记录到任务。完成任务时可一键使用这段精确秒数；
      <button class="link-like" type="button" @click="focus.discardEvidence()">丢弃</button>。
      开始并结束新一段会替换这条证据。
    </p>
    <p v-else class="timer-note">
      计时器不会自动写入学习记录；计时按真实经过时间累计（后台、休眠、刷新都不少计），
      完成一段后请在任务上使用这段精确秒数，或手动申报分钟数。
    </p>
  </div>
</template>
