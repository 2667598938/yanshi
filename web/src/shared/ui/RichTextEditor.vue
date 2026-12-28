<script setup>
import { onMounted, ref, watch } from 'vue'
import {
  Bold,
  Italic,
  Underline,
  List,
  ListOrdered,
  Quote,
  Link as LinkIcon,
  ImagePlus,
  Undo2,
  Redo2,
  Heading2,
  Heading3,
  RemoveFormatting,
} from 'lucide-vue-next'

const props = defineProps({
  modelValue: { type: String, default: '' },
  placeholder: { type: String, default: '在这里写正文…' },
  minHeight: { type: Number, default: 220 },
  disabled: { type: Boolean, default: false },
  imageUploader: { type: Function, default: null },
})
const emit = defineEmits(['update:modelValue'])
const editor = ref(null)
const uploading = ref(false)
let focused = false

function setHtml(value) {
  if (editor.value && editor.value.innerHTML !== (value || '')) {
    editor.value.innerHTML = value || ''
  }
}

function sync() {
  emit('update:modelValue', editor.value?.innerHTML || '')
}

function onBlur() {
  focused = false
  sync()
}

function command(name, value = null) {
  if (props.disabled || !editor.value) return
  editor.value.focus()
  if (typeof document.execCommand !== 'function') return
  document.execCommand(name, false, value)
  sync()
}

function formatBlock(tag) {
  command('formatBlock', tag)
}

