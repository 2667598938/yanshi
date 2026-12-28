<script setup>
import { computed, onMounted, ref } from 'vue'
import { Copy, ExternalLink, QrCode, Clock, Headphones } from 'lucide-vue-next'
import { operationApi } from '../../../api'
import BlobImage from '../../../shared/ui/BlobImage.vue'
import { useToast } from '../../../shared/composables/useToast'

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
  <div v-if="loading || visible.length" class="contacts-block" :class="{ compact }">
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
            <em>{{ categoryText(item.category) }}</em>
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
            class="ic-btn"
            title="复制"
            @click="copy(item.account)"
          >
            <Copy :size="15" />
          </button>
          <a
            v-if="externalLink(item)"
            class="ic-btn"
            :href="externalLink(item)"
            target="_blank"
            rel="noopener noreferrer"
            title="打开链接"
          >
            <ExternalLink :size="15" />
          </a>
          <button
            v-if="item.qr_key"
            class="ic-btn"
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
.contacts-block {
  margin-top: 18px;
  border: 1px solid var(--line, #e5e7eb);
  border-radius: 14px;
  background: var(--card, #fff);
  padding: 14px 16px;
}
.contacts-block.compact {
  margin-top: 12px;
}
.contacts-head {
  display: flex;
  align-items: center;
  gap: 7px;
  font-weight: 600;
  color: var(--text, #1f2937);
  margin-bottom: 8px;
}
.contacts-empty {
  color: var(--muted, #6b7280);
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
  gap: 10px;
  padding: 10px 0;
  border-top: 1px dashed var(--line, #e5e7eb);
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
  font-size: 14px;
  font-weight: 600;
}
.contact-title em {
  font-style: normal;
  font-size: 11px;
  color: var(--accent, #7c3aed);
  background: color-mix(in srgb, var(--accent, #7c3aed) 10%, transparent);
  padding: 1px 6px;
  border-radius: 999px;
}
.contact-sub,
.contact-note,
.contact-hours {
  font-size: 12px;
  color: var(--muted, #6b7280);
  margin-top: 3px;
}
.contact-account {
  margin-top: 4px;
  font-size: 13px;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  word-break: break-all;
}
.contact-hours {
  display: flex;
  align-items: center;
  gap: 4px;
}
.contact-actions {
  display: flex;
  gap: 6px;
  align-items: flex-start;
}
.ic-btn {
  border: 1px solid var(--line, #e5e7eb);
  background: var(--bg, #f9fafb);
  color: var(--text, #374151);
  width: 30px;
  height: 30px;
  border-radius: 8px;
  display: grid;
  place-items: center;
  cursor: pointer;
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
  border-radius: 10px;
  border: 1px solid var(--line, #e5e7eb);
}
.qr-wrap span {
  font-size: 11px;
  color: var(--muted, #6b7280);
}
</style>
