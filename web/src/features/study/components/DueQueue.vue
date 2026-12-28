<script setup>
import { onBeforeUnmount, ref, watch } from 'vue'
import { http } from '../../../platform/http/client'
import { localAccountScope } from '../../../platform/db'
import { syncNow, waitForSync } from '../../../platform/sync/engine'
import { useAuthStore } from '../../account/stores/auth'
import CardPractice from './CardPractice.vue'

const props = defineProps({ reviewing: Boolean })
const emit = defineEmits(['open'])
const page = ref(null)
const active = ref(null)
const error = ref('')
const busy = ref(false)
const auth = useAuthStore()
watch(
  () => auth.user?.id,
  () => {
    account = null
    active.value = null
    collapse()
  },
  { flush: 'sync' },
)
let account
let live = true
const valid = () => live && account?.isCurrent()
onBeforeUnmount(() => {
  live = false
})
watch(
  () => props.reviewing,
  (open) => {
    if (!open && page.value && !active.value && valid()) load()
  },
)

function collapse() {
  page.value = null
  error.value = ''
}

async function load(after) {
  if (busy.value) return
  if (!account) account = localAccountScope()
  if (!valid()) return
  busy.value = true
  error.value = ''
  active.value = page.value = null
  try {
    const result = await http.get('/v3/reviews/due', { query: after ? { after } : {} })
    if (valid()) page.value = result
  } catch (e) {
    if (valid()) error.value = e.message || '暂时无法读取到期列表，请联网重试。'
  } finally {
    busy.value = false
  }
}

async function open(item) {
  if (busy.value || !valid()) return
  error.value = ''
  if (item.kind === 'cloze') {
    active.value = item
    return
  }
  busy.value = true
  try {
    await waitForSync()
    if (!valid()) return
    if (!(await syncNow())) throw new Error('请先联网同步错题。')
    if (!valid()) return
    const db = account.db
    const latest = await db.mistakes.get(item.id)
    if (
      latest?._rev !== item.revision ||
      (await db.outbox.where('recordId').equals(item.id).first()) ||
      (await db.syncMeta.get('conflict:' + item.id))
    )
      throw new Error('错题版本已变化或存在未同步修改，请核对后刷新。')
    if (valid()) emit('open', latest)
  } catch (e) {
    if (valid()) error.value = e.message || '暂时无法核对错题。'
  } finally {
    busy.value = false
  }
}
const beijing = new Intl.DateTimeFormat('zh-CN', {
  timeZone: 'Asia/Shanghai',
  month: 'numeric',
  day: 'numeric',
  hour: '2-digit',
  minute: '2-digit',
  hourCycle: 'h23',
})
</script>
<template>
  <section class="due-queue" aria-label="到期复习">
    <template v-if="active">
      <button type="button" class="btn btn-ghost" @click="load()">返回并刷新到期列表</button>
      <p class="prompt">{{ active.question }}</p>
      <CardPractice :key="active.occurrence" :card="active" />
    </template>
    <template v-else>
      <div class="queue-tools">
        <button type="button" class="btn btn-ghost" :disabled="busy" @click="load()">
          {{ busy ? '正在核对…' : page ? '刷新到期列表' : '一起复习错题和背诵卡' }}
        </button>
        <button v-if="page" class="btn btn-ghost" type="button" :disabled="busy" @click="collapse">
          收起
        </button>
      </div>
      <p v-if="page" class="queue-summary">
        {{ page.total ? '共 ' + page.total + ' 项到期 · 北京时间' : '当前没有到期的错题或背诵卡' }}
      </p>
      <p v-if="error" role="alert">{{ error }}</p>
      <button
        v-for="item in page?.items"
        :key="item.kind + ':' + item.id"
        type="button"
        class="queue-row"
        :disabled="busy"
        @click="open(item)"
      >
        <span
          >{{ item.kind === 'cloze' ? '背诵卡' : '错题' }} · {{ beijing.format(item.due_at) }}</span
        >
        <strong>{{ item.question || '查看图片题' }}</strong>
      </button>
      <button
        v-if="page?.next"
        class="btn btn-ghost"
        type="button"
        :disabled="busy"
        @click="load(page.next)"
      >
        下一页
      </button>
    </template>
  </section>
</template>
<style scoped>
.due-queue {
  margin: 12px 0;
  min-width: 0;
  display: grid;
  gap: 8px;
}
.queue-tools {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.queue-summary,
.queue-row span {
  font-size: 12px;
  color: var(--sub);
}
.queue-row {
  text-align: left;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--surface, #fff);
  padding: 12px;
  color: var(--text);
  min-width: 0;
  cursor: pointer;
}
.prompt,
.queue-row strong {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  line-height: 1.6;
}
.queue-row strong {
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  margin-top: 4px;
}
[role='alert'] {
  color: var(--danger, #b42318);
}
</style>
