<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ArrowDown, ArrowUp, CornerDownLeft, Search, X } from 'lucide-vue-next'
import { isNavigationFailure, NavigationFailureType, useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '../stores/auth'
import { pageMatches, searchablePages } from '../router/pageSearch'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const dialog = ref(null)
const field = ref(null)
const results = ref(null)
const opened = ref(false)
const query = ref('')
const active = ref(0)
const busy = ref(false)
const error = ref('')
const failedPage = ref('')
const pages = computed(() => searchablePages(router, auth))
const matches = computed(() => pageMatches(pages.value, query.value))
let trigger

function anotherModalIsOpen() {
  return Array.from(
    document.querySelectorAll('dialog[open], [role="dialog"][aria-modal="true"]'),
  ).some((element) => element !== dialog.value && element.getClientRects().length)
}

async function open(source = document.activeElement) {
  if (!pages.value.length || !dialog.value) return
  if (dialog.value.open) {
    field.value?.focus()
    return
  }
  if (anotherModalIsOpen()) return
  trigger = source
  query.value = ''
  active.value = 0
  error.value = ''
  failedPage.value = ''
  opened.value = true
  dialog.value.showModal()
  await nextTick()
  field.value?.focus()
}

defineExpose({ open })

function close() {
  dialog.value?.close()
}

function onClose() {
  if (dialog.value?.open) return
  opened.value = false
  trigger?.focus({ preventScroll: true })
  trigger = null
}

function onShortcut(event) {
  if (event.defaultPrevented || event.isComposing || event.altKey || event.shiftKey) return
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k' && pages.value.length) {
    // Search is a navigation shortcut, not a command inside a form or rich-text editor.
    if (
      event
        .composedPath()
        .some(
          (el) =>
            el instanceof HTMLElement &&
            (el.matches('input, textarea, select, [role="textbox"]') || el.isContentEditable),
        )
    )
      return
    if (!dialog.value?.open && anotherModalIsOpen()) return
    event.preventDefault()
    void open()
  }
}

onMounted(() => document.addEventListener('keydown', onShortcut))
onBeforeUnmount(() => document.removeEventListener('keydown', onShortcut))
watch(query, () => {
  active.value = 0
  error.value = ''
  failedPage.value = ''
  results.value?.scrollTo(0, 0)
})
watch(
  () => route.fullPath,
  () => {
    if (opened.value && !busy.value) close()
  },
)

async function move(offset) {
  const count = matches.value.length
  if (!count || busy.value) return
  active.value = (active.value + offset + count) % count
  await nextTick()
  results.value?.children[active.value]?.scrollIntoView({ block: 'nearest' })
}

