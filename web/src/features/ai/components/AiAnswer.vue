<script setup>
import { ref, watch } from 'vue'
import { renderMarkdown } from '../../../shared/utils/markdown'
const props = defineProps({
  content: { type: String, default: '' },
  streaming: Boolean,
  reduced: Boolean,
})
const html = ref('')
let previousText = ''
// 只给刚到达的一小段文字做逐字淡入，避免长回答每段都生成数百个 span。
const MAX_ANIMATED = 60
const codeLanguages = {
  javascript: 'js',
  js: 'js',
  typescript: 'js',
  ts: 'js',
  jsx: 'js',
  tsx: 'js',
  python: 'py',
  py: 'py',
  json: 'json',
}
const jsKeywords = new Set(
  'async await break case catch class const continue default else export extends finally for from function if import in interface let new of return switch throw try type typeof var while yield'.split(
    ' ',
  ),
)
const pyKeywords = new Set(
  'and as assert async await break class continue def del elif else except finally for from global if import in is lambda nonlocal not or pass raise return try while with yield'.split(
    ' ',
  ),
)
const codeTokens =
  /(?<string>"(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|`(?:\\.|[^`\\])*`)|(?<jsComment>\/\/[^\n]*|\/\*[\s\S]*?\*\/)|(?<pyComment>#[^\n]*)|(?<number>\b(?:0[xX][\da-fA-F]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)\b)|(?<word>\b[A-Za-z_]\w*\b)/g

function highlightCode(root) {
  for (const code of root.querySelectorAll('pre code[data-lang]')) {
    const lang = codeLanguages[code.dataset.lang.toLowerCase()]
    if (!['js', 'py', 'json'].includes(lang)) continue
    const text = code.textContent
    const fragment = document.createDocumentFragment()
    const keywords = lang === 'js' ? jsKeywords : lang === 'py' ? pyKeywords : null
    let offset = 0
    for (const match of text.matchAll(codeTokens)) {
      const { string, jsComment, pyComment, number, word } = match.groups
      const className = string
        ? 'string'
        : (jsComment && lang === 'js') || (pyComment && lang === 'py')
          ? 'comment'
          : number
            ? 'number'
            : word &&
                (keywords?.has(word) ||
                  /^(?:true|false|null|undefined|True|False|None)$/.test(word))
              ? 'keyword'
              : ''
      if (!className) continue
      const token = document.createElement('span')
      token.className = 'code-token-' + className
      token.textContent = match[0]
      fragment.append(text.slice(offset, match.index), token)
      offset = match.index + match[0].length
    }
    fragment.append(text.slice(offset))
    code.replaceChildren(fragment)
  }
}
// 仅为新到达的可见文字添加一次淡入。历史和已输出文字不反复播放；Markdown仍先转义。
watch(
  () => [props.content, props.streaming, props.reduced],
  ([content, streaming, reduced]) => {
    const template = document.createElement('template')
    template.innerHTML = renderMarkdown(content)
    if (!streaming) highlightCode(template.content)
    const text = template.content.textContent || ''
    let common = 0
    while (
      common < text.length &&
      common < previousText.length &&
      text[common] === previousText[common]
    )
      common++
    if (streaming && !reduced && text.length > common) {
      const wrapFrom = Math.max(common, text.length - MAX_ANIMATED)
      const walker = document.createTreeWalker(template.content, NodeFilter.SHOW_TEXT)
      const nodes = []
      while (walker.nextNode()) nodes.push(walker.currentNode)
      let offset = 0,
        index = 0
      for (const node of nodes) {
        const end = offset + node.textContent.length
        if (end > wrapFrom && !node.parentElement?.closest('pre,code,.katex,math')) {
          const split = Math.max(0, wrapFrom - offset)
          const fragment = document.createDocumentFragment()
          fragment.append(document.createTextNode(node.textContent.slice(0, split)))
          for (const char of node.textContent.slice(split)) {
            const span = document.createElement('span')
            span.className = 'stream-char'
            span.style.setProperty('--char-delay', `${Math.min(index++ * 12, 220)}ms`)
            span.textContent = char
            fragment.append(span)
          }
          node.replaceWith(fragment)
        }
        offset = end
      }
    }
    previousText = text
    html.value = template.innerHTML
  },
  { immediate: true },
)
</script>
<template>
  <div
    class="md"
    role="article"
    aria-label="AI 回答"
    aria-live="polite"
    :aria-busy="streaming ? 'true' : 'false'"
    v-html="html"
  ></div>
</template>
