<script setup>
import { nextTick, ref, watch } from 'vue'
import AdminPageHelp from './AdminPageHelp.vue'
const props = defineProps({ accountId: { type: [Number, String], required: true } })
const tips = [
  '先看「优先待办」的数量；「未提供」代表没有统计，不是零。',
  '点「资料待审」进入待审核列表；查看列表本身不会通过或驳回资料。',
]
const visible = ref(false),
  help = ref(null)
const key = () => 'yanshi:admin-guide:v1:' + props.accountId
watch(
  () => props.accountId,
  () => {
    try {
      visible.value = localStorage.getItem(key()) !== 'dismissed'
    } catch {
      visible.value = true
    }
  },
  { immediate: true },
)
async function dismiss() {
  try {
    localStorage.setItem(key(), 'dismissed')
  } catch {
    /* local-only, this visit still closes */
  }
  visible.value = false
  await nextTick()
  help.value?.focusTrigger()
}
</script>
<template>
  <div class="first-guide">
    <AdminPageHelp ref="help" title="待办中心"
      ><slot />
      <h3>后台入门</h3>
      <ol>
        <li v-for="tip in tips" :key="tip">{{ tip }}</li>
      </ol></AdminPageHelp
    >
    <section v-if="visible" aria-label="后台入门" class="guide-card">
      <strong>第一次使用后台？</strong>
      <ol>
        <li v-for="tip in tips" :key="tip">{{ tip }}</li>
      </ol>
      <button type="button" class="btn btn-outline btn-sm" @click="dismiss">跳过引导</button>
      <small>以后可在「查看帮助」重看。</small>
    </section>
  </div>
</template>
<style scoped>
.first-guide {
  grid-column: 1/-1;
  min-width: 0;
}
.guide-card {
  margin-top: 0.5rem;
  padding: 0.75rem;
  border: 1px solid var(--line);
  border-radius: 12px;
}
ol {
  margin: 0.5rem 0;
  padding-inline-start: 1.5rem;
  line-height: 1.6;
}
.guide-card button {
  min-height: 44px;
  margin-inline-end: 0.5rem;
}
</style>
