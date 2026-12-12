<script setup>
import { useRouter } from 'vue-router'
const router = useRouter()
function back() {
  if (router.options.history.state.back) router.back()
  else router.replace('/')
}
</script>

<template>
  <section class="missing" aria-labelledby="missing-title">
    <p>404</p>
    <h1 id="missing-title">找不到这个页面</h1>
    <p>这个地址没有对应的页面。你可以回到首页，或返回刚才浏览的位置。</p>
    <div>
      <RouterLink to="/" replace>回到首页</RouterLink
      ><button type="button" @click="back">返回上一页</button>
    </div>
  </section>
</template>

<style scoped>
.missing {
  max-width: 42rem;
  margin: 8vh auto;
  padding: 1.25rem;
  color: var(--text);
}
.missing div {
  display: flex;
  flex-wrap: wrap;
  gap: 1rem;
}
.missing a,
.missing button {
  display: inline-flex;
  align-items: center;
  min-height: 44px;
}
</style>
