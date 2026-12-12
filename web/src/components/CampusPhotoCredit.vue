<script setup>
import { computed } from 'vue'
import { SCHOOLS } from '../data/schools'
const props = defineProps({ source: String })
const photo = computed(
  () => SCHOOLS.find((row) => row.photoCredit && row.view === props.source)?.photoCredit,
)
</script>
<template>
  <details v-if="photo" class="campus-credit">
    <summary>校园照片署名与许可</summary>
    <p>
      {{ photo.caption }} ·
      <a :href="photo.page" target="_blank" rel="noopener noreferrer">{{ photo.title }}</a> ／<a
        :href="photo.authorPage"
        target="_blank"
        rel="noopener noreferrer"
        >{{ photo.author }}</a
      >
      ／<a :href="photo.license" target="_blank" rel="noopener noreferrer">CC BY-SA 4.0</a>。 使用
      Wikimedia Commons 的 1280px 版本，未另作修改。照片不代表校方背书。
    </p>
  </details>
</template>
<style scoped>
.campus-credit {
  color: var(--ink);
  background: var(--surface, #fff);
  font-size: 0.875rem;
  padding: 0.35rem 0.65rem;
  overflow-wrap: anywhere;
}
summary {
  cursor: pointer;
}
a {
  color: inherit;
  text-decoration: underline;
}
</style>