async function choose(page) {
  if (!page || busy.value) return
  busy.value = true
  error.value = ''
  failedPage.value = ''
  try {
    const failure = await router.push(page.path)
    if (failure && !isNavigationFailure(failure, NavigationFailureType.duplicated)) {
      error.value = '暂时无法打开此页面，请重试。'
      return
    }
    trigger = null
    close()
    await nextTick()
    document.getElementById('main-content')?.focus({ preventScroll: true })
  } catch {
    error.value = '页面加载失败。'
    failedPage.value = page.path
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Teleport to="body">
    <dialog
      ref="dialog"
      class="route-search"
      aria-labelledby="route-search-title"
      @close="onClose"
      @cancel="busy && $event.preventDefault()"
    >
      <header>
        <h2 id="route-search-title">页面搜索</h2>
        <button type="button" aria-label="关闭页面搜索" :disabled="busy" @click="close">
          <X :size="20" aria-hidden="true" />
        </button>
      </header>
      <label class="route-search-field">
        <Search :size="18" aria-hidden="true" />
        <input
          ref="field"
          v-model="query"
          role="combobox"
          type="search"
          autocomplete="off"
          placeholder="搜索页面或功能"
          aria-label="搜索页面或功能"
          aria-autocomplete="list"
          :aria-expanded="opened"
          aria-controls="route-search-results"
          :aria-activedescendant="matches.length ? `route-result-${active}` : undefined"
          @keydown.down.prevent="move(1)"
          @keydown.up.prevent="move(-1)"
          @keydown.enter.prevent="!$event.isComposing && choose(matches[active])"
        />
      </label>
      <p class="search-hint" role="status">
        {{
          query.trim()
            ? matches.length
              ? `${matches.length} 个页面`
              : '没有匹配的页面'
            : '常用页面'
        }}
      </p>
      <ul
        ref="results"
        id="route-search-results"
        aria-label="可打开的页面"
        role="listbox"
        :aria-busy="busy"
      >
        <li
          v-for="(page, index) in matches"
          :id="`route-result-${index}`"
          :key="page.path"
          role="option"
          :aria-selected="index === active"
          @pointermove="active = index"
          @mousedown.prevent
          @click="choose(page)"
        >
          <span>{{ page.title }}</span>
          <small>{{ page.path }}</small>
        </li>
      </ul>
      <div v-if="error" class="search-error">
        <p role="alert">{{ error }}</p>
        <a v-if="failedPage" :href="failedPage">重新打开页面</a>
      </div>
      <footer>
        <span
          ><ArrowUp :size="13" aria-hidden="true" /><ArrowDown :size="13" aria-hidden="true" />
          选择</span
        >
        <span><CornerDownLeft :size="13" aria-hidden="true" /> 打开</span>
        <span>Esc 关闭</span>
      </footer>
    </dialog>
  </Teleport>
</template>

<style scoped>
.route-search {
  box-sizing: border-box;
  width: min(560px, calc(100% - 24px));
  max-height: min(80dvh, 680px);
  margin: min(14dvh, 110px) auto auto;
  overflow: auto;
  padding: 14px;
  border: 1px solid var(--line);
  border-radius: 16px;
  color: var(--ink);
  background: color-mix(in srgb, var(--bg) 86%, var(--card));
  backdrop-filter: blur(10px);
  box-shadow: 0 20px 80px rgba(13, 23, 55, 0.3);
  animation: reveal-search 220ms var(--ease-out, ease-out) both;
}
.route-search::backdrop {
  background: rgba(12, 19, 39, 0.57);
}
.route-search header,
.route-search-field,
.route-search [role='option'],
.route-search footer,
.route-search footer span {
  display: flex;
  align-items: center;
}
.route-search header,
.route-search [role='option'] {
  justify-content: space-between;
  gap: 12px;
}
.route-search h2 {
  margin: 0;
  font-size: 17px;
}
.route-search header button {
  background: transparent;
  color: var(--ink);
  padding: 0;
  width: 44px;
  height: 44px;
  border: 1px solid var(--line);
  border-radius: 8px;
  display: grid;
  place-items: center;
  cursor: pointer;
}
.route-search-field {
  border: 1px solid var(--line);
  border-radius: 8px;
  padding-inline: 9px;
  gap: 8px;
  color: var(--primary);
  margin-top: 6px;
}
.route-search-field input {
  flex: 1;
  min-width: 0;
  min-height: 44px;
  color: var(--ink);
  background: transparent;
  border: 0;
  padding-inline: 2px;
  font-size: 16px;
}
.route-search :focus-visible,
.route-search-field:focus-within {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
}
.route-search-field input:focus-visible {
  outline: none;
}
.search-hint {
  margin: 8px 0 4px;
  color: var(--sub);
  font-size: 13px;
}
.route-search ul {
  list-style: none;
  margin: 0;
  padding: 0;
  max-height: min(40dvh, 340px);
  overflow: auto;
}
.route-search li {
  padding-inline: 9px;
  min-height: 44px;
  border: 1px solid transparent;
  border-radius: 7px;
  cursor: pointer;
}
.route-search li[aria-selected='true'] {
  border-color: var(--primary);
  background: color-mix(in srgb, var(--primary) 13%, var(--card, var(--bg)));
}
.route-search li small {
  color: var(--sub);
  overflow-wrap: anywhere;
  text-align: end;
}
.route-search footer {
  margin-top: 8px;
  gap: 15px;
  color: var(--sub);
  font-size: 12px;
}
.route-search footer span {
  gap: 3px;
}
.search-error {
  color: var(--danger, #b53333);
  font-size: 13px;
}
.search-error a {
  color: var(--primary);
}
@keyframes reveal-search {
  from {
    opacity: 0;
    transform: translateY(-10px);
    clip-path: inset(0 0 35% round 16px);
  }
  to {
    opacity: 1;
    transform: none;
    clip-path: inset(0 round 16px);
  }
}
@media (max-width: 600px) {
  .route-search {
    margin-top: 8px;
    max-height: 80dvh;
  }
  .route-search footer {
    display: none;
  }
}
@media (prefers-color-scheme: dark) {
  .route-search {
    --bg: #141f34;
    --card: #1d2b44;
    --ink: #eff3ff;
    --sub: #bcc9e1;
    --line: #39486a;
    --primary: #b5c1ff;
    --danger: #ffaab9;
    color-scheme: dark;
  }
}
@media (prefers-reduced-motion: reduce) {
  .route-search {
    animation: none;
  }
}
</style>
