<template>
  <section class="glass-card notebook" aria-label="私人文本">
    <button class="btn btn-outline" :disabled="busy" @click="toggle">
      {{ opened ? '收起私人文本' : '我的私人文本' }}
    </button>
    <template v-if="opened">
      <p class="hint">仅本人可见，不会发布到资料库或发送给 AI。</p>
      <div class="actions">
        <select
          aria-label="我的文本"
          :disabled="busy"
          :value="page?.key ?? ''"
          @change="choose($event.target.value)"
        >
          <option value="">新增文本</option>
          <option v-for="entry in items" :key="entry.key" :value="entry.key">
            {{ entry.title }}
          </option>
        </select>
        <button v-if="page" :disabled="busy" @click="clear">新建</button>
      </div>
      <template v-if="page && !editing">
        <div class="actions">
          <button :disabled="busy || page.version <= 1" @click="read(page.key, page.version - 1)">
            上一版
          </button>
          <strong>第 {{ page.version }} / {{ page.latest }} 版</strong>
          <button
            :disabled="busy || page.version >= page.latest"
            @click="read(page.key, page.version + 1)"
          >
            下一版
          </button>
        </div>
        <h3>{{ page.title }}</h3>
        <textarea
          ref="reader"
          aria-label="资料原文"
          rows="7"
          readonly
          :value="page.text"
          @select="select"
        />
        <p class="hint">
          选择原文后可添加书签或批注。换版会保留原标注。复制时请核对新版位置。存在多处相同引文时，须重新选中目标文字。
        </p>
        <input v-model="note" maxlength="1000" placeholder="输入批注" />
        <div class="actions">
          <button :disabled="busy || !range" @click="mark('bookmark')">添加书签</button>
          <button :disabled="busy || !range || !note.trim()" @click="mark('note')">保存批注</button>
        </div>
        <div class="actions">
          <button :disabled="busy" @click="loadTargets">选择关联任务或错题</button>
          <template v-if="targets">
            <select aria-label="最近同步的任务或错题" v-model="target">
              <option value="">最近同步的任务或错题（最多 100 条）</option>
              <option v-for="t in targets" :key="t.id" :value="t.id">
                {{ t.type === 'task' ? '任务' : '错题' }} · {{ t.label }}
              </option>
            </select>
            <button :disabled="busy || !range || !target" @click="mark('link')">
              关联所选文字
            </button>
          </template>
        </div>
        <ul>
          <li v-for="m in page.marks" :key="m.id">
            <button @click="locate(m)">
              {{ m.kind === 'bookmark' ? '书签' : m.kind === 'link' ? '关联' : '批注' }} ·
              {{ m.quote }}
            </button>
            {{ m.note }}
            <button
              v-if="page.version < page.latest && m.kind !== 'link'"
              :disabled="busy"
              @click="copyMark(m)"
            >
              复制到最新版
            </button>
            <button :disabled="busy" @click="erase(m)">移除标注</button>
          </li>
        </ul>
        <section v-if="relocation" aria-label="选择新版中的位置">
          <p>
            请在第 {{ relocation.target.version }} 版中重新选中「{{ relocation.mark.quote }}」。
          </p>
          <textarea
            ref="destination"
            aria-label="新版原文选区"
            rows="7"
            readonly
            :value="relocation.target.text"
            @select="chooseRange"
          />
          <p aria-live="polite">
            {{
              chosen ? '已选中第 ' + (chosen.start + 1) + ' 字起的引文' : '须完整选中同一段文字。'
            }}
          </p>
          <div class="actions">
            <button :disabled="busy || !chosen" @click="confirmSelection">复制到此选区</button>
            <button :disabled="busy" @click="clearSelection">取消复制</button>
          </div>
        </section>
        <div v-if="page.version === page.latest" class="actions">
          <button :disabled="busy" @click="edit">编辑为新版</button>
          <button :disabled="busy" @click="remove">删除所有版本</button>
        </div>
      </template>
      <template v-else>
        <input v-model="title" maxlength="120" placeholder="私人文本标题" />
        <textarea v-model="content" maxlength="50000" rows="6" placeholder="粘贴需要阅读的文字" />
        <div class="actions">
          <button :disabled="busy || !content.trim() || !title.trim()" @click="save">
            {{ page ? '保存新版' : '保存私人文本' }}
          </button>
          <button v-if="page" :disabled="busy" @click="editing = false">取消</button>
        </div>
      </template>
      <p v-if="error" role="alert">{{ error }}</p>
    </template>
  </section>
