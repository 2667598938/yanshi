<script setup>
import { ref, onMounted } from 'vue'
import { adminCockpitApi } from '../api'
const rows = ref([]),
  next = ref(null),
  busy = ref(false),
  error = ref('')
const reasons = { spam: '垃圾信息', harassment: '骚扰', privacy: '隐私问题', other: '其他' }
async function load(more = false) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    const page = await adminCockpitApi.reports(more ? next.value : 0)
    rows.value = more ? [...rows.value, ...page.items] : page.items
    next.value = page.next
  } catch {
    error.value = '无法读取待审举报。'
  } finally {
    busy.value = false
  }
}
onMounted(() => load())
</script>
<template>
  <section aria-label="动态举报待审明细" class="card">
    <h2>动态举报待审明细</h2>
    <button :disabled="busy" @click="load()">刷新待审明细</button>
    <p v-if="error" role="status">{{ error }}</p>
    <p v-else-if="busy" role="status">读取中…</p>
    <p v-else-if="!rows.length">暂无待审举报</p>
    <ul>
      <li v-for="row in rows" :key="row.receipt">
        {{ '回执 #' }}{{ row.receipt }} · 动态 #{{ row.post_id }} · {{ reasons[row.reason]
        }}{{ ' · 待审' }}
      </li>
    </ul>
    <button v-if="next" :disabled="busy" @click="load(true)">查看更多待审举报</button>
  </section>
</template>
<style scoped>
section {
  padding: 16px;
  margin-bottom: 16px;
}
button {
  min-height: 44px;
}
li {
  margin-block: 8px;
}
</style>
