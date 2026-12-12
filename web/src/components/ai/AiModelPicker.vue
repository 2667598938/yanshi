<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  AlertCircle,
  Brain,
  Check,
  ChevronDown,
  Cpu,
  Eye,
  Globe,
  MessageSquareText,
  Sparkles,
  Wrench,
} from 'lucide-vue-next'

const CAPABILITY_META = {
  text: { label: '文本对话', icon: MessageSquareText },
  vision: { label: '图片理解', icon: Eye },
  tools: { label: '学习工具', icon: Wrench },
  reasoning: { label: '深度推理', icon: Brain },
  search: { label: '联网检索', icon: Globe },
}

const props = defineProps({
  models: { type: Array, default: () => [] },
  modelValue: { type: String, default: 'auto' },
  autoOption: { type: Boolean, default: true },
  autoLabel: { type: String, default: '自动选择' },
  autoDescription: { type: String, default: '按当前对话能力与平台可用路由自动匹配' },
  defaultModelId: { type: String, default: '' },
  disabled: { type: Boolean, default: false },
  loading: { type: Boolean, default: false },
  placement: { type: String, default: 'top' },
  align: { type: String, default: 'start' },
  theme: { type: String, default: '' },
  emptyText: { type: String, default: '暂无已授权模型，请联系管理员发布或分配' },
})

const emit = defineEmits(['update:modelValue', 'select', 'open-change'])

const open = ref(false)
const rootEl = ref(null)
const triggerEl = ref(null)

const normalizedModels = computed(() =>
  (props.models || []).map((item) => {
    // Generic picker inputs may contain supplier declarations rather than verified results.
    const verified = Array.isArray(item.verified_capabilities)
    const rawCaps = verified ? item.verified_capabilities : []
    const capabilities = [
      ...new Set(
        rawCaps.map((c) => String(c || '').toLowerCase()).filter((c) => CAPABILITY_META[c]),
      ),
    ]
    const reason = item.unavailableReason || item.unavailable_reason || item.blockedReason || ''
    const statusBlocked = item.status && item.status !== 'published' ? '模型当前未发布' : ''
    const available =
      item.available !== false && item.disabled !== true && !reason && !statusBlocked
    return {
      ...item,
      verified,
      capabilities,
      available,
      unavailableReason: reason || statusBlocked || (!available ? '当前不可用' : ''),
    }
  }),
)

const isAutoSelected = computed(
  () => props.autoOption && (!props.modelValue || props.modelValue === 'auto'),
)

const activeModel = computed(() => {
  if (isAutoSelected.value) {
    if (props.defaultModelId) {
      return normalizedModels.value.find((m) => m.id === props.defaultModelId) || null
    }
    return null
  }
  return normalizedModels.value.find((m) => m.id === props.modelValue) || null
})

const triggerLabel = computed(() => {
  if (props.loading) return '加载模型中…'
  if (isAutoSelected.value) return props.autoLabel
  return activeModel.value?.name || '选择模型'
})

const triggerBadge = computed(() => {
  if (isAutoSelected.value && activeModel.value?.name) return activeModel.value.name
  if (!isAutoSelected.value && activeModel.value?.capabilities?.includes('vision')) return '视觉'
  return ''
})

const availableCount = computed(() => normalizedModels.value.filter((m) => m.available).length)

function setOpen(next) {
  if (props.disabled && next) return
  if (open.value === next) return
  open.value = next
  if (next)
    window.dispatchEvent(new CustomEvent('yanshi:ai-popover-open', { detail: rootEl.value }))
  emit('open-change', next)
}

function toggle() {
  setOpen(!open.value)
}

function chooseAuto() {
  if (props.disabled) return
  emit('update:modelValue', 'auto')
  emit('select', { id: 'auto', auto: true, model: activeModel.value })
  setOpen(false)
  triggerEl.value?.focus()
}

function chooseModel(model) {
  if (props.disabled || !model.available) return
  emit('update:modelValue', model.id)
  emit('select', { id: model.id, auto: false, model })
  setOpen(false)
  triggerEl.value?.focus()
}

function onKeydown(event) {
  if (event.key === 'Escape' && open.value) {
    event.stopPropagation()
    setOpen(false)
    triggerEl.value?.focus()
  }
}

function onDocPointerDown(event) {
  if (!open.value) return
  if (rootEl.value && !rootEl.value.contains(event.target)) {
    setOpen(false)
  }
}

function onSiblingOpen(event) {
  if (open.value && event.detail !== rootEl.value) setOpen(false)
}

onMounted(() => {
  document.addEventListener('pointerdown', onDocPointerDown)
  window.addEventListener('yanshi:ai-popover-open', onSiblingOpen)
})
onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', onDocPointerDown)
  window.removeEventListener('yanshi:ai-popover-open', onSiblingOpen)
})
</script>

