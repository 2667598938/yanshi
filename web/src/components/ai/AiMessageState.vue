<script setup>
import { computed } from 'vue'
import {
  AlertTriangle,
  CheckCircle2,
  CornerDownRight,
  Loader2,
  PauseCircle,
  RotateCcw,
  Scissors,
  Square,
} from 'lucide-vue-next'

const STATE_ALIASES = {
  waiting: 'waiting',
  thinking: 'waiting',
  pending: 'waiting',
  streaming: 'streaming',
  generating: 'streaming',
  delivering: 'streaming',
  completed: 'completed',
  done: 'completed',
  truncated: 'truncated',
  length: 'truncated',
  stopped: 'stopped',
  aborted: 'stopped',
  cancelled: 'stopped',
  failed: 'failed',
  error: 'failed',
}

const STATE_META = {
  waiting: {
    label: '等待首字',
    defaultDetail: '正在连接已授权模型…',
    icon: Loader2,
    pulse: true,
    tone: 'waiting',
  },
  streaming: {
    label: '生成中',
    defaultDetail: '正在流式输出内容',
    icon: Loader2,
    pulse: true,
    tone: 'streaming',
  },
  completed: {
    label: '已完成',
    defaultDetail: '',
    icon: CheckCircle2,
    pulse: false,
    tone: 'completed',
  },
  truncated: {
    label: '已截断',
    defaultDetail: '已达到单次输出上限，可继续生成剩余内容',
    icon: Scissors,
    pulse: false,
    tone: 'truncated',
  },
  stopped: {
    label: '已停止',
    defaultDetail: '已保留当前已生成的内容',
    icon: PauseCircle,
    pulse: false,
    tone: 'stopped',
  },
  failed: {
    label: '失败',
    defaultDetail: '本次请求未能完成，请重试',
    icon: AlertTriangle,
    pulse: false,
    tone: 'failed',
  },
}

const props = defineProps({
  state: { type: String, default: 'completed' },
  detail: { type: String, default: '' },
  modelName: { type: String, default: '' },
  tokenCount: { type: Number, default: null },
  latencyMs: { type: Number, default: null },
  allowContinue: { type: Boolean, default: true },
  allowRetry: { type: Boolean, default: true },
  allowStop: { type: Boolean, default: false },
  busy: { type: Boolean, default: false },
  theme: { type: String, default: '' },
})

const emit = defineEmits(['continue', 'retry', 'stop'])

const normalizedState = computed(
  () => STATE_ALIASES[String(props.state || '').toLowerCase()] || 'completed',
)
const meta = computed(() => STATE_META[normalizedState.value])
const displayDetail = computed(() => props.detail || meta.value.defaultDetail)

const showContinue = computed(
  () =>
    props.allowContinue &&
    (normalizedState.value === 'truncated' || normalizedState.value === 'stopped'),
)
const showRetry = computed(() => props.allowRetry && normalizedState.value === 'failed')
const showStop = computed(
  () =>
    props.allowStop &&
    (normalizedState.value === 'waiting' || normalizedState.value === 'streaming'),
)

const metricText = computed(() => {
  const parts = []
  if (props.modelName) parts.push(props.modelName)
  if (typeof props.tokenCount === 'number' && props.tokenCount > 0)
    parts.push(`${props.tokenCount} tokens`)
  if (typeof props.latencyMs === 'number' && props.latencyMs > 0)
    parts.push(`${(props.latencyMs / 1000).toFixed(1)}s`)
  return parts.join(' · ')
})
</script>

<template>
  <div
    class="ai-ctrl-root ai-msg-state"
    :class="[`state-${meta.tone}`, theme ? `theme-${theme}` : '']"
    :data-state="normalizedState"
    :role="normalizedState === 'failed' ? 'alert' : 'status'"
    aria-live="polite"
  >
    <span class="ai-msg-state-badge">
      <span v-if="meta.pulse" class="ai-msg-state-pulse" aria-hidden="true"></span>
      <component v-else :is="meta.icon" :size="14" aria-hidden="true" />
      <span>{{ meta.label }}</span>
    </span>

    <span v-if="displayDetail" class="ai-msg-state-detail">{{ displayDetail }}</span>
    <span v-if="metricText" class="ai-msg-state-metrics">{{ metricText }}</span>

    <div v-if="showContinue || showRetry || showStop" class="ai-msg-state-actions">
      <button
        v-if="showStop"
        type="button"
        class="ai-msg-state-btn"
        :disabled="busy"
        @click="emit('stop')"
      >
        <Square :size="12" aria-hidden="true" />
        <span>停止</span>
      </button>

      <button
        v-if="showContinue"
        type="button"
        class="ai-msg-state-btn is-primary"
        :disabled="busy"
        @click="emit('continue')"
      >
        <CornerDownRight :size="13" aria-hidden="true" />
        <span>继续回答</span>
      </button>

      <button
        v-if="showRetry"
        type="button"
        class="ai-msg-state-btn"
        :disabled="busy"
        @click="emit('retry')"
      >
        <RotateCcw :size="13" aria-hidden="true" />
        <span>重试</span>
      </button>
    </div>
  </div>
</template>

<style src="../../assets/styles/ai-controls.css"></style>
