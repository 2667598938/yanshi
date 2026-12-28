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
        <template v-if="page.pdf">
          <label
            >PDF 文字层 · 共 {{ page.pdf.pages.length }} 页
            <select
              aria-label="跳转 PDF 原页"
              :value="pdfPage"
              @change="goPage(Number($event.target.value))"
            >
              <option value="">选择原页</option>
              <option v-for="part in page.pdf.pages" :key="part.page" :value="part.page">
                第 {{ part.page }} 页{{ part.start === part.end ? '（无文字）' : '' }}
              </option>
            </select>
          </label>
          <p class="hint" aria-live="polite" v-if="pdfPage">
            {{
              page.pdf.pages[pdfPage - 1].start === page.pdf.pages[pdfPage - 1].end
                ? '本页未提取到文字'
                : '已定位到第 ' + pdfPage + ' 页，请核对选区'
            }}
          </p>
          <details class="pdf-import">
            <summary>核对本地 PDF 原件</summary>
            <p class="hint">仅在本机比较文件摘要，不上传或保存所选文件。最多 8 MiB。</p>
            <input
              type="file"
              accept="application/pdf,.pdf"
              aria-label="选择本地 PDF 核对"
              :disabled="busy"
              @change="verifySource"
            />
            <p aria-live="polite">{{ verification }}</p>
            <p>第 {{ page.version }} 版 SHA-256 {{ page.pdf.sha256 }}</p>
          </details>
        </template>
        <textarea
          ref="reader"
          aria-label="资料原文"
          rows="7"
          readonly
          :value="page.text"
          @select="select"
        />
        <PdfSelectionLayout v-if="page.pdf && range" :pdf="page.pdf" :range="range" />
        <p class="hint">
          选择原文后可添加书签或批注。换版会保留原标注。复制时请核对新版位置。存在多处相同引文时，须重新选中目标文字。
        </p>
        <p class="hint" v-if="range && range.end - range.start > 2000" role="status">
          请缩小选区，每条标注最多 2000 字。
        </p>
        <input v-model="note" maxlength="1000" placeholder="输入批注" />
        <div class="actions">
          <button
            :disabled="busy || !range || range.end - range.start > 2000"
            @click="mark('bookmark')"
          >
            添加书签
          </button>
          <button
            :disabled="busy || !range || range.end - range.start > 2000 || !note.trim()"
            @click="mark('note')"
          >
            保存批注
          </button>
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
            <button
              :disabled="busy || !range || range.end - range.start > 2000 || !target"
              @click="mark('link')"
            >
              关联所选文字
            </button>
          </template>
        </div>
        <ul>
          <li v-for="m in page.marks" :key="m.id">
            <span v-if="m.pages?.length">
              {{
                m.pages.length > 1
                  ? '第 ' + m.pages[0] + ' 至 ' + m.pages.at(-1) + ' 页'
                  : '第 ' + m.pages[0] + ' 页'
              }}
            </span>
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
        <details class="pdf-import">
          <summary>从 PDF 导入文字与页码</summary>
          <p class="hint">
            请仅选择有权使用的
            PDF。仅保存文字层、物理页码、可核对的文字行位置和文件摘要。原文件不会保留，纯扫描件暂不支持。最多
            8 MiB、80 页、50000 字。版面示意最多记录 3000 行，无法核对行位置的页面保留页码。
          </p>
          <input
            ref="picker"
            type="file"
            accept="application/pdf,.pdf"
            aria-label="选择私人 PDF"
            :disabled="busy"
            @change="pickFile"
          />
          <button v-if="pdfFile" :disabled="busy" @click="clearFile">取消选择文件</button>
          <button :disabled="busy || !title.trim() || !pdfFile" @click="importPDF">
            {{ page ? '导入 PDF 为新版' : '导入私人 PDF' }}
          </button>
        </details>
        <p v-if="page?.pdf" class="hint">手工保存文字将创建不含 PDF 页码的新版，原版仍可回看。</p>
        <textarea v-model="content" maxlength="50000" rows="6" placeholder="粘贴需要阅读的文字" />
        <div class="actions">
          <button :disabled="busy || !!pdfFile || !content.trim() || !title.trim()" @click="save">
            {{ page ? '保存新版' : '保存私人文本' }}
          </button>
          <button v-if="page" :disabled="busy" @click="cancelEdit">取消</button>
        </div>
      </template>
      <p v-if="error" role="alert">{{ error }}</p>
    </template>
  </section>
</template>