<template>
  <div
    ref="rootEl"
    class="ai-ctrl-root ai-model-picker"
    :class="theme ? `theme-${theme}` : ''"
    @keydown="onKeydown"
  >
    <button
      ref="triggerEl"
      type="button"
      class="ai-ctrl-trigger"
      aria-haspopup="listbox"
      :aria-expanded="open ? 'true' : 'false'"
      :aria-label="`当前模型：${triggerLabel}`"
      :disabled="disabled"
      @click="toggle"
    >
      <Sparkles v-if="isAutoSelected" :size="14" class="ai-ctrl-trigger-icon" aria-hidden="true" />
      <Cpu v-else :size="14" class="ai-ctrl-trigger-icon" aria-hidden="true" />
      <span class="ai-ctrl-trigger-label">{{ triggerLabel }}</span>
      <span v-if="triggerBadge" class="ai-ctrl-trigger-badge">{{ triggerBadge }}</span>
      <ChevronDown
        :size="14"
        class="ai-ctrl-chevron"
        :class="{ 'is-open': open }"
        aria-hidden="true"
      />
    </button>

    <div v-if="open" class="ai-ctrl-backdrop" aria-hidden="true" @click="setOpen(false)" />

    <div
      v-if="open"
      class="ai-ctrl-popover"
      :class="[`place-${placement}`, `align-${align}`]"
      role="listbox"
      aria-label="选择 AI 模型"
    >
      <div class="ai-ctrl-popover-head">
        <span class="ai-ctrl-popover-title">已授权模型</span>
        <span class="ai-ctrl-popover-meta"
          >{{ availableCount }} / {{ normalizedModels.length }} 可用</span
        >
      </div>

      <div class="ai-ctrl-list">
        <button
          v-if="autoOption"
          type="button"
          role="option"
          class="ai-model-option"
          :class="{ 'is-selected': isAutoSelected }"
          :aria-selected="isAutoSelected ? 'true' : 'false'"
          @click="chooseAuto"
        >
          <span class="ai-model-glyph is-auto" aria-hidden="true">
            <Sparkles :size="15" />
          </span>
          <div class="ai-model-main">
            <div class="ai-model-title-row">
              <span class="ai-model-name">{{ autoLabel }}</span>
              <span v-if="activeModel?.name && isAutoSelected" class="ai-model-tag"
                >默认 {{ activeModel.name }}</span
              >
            </div>
            <div class="ai-model-desc">{{ autoDescription }}</div>
          </div>
          <span class="ai-model-check" aria-hidden="true">
            <Check v-if="isAutoSelected" :size="12" :stroke-width="2.6" />
          </span>
        </button>

        <div v-if="!normalizedModels.length" class="ai-ctrl-empty" role="status">
          {{ emptyText }}
        </div>

        <button
          v-for="m in normalizedModels"
          :key="m.id"
          type="button"
          role="option"
          class="ai-model-option"
          :class="{
            'is-selected': !isAutoSelected && modelValue === m.id,
            'is-unavailable': !m.available,
          }"
          :aria-selected="!isAutoSelected && modelValue === m.id ? 'true' : 'false'"
          :aria-disabled="!m.available ? 'true' : 'false'"
          :disabled="!m.available"
          @click="chooseModel(m)"
        >
          <span class="ai-model-glyph" aria-hidden="true">
            <Cpu :size="15" />
          </span>
          <div class="ai-model-main">
            <div class="ai-model-title-row">
              <span class="ai-model-name">{{ m.name }}</span>
              <span v-if="m.id === defaultModelId" class="ai-model-tag">默认</span>
              <span v-if="m.badge" class="ai-model-tag">{{ m.badge }}</span>
            </div>

            <div v-if="m.description" class="ai-model-desc">{{ m.description }}</div>

            <div v-if="m.capabilities.length" class="ai-model-caps" aria-label="模型能力">
              <span v-for="cap in m.capabilities" :key="cap" class="ai-cap-chip">
                <component :is="CAPABILITY_META[cap].icon" :size="11" aria-hidden="true" />
                {{ CAPABILITY_META[cap].label }}
              </span>
            </div>

            <div v-if="!m.verified" class="ai-model-desc">能力待核验</div>

            <div v-if="!m.available" class="ai-model-reason" role="note">
              <AlertCircle :size="12" aria-hidden="true" />
              <span>{{ m.unavailableReason }}</span>
            </div>
          </div>

          <span class="ai-model-check" aria-hidden="true">
            <Check v-if="!isAutoSelected && modelValue === m.id" :size="12" :stroke-width="2.6" />
          </span>
        </button>
      </div>
    </div>
  </div>
</template>

<style src="../../assets/styles/ai-controls.css"></style>