</template>

<script setup>
import { ref, nextTick, onBeforeUnmount, watch } from 'vue'
import { activeAccountId, localAccountScope } from '../../../platform/db'
import { useAuthStore } from '../../account/stores/auth'
import { http } from '../../../platform/http/client'
import { askConfirm } from '../../../shared/composables/useConfirm'
const targets = ref(null),
  target = ref('')
function loadTargets() {
  return run(async (same) => {
    const result = await http.get(api + '/targets')
    if (same()) targets.value = result
  })
}
const api = '/v3/passages'
const opened = ref(false),
  busy = ref(false),
  editing = ref(false),
  error = ref('')
const page = ref(null),
  items = ref([]),
  reader = ref(null),
  range = ref(null)
const note = ref(''),
  title = ref(''),
  content = ref('')
const auth = useAuthStore()
let active = true
onBeforeUnmount(() => {
  active = false
})
watch(
  () => auth.user?.id,
  () => {
    clear()
    opened.value = false
    items.value = []
    error.value = ''
  },
  { flush: 'sync' },
)
function currentAccount() {
  const captured = localAccountScope(),
    uid = activeAccountId()
  return () => active && !!uid && uid === auth.user?.id && captured.isCurrent()
}
async function run(fn) {
  if (busy.value) return
  const same = currentAccount()
  if (!same()) {
    error.value = '请先登录并等待账号切换完成'
    return
  }
  busy.value = true
  error.value = ''
  try {
    await fn(same)
  } catch (e) {
    if (same()) error.value = e.message || '未收到确认，请重新打开核对。'
  } finally {
    busy.value = false
  }
}
const refresh = async () => {
  const same = currentAccount()
  const entries = await http.get(api)
  if (same()) items.value = entries
}
function toggle() {
  opened.value = !opened.value
  if (opened.value) run(refresh)
}
const relocation = ref(null),
  destination = ref(null),
  chosen = ref(null)
