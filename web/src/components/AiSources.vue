<script setup>
import { computed } from 'vue'

const props = defineProps({ sources: { type: Array, default: () => [] } })
// Render only the application's mapped source rows. Never discover links in answer text.
const links = computed(() =>
  props.sources.flatMap((row) => {
    if (typeof row?.url !== 'string') return []
    try {
      const url = new URL(row.url)
      if (!['https:', 'http:'].includes(url.protocol) || url.username || url.password) return []
      return [
        { href: url.href, host: url.host, title: typeof row.title === 'string' ? row.title : '' },
      ]
    } catch {
      return []
    }
  }),
)
</script>
<template>
  <details v-if="links.length" class="ai-sources">
    <summary>参考资料 {{ links.length }} 条</summary>
    <ul>
      <li v-for="(source, index) in links" :key="index">
        <a :href="source.href" target="_blank" rel="noopener noreferrer">
          {{ source.title || '查看资料' }} · {{ source.host }}
        </a>
      </li>
    </ul>
  </details>
</template>
<style scoped>
ul {
  margin: 0.35rem 0;
  padding-inline-start: 1.3rem;
}
a {
  overflow-wrap: anywhere;
}
</style>