<script setup>
import { ref, nextTick, onBeforeUnmount, watch } from 'vue'
import PdfSelectionLayout from './PdfSelectionLayout.vue'
import { activeAccountId, localAccountScope } from '../../../platform/db'
import { useAuthStore } from '../../account/stores/auth'
import { http } from '../../../platform/http/client'
import { askConfirm } from '../../../shared/composables/useConfirm'
const maxPdfBytes = 8 * 1024 * 1024
const picker = ref(null)
const pdfFile = ref(null)
function clearFile() {
  pdfFile.value = null
  if (picker.value) picker.value.value = ''
}
const pdfPage = ref('')
const verification = ref('')
function verifySource(event) {
  const file = event.target.files[0]
  event.target.value = ''
  verification.value = ''
  if (!file) return
  return run(async (same) => {
    const { version, pdf } = page.value
    if (file.size > maxPdfBytes) {
      verification.value = 'PDF 不能超过 8 MiB'
      return
    }
    if (!globalThis.crypto?.subtle) {
      verification.value = '当前浏览器无法核对，请在安全连接下重试。'
      return
    }
    verification.value = '正在本机核对…'
    try {
      const bytes = await file.arrayBuffer()
      if (!same()) return
      const digest = await crypto.subtle.digest('SHA-256', bytes)
      if (!same()) return
      const hex = Array.from(new Uint8Array(digest), (byte) =>
        byte.toString(16).padStart(2, '0'),
      ).join('')
      verification.value = '与第 ' + version + ' 版原件' + (hex === pdf.sha256 ? '一致' : '不一致')
    } catch {
      if (same()) verification.value = '无法核对文件，请重新选择。'
    }
  })
}
function cancelEdit() {
  pdfFile.value = null
  editing.value = false
}
function pickFile(event) {
  pdfFile.value = event.target.files[0] || null
}
function importPDF() {
  return run(async (same) => {
    const file = pdfFile.value
    if (!file || !title.value.trim()) return
    if (file.size > maxPdfBytes) throw new Error('PDF 不能超过 8 MiB')
    if (content.value.trim() && content.value !== page.value?.text) {
      const allow = await askConfirm('导入后将放弃当前未保存的文字，仍要继续吗？', {
        confirmLabel: '继续导入',
      })
      if (!allow || !same()) return
    }
    const meta = { title: title.value.trim() }
    if (page.value) {
      meta.key = page.value.key
      meta.expected = page.value.version
    }
    const form = new FormData()
    form.append('file', file, 'source.pdf')
    form.append('selection', JSON.stringify(meta))
    const result = await http.post(api + '/pdf/import', form)
    if (!same()) return
    await refresh()
    if (same()) await reload(result.key, result.version)
  })
}
function goPage(number) {
  const part = page.value.pdf?.pages[number - 1]
  if (!part) {
    pdfPage.value = ''
    return
  }
  const text = Array.from(page.value.text)
  const start = text.slice(0, part.start).join('').length
  showRange(start, text.slice(0, part.end).join('').length)
  pdfPage.value = number
}
function showRange(start, end) {
  const el = reader.value
  el.focus()
  el.setSelectionRange(start, end, 'backward')
  select()
  if (el.scrollHeight <= el.clientHeight) return
  // 用同宽文本框测量换行后的选区起点，避免长页只显示末尾。
  const measure = el.cloneNode(false)
  Object.assign(measure.style, {
    position: 'absolute',
    visibility: 'hidden',
    boxSizing: 'border-box',
    border: 'none',
    width: el.clientWidth + 'px',
    height: '0',
    minHeight: '0',
    overflow: 'hidden',
  })
  measure.value = el.value.slice(0, start) + '\u200b'
  el.after(measure)
  const top = measure.scrollHeight - el.clientHeight / 2
  measure.remove()
  el.scrollTop = Math.max(0, top)
}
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
  verification.value = ''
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
  verification.value = ''
  pdfPage.value = ''
  pdfFile.value = null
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
  verification.value = ''
  title.value = page.value.title
  content.value = page.value.text
  editing.value = true
  pdfFile.value = null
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
  if (page.value?.pdf && quote.trim()) {
    const end = start + Array.from(quote).length
    pdfPage.value =
      page.value.pdf.pages.find((part) => Math.max(part.start, start) < Math.min(part.end, end))
        ?.page || ''
  }
  range.value = quote.trim() ? { start, end: start + Array.from(quote).length, quote } : null
}
function locate(m) {
  pdfPage.value = m.pages?.[0] || ''
  const start = Array.from(page.value.text).slice(0, m.start).join('').length
  showRange(start, start + m.quote.length)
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
.pdf-import {
  min-width: 0;
}
.pdf-import summary {
  cursor: pointer;
}
.pdf-import input {
  box-sizing: border-box;
  margin-bottom: 10px;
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
