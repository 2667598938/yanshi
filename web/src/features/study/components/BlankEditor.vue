<template>
  <section class="glass-card blank-editor" aria-label="多空制卡">
    <button class="btn-ghost" :disabled="busy" @click="newCard">用原文制作多空卡</button>
    <template v-if="opened">
      <div v-if="card" class="toolbar">
        <button :disabled="busy || version <= 1" @click="load(card, version - 1)">上一版</button>
        <strong>第 {{ version }} / {{ card.version }} 版</strong>
        <button :disabled="busy || version >= card.version" @click="load(card, version + 1)">
          下一版
        </button>
      </div>
      <p v-if="historic">正在查看旧版，编辑时请返回最新版。</p>
      <p v-if="legacy">{{ legacy.front }} · {{ legacy.answer }}</p>
      <template v-else>
        <p>选中原文中的词句，再按“设为空位”。修改正文会清空当前选区，请重新标记。</p>
        <textarea
          ref="editor"
          aria-label="制卡原文"
          :value="source"
          :readonly="historic || busy"
          rows="5"
          maxlength="5000"
          @input="replaceText"
        />
        <div v-if="!historic" class="toolbar">
          <button :disabled="busy" @click="add">设为空位</button>
          <button :disabled="busy || !spans.length" @click="spans = []">重选空位</button>
        </div>
        <ol>
          <li v-for="s in spans" :key="s.start">
            {{ Array.from(source).slice(s.start, s.end).join('') }}
          </li>
        </ol>
        <button
          v-if="!historic"
          class="btn-primary"
          :disabled="busy || !spans.length"
          @click="save"
        >
          {{ card ? '保存卡片新版' : '保存多空卡' }}
        </button>
      </template>
      <p v-if="error" role="alert">{{ error }}</p>
      <button class="btn-ghost" :disabled="busy" @click="opened = false">关闭制卡</button>
    </template>
  </section>
</template>

<script setup>
import { ref, computed, nextTick } from 'vue'
import { http } from '../../../platform/http/client'
const props = defineProps({ subject: String })
const emit = defineEmits(['saved'])
const api = '/v3/cloze-cards'
const editor = ref(null),
  opened = ref(false),
  busy = ref(false),
  card = ref(null),
  version = ref(0)
const error = ref(''),
  source = ref(''),
  spans = ref([]),
  legacy = ref(null)
const historic = computed(() => card.value && version.value !== card.value.version)
function newCard() {
  opened.value = true
  card.value = legacy.value = null
  source.value = error.value = ''
  spans.value = []
}
function replaceText(e) {
  source.value = e.target.value
  spans.value = []
}
function add() {
  const el = editor.value
  const quote = el.value.slice(el.selectionStart, el.selectionEnd)
  const start = Array.from(el.value.slice(0, el.selectionStart)).length
  const end = start + Array.from(quote).length
  if (!quote.trim() || spans.value.some((s) => s.start < end && start < s.end)) {
    error.value = '请选取不重叠的有效原文'
    return
  }
  error.value = ''
  spans.value = [...spans.value, { start, end }].sort((a, b) => a.start - b.start)
}
async function load(row, v = row.version) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const data = await http.get(api + '/' + row.id + '/versions/' + v)
    opened.value = true
    card.value = row
    version.value = v
    source.value = data.source || ''
    legacy.value = data.source ? null : data
    spans.value = data.blanks.map(({ start, end }) => ({ start, end }))
    await nextTick()
    editor.value?.focus()
  } catch (e) {
    error.value = e.message || '版本读取失败'
    opened.value = true
  } finally {
    busy.value = false
  }
}
async function save() {
  if (busy.value || historic.value) return
  busy.value = true
  error.value = ''
  try {
    const body = {
      source: source.value,
      blanks: spans.value,
      subject: card.value ? card.value.subject : props.subject?.trim() || null,
    }
    const row = card.value
      ? await http.put(api + '/' + card.value.id + '/blanks', { ...body, expected: version.value })
      : await http.post(api + '/blanks', body)
    emit('saved', row)
    opened.value = false
  } catch (e) {
    error.value = e.message || '请回查卡片列表'
  } finally {
    busy.value = false
  }
}
defineExpose({ load })
</script>

<style scoped>
.blank-editor {
  display: grid;
  gap: 12px;
  overflow-wrap: anywhere;
  min-width: 0;
}
.blank-editor textarea {
  width: 100%;
  box-sizing: border-box;
  padding: 12px;
  color: inherit;
  background: transparent;
  border: 1px solid currentColor;
  border-radius: 12px;
  font: inherit;
}
.blank-editor button {
  min-height: 44px;
}
.toolbar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex-wrap: wrap;
}
</style>
