<script setup>
import { computed, onMounted, ref } from 'vue'
import { Copy, ExternalLink, QrCode, Clock, Headphones } from 'lucide-vue-next'
import { operationApi } from '../api'
import BlobImage from './BlobImage.vue'
import { useToast } from '../composables/useToast'

const props = defineProps({
  placement: { type: String, default: 'me' },
  title: { type: String, default: '官方联系方式' },
  compact: { type: Boolean, default: false },
  items: { type: Array, default: null },
})

const { toast } = useToast()
const contacts = ref([])
const loading = ref(true)
const openQr = ref('')

const source = computed(() => props.items ?? contacts.value)
const visible = computed(() => source.value.filter((item) => item.active !== false))

function categoryText(value) {
  return (
    {
      official_customer: '官方客服',
      business: '商务合作',
      technical: '技术支持',
      community: '官方社群',
    }[value] || '官方联系'
  )
}

async function copy(value) {
  if (!value) return
  try {
    await navigator.clipboard.writeText(value)
    toast('已复制')
  } catch {
    toast('复制失败，请手动选择')
  }
}

function externalLink(item) {
  if (item.channel !== 'custom') return ''
  const value = (item.account || '').trim()
  return /^https?:\/\//i.test(value) ? value : ''
}

onMounted(async () => {
  if (props.items) {
    loading.value = false
    return
  }
  try {
    contacts.value = await operationApi.contacts(props.placement)
  } catch {
    contacts.value = []
  } finally {
    loading.value = false
  }
})
</script>

<template>
  <div v-if="loading || visible.length" class="ub-card contacts-block" :class="{ compact }">
    <div class="contacts-head">
      <Headphones :size="17" />
      <span>{{ title }}</span>
    </div>
    <div v-if="loading" class="contacts-empty">读取中…</div>
    <div v-else class="contact-list">
      <div v-for="item in visible" :key="item.id" class="contact-row">
        <div class="contact-main">
          <div class="contact-title">
            <span>{{ item.name }}</span>
            <em class="ub-tag ub-tag--blue">{{ categoryText(item.category) }}</em>
          </div>
          <div v-if="item.contact_name" class="contact-sub">{{ item.contact_name }}</div>
          <div v-if="item.account" class="contact-account">{{ item.account }}</div>
          <div v-if="item.note" class="contact-note">{{ item.note }}</div>
          <div v-if="item.service_hours" class="contact-hours">
            <Clock :size="13" />{{ item.service_hours }}
          </div>
        </div>
        <div class="contact-actions">
          <button
            v-if="item.account && !externalLink(item)"
            class="ub-icon-btn ic-btn"
            title="复制"
            @click="copy(item.account)"
          >
            <Copy :size="15" />
          </button>
          <a
            v-if="externalLink(item)"
            class="ub-icon-btn ic-btn"
            :href="externalLink(item)"
            target="_blank"
            rel="noopener noreferrer"
            title="打开链接"
          >
            <ExternalLink :size="15" />
          </a>
          <button
            v-if="item.qr_key"
            class="ub-icon-btn ic-btn"
            title="查看二维码"
            @click="openQr = openQr === item.qr_key ? '' : item.qr_key"
          >
            <QrCode :size="15" />
          </button>
        </div>
        <div v-if="item.qr_key && openQr === item.qr_key" class="qr-wrap">
          <BlobImage :src="item.qr_key" :alt="`${item.name}二维码`" class="qr-img" />
          <span>长按或截图保存二维码</span>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
/* Unbound C 组：官方联系方式（仅 C 组页面使用） */
.contacts-block {
  margin-top: 18px;
}
.contacts-block.compact {
  margin-top: 12px;
}
.contacts-head {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: 16px;
  font-weight: 650;
  letter-spacing: -0.02em;
  color: var(--ub-ink);
  margin-bottom: 8px;
}
.contacts-head svg {
  color: var(--ub-link);
}
.contacts-empty {
  color: var(--ub-faint);
  font-size: 13px;
  padding: 8px 0;
}
.contact-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.contact-row {
  position: relative;
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  padding: 12px 0;
  border-top: 1px solid var(--ub-hairline);
}
.contact-row:first-child {
  border-top: none;
}
.contact-main {
  flex: 1;
  min-width: 0;
}
.contact-title {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
  font-size: 15px;
  font-weight: 650;
  color: var(--ub-ink);
}
.contact-title em {
  font-style: normal;
}
.contact-sub,
.contact-note,
.contact-hours {
  font-size: 13px;
  color: var(--ub-sub);
  margin-top: 3px;
}
.contact-account {
  margin-top: 4px;
  font-size: 13px;
  color: var(--ub-ink);
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  word-break: break-all;
}
.contact-hours {
  display: flex;
  align-items: center;
  gap: 4px;
  color: var(--ub-faint);
}
.contact-actions {
  display: flex;
  gap: 6px;
  align-items: flex-start;
}
.qr-wrap {
  flex-basis: 100%;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding-top: 8px;
}
.qr-img {
  width: 180px;
  height: 180px;
  object-fit: contain;
  border-radius: 12px;
  border: 1px solid var(--ub-hairline);
}
.qr-wrap span {
  font-size: 12px;
  color: var(--ub-faint);
}
.contacts-block :is(button, a):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
@media (prefers-reduced-motion: reduce) {
  .contacts-block :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
</style>