function clearSelection() {
  relocation.value = chosen.value = null
}
function clear() {
  clearSelection()
  targets.value = null
  target.value = ''
  page.value = null
  range.value = null
  note.value = title.value = content.value = ''
  editing.value = false
}
async function reload(key, version) {
  const same = currentAccount()
  const result = await http.get(api + '/' + key + '/' + version)
  if (!same()) return
  clear()
  page.value = result
}
const read = (key, v) => run(() => reload(key, v))
function choose(key) {
  if (!key) return clear()
  const entry = items.value.find((x) => x.key === key)
  if (entry) read(key, entry.version)
}
function edit() {
  title.value = page.value.title
  content.value = page.value.text
  editing.value = true
}
function save() {
  return run(async (same) => {
    const d = { title: title.value, text: content.value }
    const result = page.value
      ? await http.post(api + '/' + page.value.key, { ...d, expected: page.value.version })
      : await http.post(api, d)
    if (!same()) return
    await refresh()
    if (!same()) return
    await reload(result.key, result.version)
  })
}
function select() {
  const el = reader.value
  const quote = el.value.slice(el.selectionStart, el.selectionEnd)
  const start = Array.from(el.value.slice(0, el.selectionStart)).length
  range.value = quote.trim() ? { start, end: start + Array.from(quote).length, quote } : null
}
function locate(m) {
  const el = reader.value
  const start = Array.from(page.value.text).slice(0, m.start).join('').length
  el.focus()
  el.setSelectionRange(start, start + m.quote.length)
  select()
}
const base = () => api + '/' + page.value.key + '/' + page.value.version + '/marks'
function mark(kind) {
  return run(async (same) => {
    await http.post(base(), {
      ...range.value,
      kind,
      target: kind === 'link' ? target.value : null,
      note: kind === 'note' ? note.value : '',
    })
    if (!same()) return
    await reload(page.value.key, page.value.version)
  })
}
function chooseRange() {
  const el = destination.value
  if (!el || !relocation.value) return
  const quote = el.value.slice(el.selectionStart, el.selectionEnd)
  const start = Array.from(el.value.slice(0, el.selectionStart)).length
  chosen.value =
    quote === relocation.value.mark.quote
      ? { quote, start, end: start + Array.from(quote).length }
      : null
}
function confirmSelection() {
  if (!relocation.value || !chosen.value) return
  const { mark, target } = relocation.value
  const selection = chosen.value
  return run((same) => confirmCopy(same, mark, target, selection.start, selection))
}
function copyMark(m) {
  return run(async (same) => {
    clearSelection()
    const { key, latest } = page.value
    const target = await http.get(api + '/' + key + '/' + latest)
    if (!same()) return
    if (target.latest !== latest || target.version !== latest || target.key !== key)
      throw new Error('已有新版本，请重新查看。')
    const index = target.text.indexOf(m.quote)
    if (index < 0) throw new Error('新版未找到相同引文，请在新版另建标注。')
    if (index !== target.text.lastIndexOf(m.quote)) {
      relocation.value = { mark: m, target }
      await nextTick()
      destination.value?.focus()
      return
    }
    return confirmCopy(same, m, target, Array.from(target.text.slice(0, index)).length)
  })
}
async function confirmCopy(same, m, target, start, selection) {
  const text = Array.from(target.text)
  const end = start + Array.from(m.quote).length
  const excerpt =
    text.slice(Math.max(0, start - 12), start).join('') +
    '【' +
    m.quote +
    '】' +
    text.slice(end, end + 12).join('')
  if (
    !(await askConfirm(
      '复制到第 ' +
        target.version +
        ' 版第 ' +
        (start + 1) +
        ' 字起的位置？原标注会保留。\n' +
        excerpt,
      { confirmLabel: '确认复制' },
    )) ||
    !same()
  )
    return
  await http.post(base() + '/' + m.id + '/copy', {
    target_version: target.version,
    start,
    confirmed: true,
    ...(selection && { selection }),
  })
  if (same()) await reload(target.key, target.version)
}
function erase(m) {
  return run(async (same) => {
    await http.del(base() + '/' + m.id)
    if (!same()) return
    await reload(page.value.key, page.value.version)
  })
}
function remove() {
  return run(async (same) => {
    if (
      !(await askConfirm('永久删除这份私人文本的所有版本和标注？', {
        danger: true,
        confirmLabel: '确认删除',
      }))
    )
      return
    if (!same()) return
    await http.del(api + '/' + page.value.key + '?expected=' + page.value.version)
    if (!same()) return
    clear()
    await refresh()
  })
}
</script>

<style scoped>
.notebook {
  display: grid;
  gap: 12px;
  margin-bottom: 16px;
  min-width: 0;
  overflow-wrap: anywhere;
}
.notebook :is(textarea, input, select) {
  width: 100%;
  min-width: 0;
  padding: 12px;
  font: inherit;
  color: inherit;
  background: transparent;
  border: 1px solid currentColor;
  border-radius: 10px;
}
.notebook textarea {
  line-height: 1.7;
}
.actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}
.notebook button {
  min-height: 44px;
  padding: 8px 12px;
  color: inherit;
  background: transparent;
  border: 1px solid currentColor;
  border-radius: 10px;
  max-width: 100%;
  overflow-wrap: anywhere;
}
.notebook button:disabled {
  opacity: 0.45;
}
</style>