function insertLink() {
  if (props.disabled) return
  const url = window.prompt('链接地址（http:// 或 https://）', 'https://')
  if (!url) return
  if (!/^https?:\/\//i.test(url)) return
  command('createLink', url)
}

function cleanPastedHtml(html) {
  const template = document.createElement('template')
  template.innerHTML = html
  template.content.querySelectorAll('script,style,iframe,object,embed,link,meta').forEach((el) => {
    el.remove()
  })
  template.content.querySelectorAll('*').forEach((el) => {
    for (const attr of [...el.attributes]) {
      if (/^on/i.test(attr.name)) el.removeAttribute(attr.name)
      if (['href', 'src'].includes(attr.name) && /^\s*javascript:/i.test(attr.value)) {
        el.removeAttribute(attr.name)
      }
      if (attr.name === 'style') el.removeAttribute(attr.name)
    }
  })
  return template.innerHTML
}

function onPaste(event) {
  if (props.disabled || typeof document.execCommand !== 'function') return
  const html = event.clipboardData?.getData('text/html')
  const text = event.clipboardData?.getData('text/plain')
  event.preventDefault()
  if (html) {
    document.execCommand('insertHTML', false, cleanPastedHtml(html))
    sync()
  } else if (text) {
    document.execCommand('insertText', false, text)
    sync()
  }
}

async function pickImage(event) {
  const file = event.target.files?.[0]
  event.target.value = ''
  if (!file || !props.imageUploader || props.disabled) return
  uploading.value = true
  try {
    const url = await props.imageUploader(file)
    const safe = String(url).replace(/&/g, '&amp;').replace(/"/g, '&quot;').replace(/</g, '&lt;')
    if (safe) command('insertHTML', `<img src="${safe}" alt="">`)
  } finally {
    uploading.value = false
  }
}

onMounted(() => setHtml(props.modelValue))
watch(
  () => props.modelValue,
  (value) => {
    if (!focused) setHtml(value)
  },
)
</script>

<template>
  <div class="rich-editor" :class="{ disabled }">
    <div class="rich-toolbar" role="toolbar" aria-label="富文本工具栏">
      <button type="button" title="加粗" @mousedown.prevent @click="command('bold')">
        <Bold :size="15" />
      </button>
      <button type="button" title="斜体" @mousedown.prevent @click="command('italic')">
        <Italic :size="15" />
      </button>
      <button type="button" title="下划线" @mousedown.prevent @click="command('underline')">
        <Underline :size="15" />
      </button>
      <button type="button" title="二级标题" @mousedown.prevent @click="formatBlock('h2')">
        <Heading2 :size="15" />
      </button>
      <button type="button" title="三级标题" @mousedown.prevent @click="formatBlock('h3')">
        <Heading3 :size="15" />
      </button>
      <button
        type="button"
        title="无序列表"
        @mousedown.prevent
        @click="command('insertUnorderedList')"
      >
        <List :size="15" />
      </button>
      <button
        type="button"
        title="有序列表"
        @mousedown.prevent
        @click="command('insertOrderedList')"
      >
        <ListOrdered :size="15" />
      </button>
      <button type="button" title="引用" @mousedown.prevent @click="formatBlock('blockquote')">
        <Quote :size="15" />
      </button>
      <button type="button" title="链接" @mousedown.prevent @click="insertLink">
        <LinkIcon :size="15" />
      </button>
      <label v-if="imageUploader" class="rich-image" title="插入图片">
        <ImagePlus :size="15" />
        <input type="file" accept="image/*" :disabled="uploading || disabled" @change="pickImage" />
      </label>
      <span class="rich-divider"></span>
      <button type="button" title="撤销" @mousedown.prevent @click="command('undo')">
        <Undo2 :size="15" />
      </button>
      <button type="button" title="重做" @mousedown.prevent @click="command('redo')">
        <Redo2 :size="15" />
      </button>
      <button type="button" title="清除格式" @mousedown.prevent @click="command('removeFormat')">
        <RemoveFormatting :size="15" />
      </button>
    </div>
    <div
      ref="editor"
      class="rich-body"
      :class="{ empty: !modelValue }"
      :contenteditable="!disabled"
      :data-placeholder="placeholder"
      :style="{ minHeight: `${minHeight}px` }"
      role="textbox"
      aria-multiline="true"
      @focus="focused = true"
      @blur="onBlur"
      @input="sync"
      @paste="onPaste"
    ></div>
    <span v-if="uploading" class="rich-uploading">图片上传中…</span>
  </div>
</template>

<style scoped>
.rich-editor {
  border: 1px solid var(--line, #dfe4dc);
  border-radius: 12px;
  background: #fff;
  overflow: hidden;
}
.rich-editor.disabled {
  opacity: 0.65;
}
.rich-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px;
  padding: 6px;
  border-bottom: 1px solid var(--line, #e8ece5);
  background: #fafbf8;
}
.rich-toolbar button,
.rich-image {
  width: 30px;
  height: 28px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 0;
  border-radius: 7px;
  background: transparent;
  color: #4b5563;
  cursor: pointer;
}
.rich-toolbar button:hover,
.rich-image:hover {
  background: #edf2ea;
  color: #2f6b4f;
}
.rich-toolbar button:disabled,
.rich-image:has(input:disabled) {
  opacity: 0.45;
  cursor: not-allowed;
}
.rich-image input {
  display: none;
}
.rich-divider {
  width: 1px;
  height: 18px;
  background: #dfe4dc;
  margin: 0 3px;
}
.rich-body {
  padding: 12px 14px;
  outline: none;
  line-height: 1.7;
  font-size: 14px;
  color: #1f2937;
  overflow-wrap: anywhere;
}
.rich-body.empty::before {
  content: attr(data-placeholder);
  color: #9aa3ad;
  pointer-events: none;
}
.rich-body :deep(h2) {
  font-size: 17px;
  margin: 8px 0 4px;
}
.rich-body :deep(h3) {
  font-size: 15px;
  margin: 8px 0 4px;
}
.rich-body :deep(blockquote) {
  margin: 8px 0;
  padding: 6px 10px;
  border-left: 3px solid #9fc3aa;
  background: #f6f9f4;
}
.rich-body :deep(a) {
  color: #2f6b4f;
}
.rich-body :deep(img) {
  max-width: 100%;
  border-radius: 8px;
}
.rich-body :deep(pre) {
  background: #f3f5f1;
  padding: 8px;
  border-radius: 8px;
  overflow: auto;
}
.rich-body :deep(ul),
.rich-body :deep(ol) {
  padding-left: 22px;
}
.rich-uploading {
  display: block;
  padding: 0 12px 8px;
  color: #6b7280;
  font-size: 12px;
}
</style>
