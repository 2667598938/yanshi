<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import { Camera, Globe, Image, Mic, Paperclip, Plus, X } from 'lucide-vue-next'

const props = defineProps({
  capabilities: {
    type: Object,
    default: () => ({}),
  },
  cameraAvailable: { type: Boolean, default: undefined },
  albumAvailable: { type: Boolean, default: undefined },
  fileAvailable: { type: Boolean, default: undefined },
  voiceAvailable: { type: Boolean, default: undefined },
  searchAvailable: { type: Boolean, default: undefined },
  searchActive: { type: Boolean, default: false },
  voiceActive: { type: Boolean, default: false },
  attachmentCount: { type: Number, default: 0 },
  maxAttachments: { type: Number, default: 4 },
  disabled: { type: Boolean, default: false },
  placement: { type: String, default: 'top' },
  align: { type: String, default: 'start' },
  theme: { type: String, default: '' },
})

const emit = defineEmits([
  'capture-photo',
  'pick-album',
  'pick-file',
  'toggle-voice',
  'toggle-search',
  'action',
  'open-change',
])

const open = ref(false)
const rootEl = ref(null)
const triggerEl = ref(null)

function resolveCap(explicit, key) {
  if (typeof explicit === 'boolean') return explicit
  return Boolean(props.capabilities?.[key])
}

const availableItems = computed(() => {
  const imageSlotsFull = props.maxAttachments > 0 && props.attachmentCount >= props.maxAttachments
  const items = [
    {
      key: 'camera',
      available: resolveCap(props.cameraAvailable, 'camera'),
      label: '拍照',
      sub: imageSlotsFull ? `已达上限 ${props.maxAttachments} 张` : '拍摄题目或笔记图片',
      icon: Camera,
      active: false,
      itemDisabled: imageSlotsFull,
      eventName: 'capture-photo',
    },
    {
      key: 'album',
      available: resolveCap(props.albumAvailable, 'album'),
      label: '相册',
      sub: imageSlotsFull ? `已达上限 ${props.maxAttachments} 张` : '从本地相册选择图片',
      icon: Image,
      active: false,
      itemDisabled: imageSlotsFull,
      eventName: 'pick-album',
    },
    {
      key: 'file',
      available: resolveCap(props.fileAvailable, 'file'),
      label: '文件',
      sub: '上传文档或资料附件',
      icon: Paperclip,
      active: false,
      itemDisabled: false,
      eventName: 'pick-file',
    },
    {
      key: 'voice',
      available: resolveCap(props.voiceAvailable, 'voice'),
      label: '语音',
      sub: props.voiceActive ? '点击结束语音输入' : '语音输入题目或复盘',
      icon: Mic,
      active: props.voiceActive,
      stateLabel: props.voiceActive ? '录音中' : '',
      itemDisabled: false,
      eventName: 'toggle-voice',
    },
    {
      key: 'search',
      available: resolveCap(props.searchAvailable, 'search'),
      label: '联网搜索',
      sub: props.searchActive ? '发送时将检索公开资料' : '开启后结合联网结果回答',
      icon: Globe,
      active: props.searchActive,
      stateLabel: props.searchActive ? '已开启' : '未开启',
      itemDisabled: false,
      eventName: 'toggle-search',
    },
  ]
  return items.filter((item) => item.available)
})

const hasAnyCapability = computed(() => availableItems.value.length > 0)
const activeBadgeCount = computed(() => {
  let count = Number(props.attachmentCount) || 0
  if (props.searchActive && resolveCap(props.searchAvailable, 'search')) count += 1
  if (props.voiceActive && resolveCap(props.voiceAvailable, 'voice')) count += 1
  return count
})

function setOpen(next) {
  if ((props.disabled || !hasAnyCapability.value) && next) return
  if (open.value === next) return
  open.value = next
  if (next)
    window.dispatchEvent(new CustomEvent('yanshi:ai-popover-open', { detail: rootEl.value }))
  emit('open-change', next)
}

function toggle() {
  setOpen(!open.value)
}

function onSelectItem(item) {
  if (props.disabled || item.itemDisabled) return
  emit(item.eventName, item.key)
  emit('action', item.key)
  if (item.key !== 'search') {
    setOpen(false)
    triggerEl.value?.focus()
  }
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
    v-if="hasAnyCapability"
    ref="rootEl"
    class="ai-ctrl-root ai-attachment-menu"
    :class="theme ? `theme-${theme}` : ''"
    @keydown="onKeydown"
  >
    <button
      ref="triggerEl"
      type="button"
      class="ai-ctrl-icon-trigger"
      :class="{ 'has-active': open || activeBadgeCount > 0 }"
      aria-haspopup="menu"
      :aria-expanded="open ? 'true' : 'false'"
      aria-label="添加输入能力与附件"
      :disabled="disabled"
      @click="toggle"
    >
      <X v-if="open" :size="17" aria-hidden="true" />
      <Plus v-else :size="18" aria-hidden="true" />
      <span v-if="activeBadgeCount > 0" class="ai-ctrl-dot-count">{{ activeBadgeCount }}</span>
    </button>

    <div v-if="open" class="ai-ctrl-backdrop" aria-hidden="true" @click="setOpen(false)" />

    <div
      v-if="open"
      class="ai-ctrl-popover"
      :class="[`place-${placement}`, `align-${align}`]"
      role="menu"
      aria-label="可用输入能力"
    >
      <div class="ai-ctrl-popover-head">
        <span class="ai-ctrl-popover-title">输入与附件</span>
        <span v-if="attachmentCount > 0" class="ai-ctrl-popover-meta"
          >{{ attachmentCount }}/{{ maxAttachments }}</span
        >
      </div>

      <div class="ai-attach-grid">
        <button
          v-for="(item, idx) in availableItems"
          :key="item.key"
          type="button"
          role="menuitem"
          class="ai-attach-item"
          :class="{
            'is-active': item.active,
            'has-divider': idx > 0 && item.key === 'search',
          }"
          :data-capability="item.key"
          :aria-pressed="
            item.key === 'search' || item.key === 'voice'
              ? item.active
                ? 'true'
                : 'false'
              : undefined
          "
          :disabled="disabled || item.itemDisabled"
          @click="onSelectItem(item)"
        >
          <span class="ai-attach-ic" aria-hidden="true">
            <component :is="item.icon" :size="15" />
          </span>
          <span class="ai-attach-copy">
            <span class="ai-attach-label">{{ item.label }}</span>
            <span class="ai-attach-sub">{{ item.sub }}</span>
          </span>
          <span v-if="item.key === 'search'" class="ai-attach-switch" aria-hidden="true"></span>
          <span v-if="item.stateLabel" class="ai-attach-state">{{ item.stateLabel }}</span>
        </button>
      </div>
    </div>
  </div>
</template>

<style src="../../assets/styles/ai-controls.css"></style>
