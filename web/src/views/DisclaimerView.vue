<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft } from 'lucide-vue-next'
import { publicApi } from '../api'

const router = useRouter()
const text = ref('加载中…')

onMounted(async () => {
  try {
    const legal = await publicApi.legal()
    text.value = legal.disclaimer || '暂无内容'
  } catch {
    text.value = '加载失败，请稍后再试'
  }
})
</script>

<template>
  <div class="ub-page ub-page--narrow c-shell">
    <div class="ub-page-head c-nav">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="c-nav-title">免责声明</div>
    </div>
    <div class="c-body ub-arrive">
      <div class="ub-card ub-card--lg">
        <pre class="doc">{{ text }}</pre>
      </div>
    </div>
  </div>
</template>

<style scoped>
.doc {
  margin: 0;
  white-space: pre-wrap;
  word-break: break-word;
  font-family: inherit;
  font-size: 14px;
  line-height: 1.9;
  color: var(--ub-sub);
}

/* Unbound C 组：页面骨架（规范 §7） */
.c-shell {
  padding-bottom: calc(var(--tabbar-h) + 42px + env(safe-area-inset-bottom));
}
.c-nav {
  justify-content: flex-start;
}
.c-nav-title {
  font-size: clamp(20px, 2.6vw, 26px);
  font-weight: 650;
  letter-spacing: -0.02em;
  line-height: 1.25;
  color: var(--ub-ink);
}
.c-nav .c-nav-sub {
  margin-top: 2px;
  font-size: var(--ub-text-sm);
}
.c-shell :is(button, a, input, select, textarea, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
@media (prefers-reduced-motion: reduce) {
  .c-shell :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
.c-shell .c-nav,
.c-shell .c-body {
  width: 100%;
  max-width: 860px;
  margin-inline: auto;
}

.doc {
  color: var(--ub-sub);
  font-size: 15px;
  line-height: 1.9;
  max-width: 680px;
}
</style>
