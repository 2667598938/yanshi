<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { publicApi } from '../api'
const route = useRoute(),
  router = useRouter()
const titles = { terms: '用户协议', privacy: '隐私政策', disclaimer: '免责声明' }
const doc = computed(() =>
  Object.hasOwn(titles, route.query.doc) ? route.query.doc : 'disclaimer',
)
const bundle = ref(null),
  busy = ref(false)
const pinned = computed(() => route.query.version)
const mismatch = computed(() => pinned.value != null && pinned.value !== bundle.value?.version)
function location(key, version) {
  return { path: '/disclaimer', query: { doc: key, ...(version ? { version } : {}) } }
}
async function load() {
  if (busy.value) return
  busy.value = true
  try {
    bundle.value = await publicApi.legal()
  } catch {
    bundle.value = null
  } finally {
    busy.value = false
  }
}
function back() {
  if (router.options.history.state.back) router.back()
  else router.replace('/login')
}
onMounted(load)
</script>
<template>
  <section class="reader" aria-labelledby="legal-title">
    <button type="button" @click="back">返回</button>
    <h1 id="legal-title">{{ titles[doc] }}</h1>
    <nav aria-label="协议文档">
      <router-link
        v-for="(title, key) in titles"
        :key="key"
        :to="location(key, pinned)"
        :aria-current="key === doc ? 'page' : undefined"
        >{{ title }}</router-link
      >
    </nav>
    <p v-if="busy" role="status">正在读取协议…</p>
    <div v-else-if="!bundle" role="status">
      {{ '暂时无法读取协议。' }}<button @click="load">重新读取</button>
    </div>
    <div v-else-if="mismatch" role="status">
      {{ '当前接口不提供所请求的版本，未显示其他版本正文。 '
      }}<router-link :to="location(doc)">查看当前版本</router-link>
    </div>
    <article v-else-if="bundle.documents?.[doc]?.sha256 && bundle[doc]">
      <p>仅提供当前版本，可核对版本号：{{ bundle.version }}</p>
      <p class="digest">SHA-256：{{ bundle.documents[doc].sha256 }}</p>
      <router-link :to="location(doc, bundle.version)">此版本链接</router-link>
      <pre>{{ bundle[doc] }}</pre>
    </article>
    <div v-else role="status">
      {{ '协议正文或版本信息暂不可用。' }}<button @click="load">重新读取</button>
    </div>
  </section>
</template>
<style scoped>
.reader {
  box-sizing: border-box;
  max-width: 48rem;
  margin: 0 auto;
  padding: 1rem;
  color: var(--text);
  overflow-wrap: anywhere;
}
.reader h1 {
  font-size: 1.5rem;
}
.reader nav {
  display: flex;
  flex-wrap: wrap;
  gap: 0.5rem;
  border-block-end: 1px solid var(--line);
}
.reader :is(button, a) {
  display: inline-flex;
  min-height: 44px;
  align-items: center;
  padding-inline: 0.4rem;
}
.reader [aria-current='page'] {
  font-weight: 700;
  text-decoration: underline;
}
.reader :focus-visible {
  outline: 2px solid var(--primary);
  outline-offset: 2px;
}
.reader pre {
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  font: inherit;
  line-height: 1.85;
}
.digest {
  font-size: 0.85rem;
  font-family: monospace;
}
</style>
