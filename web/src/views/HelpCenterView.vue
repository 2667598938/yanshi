<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, BookOpen, Search, ThumbsDown, ThumbsUp } from 'lucide-vue-next'
import { helpApi } from '../api'
import BlobImage from '../components/BlobImage.vue'
import { renderMarkdown } from '../utils/markdown'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const categories = ref([])
const articles = ref([])
const article = ref(null)
const loading = ref(true)
const q = ref('')
const category = ref('')
const feedbackBusy = ref(false)
const contentHtml = computed(() => {
  const item = article.value
  if (!item) return ''
  if (item.content_format === 'markdown') return renderMarkdown(item.content)
  if (item.content_format === 'html') return item.content
  return ''
})
const featured = computed(() => articles.value.filter((x) => x.featured).slice(0, 3))

async function loadCategories() {
  categories.value = await helpApi.categories()
}
async function search() {
  loading.value = true
  try {
    articles.value = await helpApi.articles({
      category: category.value,
      q: q.value.trim(),
    })
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}
async function open(slug) {
  try {
    article.value = await helpApi.article(slug)
  } catch (e) {
    toast(e.message)
  }
}
async function sendFeedback(helpful) {
  if (!article.value || feedbackBusy.value) return
  feedbackBusy.value = true
  const comment = article.value.my_feedback?.comment || ''
  try {
    await helpApi.feedback(article.value.slug, { helpful, comment })
    article.value.my_feedback = { helpful, comment }
    toast(helpful ? '已标记为有帮助' : '已记录，我们会继续改进')
  } catch (e) {
    toast(e.message)
  } finally {
    feedbackBusy.value = false
  }
}
function selectCategory(slug) {
  category.value = category.value === slug ? '' : slug
  search()
}
onMounted(async () => {
  try {
    await Promise.all([loadCategories(), search()])
  } catch (e) {
    toast(e.message)
  }
})
</script>

<template>
  <div class="ub-page ub-page--narrow c-shell">
    <div class="ub-page-head c-nav">
      <button class="ub-icon-btn" @click="router.push('/support')"><ArrowLeft :size="20" /></button>
      <div class="c-nav-title">帮助中心</div>
      <span class="icon-placeholder" />
    </div>
    <div class="c-body ub-arrive">
      <div class="hero">
        <BookOpen :size="26" />
        <div>
          <h1>先找答案，再提工单</h1>
          <p>购买、会员、Token、AI 与学习使用的常见问题，都可以在这里查到。</p>
        </div>
      </div>
      <div class="search">
        <Search :size="17" />
        <input
          v-model="q"
          placeholder="搜索问题，例如：人工订单、Token、退款"
          @keyup.enter="search"
        />
        <button class="ub-btn ub-btn--primary-grad ub-btn--sm" @click="search">搜索</button>
      </div>
      <div class="cats">
        <button
          v-for="cat in categories"
          :key="cat.id"
          :class="['ub-pill', { active: category === cat.slug }]"
          @click="selectCategory(cat.slug)"
        >
          {{ cat.name }}<span>{{ cat.article_count }}</span>
        </button>
      </div>

      <div v-if="article" class="article ub-card">
        <button class="link ub-btn ub-btn--ghost ub-btn--sm" @click="article = null">
          ← 返回列表
        </button>
        <div class="crumb">{{ article.category.name }}</div>
        <h2>{{ article.title }}</h2>
        <p class="summary">{{ article.summary }}</p>
        <div
          v-if="['markdown', 'html'].includes(article.content_format)"
          class="content markdown"
          v-html="contentHtml"
        />
        <div v-else class="content">{{ article.content }}</div>
        <div v-if="article.image_keys?.length" class="article-images">
          <BlobImage
            v-for="key in article.image_keys"
            :key="key"
            :src="key"
            alt="文章配图"
            class="article-image"
          />
        </div>
        <div class="tags">
          <span v-for="t in article.tags" :key="t" class="ub-tag">{{ t }}</span>
        </div>
        <div class="feedback">
          <span>{{ article.my_feedback ? '你的反馈已记录' : '这篇内容对你有帮助吗？' }}</span>
          <button
            class="ub-btn ub-btn--secondary ub-btn--sm"
            :disabled="feedbackBusy"
            @click="sendFeedback(true)"
          >
            <ThumbsUp :size="15" /> 有帮助
          </button>
          <button
            class="ub-btn ub-btn--secondary ub-btn--sm"
            :disabled="feedbackBusy"
            @click="sendFeedback(false)"
          >
            <ThumbsDown :size="15" /> 没解决
          </button>
        </div>
        <button class="ub-btn ub-btn--secondary ticket" @click="router.push('/support')">
          仍然没解决？提交客服工单
        </button>
      </div>

      <template v-else>
        <div v-if="!q && featured.length" class="featured">
          <h3>常见问题</h3>
          <button
            v-for="item in featured"
            :key="item.id"
            class="ub-card ub-card--interactive featured-card"
            @click="open(item.slug)"
          >
            <strong>{{ item.title }}</strong>
            <span>{{ item.summary }}</span>
          </button>
        </div>
        <div v-if="loading" class="ub-empty">读取中…</div>
        <div v-else-if="!articles.length" class="ub-empty">
          没有找到相关文章，可以换个关键词或提交工单。
        </div>
        <div v-else class="list">
          <button
            v-for="item in articles"
            :key="item.id"
            class="ub-card ub-card--interactive row"
            @click="open(item.slug)"
          >
            <div>
              <strong>{{ item.title }}</strong>
              <p>{{ item.summary }}</p>
              <span class="meta">{{ item.views }} 次阅读</span>
            </div>
            <span class="arrow">→</span>
          </button>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.c-nav {
  position: sticky;
  top: 0;
  z-index: 5;
  background: var(--ub-canvas);
  border-bottom: 1px solid var(--ub-hairline);
  padding-block: 10px;
}

.icon-placeholder {
  width: 44px;
  height: 44px;
}
.hero {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  margin: 18px 0;
  color: var(--ub-link);
}
.hero h1 {
  margin: 0 0 4px;
  font-size: 22px;
  color: var(--ub-ink);
}
.hero p {
  margin: 0;
  color: var(--ub-sub);
  font-size: 13px;
  line-height: 1.6;
}
.search {
  display: flex;
  align-items: center;
  gap: 8px;
  border: 1px solid var(--ub-hairline);
  background: var(--ub-surface);
  border-radius: 12px;
  padding: 8px 10px;
}
.search input {
  flex: 1;
  border: 0;
  outline: 0;
  background: none;
  font: inherit;
  color: inherit;
  min-width: 0;
}

.cats {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin: 14px 0 18px;
}
.ub-pill span {
  opacity: 0.75;
  font-variant-numeric: tabular-nums;
}
.ub-pill.active {
  background: var(--ub-blue-deep);
  border-color: transparent;
  color: #fff;
  box-shadow: var(--ub-shadow-primary);
}

.featured h3 {
  margin: 0 0 10px;
  font-size: 14px;
}
.featured-card {
  display: block;
  width: 100%;
  text-align: left;
  padding: 16px;
  border-radius: 16px;
  margin-bottom: 10px;
  cursor: pointer;
  font: inherit;
}
.featured-card strong {
  display: block;
  margin-bottom: 4px;
}
.featured-card span {
  color: var(--ub-sub);
  font-size: 12px;
}
.list {
  display: grid;
  gap: 10px;
}
.row {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 12px;
  width: 100%;
  text-align: left;
  padding: 16px;
  border-radius: 16px;
  cursor: pointer;
  font: inherit;
}
.row strong {
  font-size: 14px;
}
.row p {
  margin: 5px 0;
  color: var(--ub-sub);
  font-size: 12px;
  line-height: 1.5;
}
.row .meta {
  color: var(--ub-faint);
  font-size: 11px;
}
.arrow {
  align-self: center;
  color: var(--ub-link);
}
.article .link {
  margin-left: -8px;
  color: var(--ub-link);
}
.crumb {
  margin-top: 14px;
  color: var(--ub-link);
  font-size: 12px;
}
.article h2 {
  margin: 8px 0;
  font-size: 22px;
}
.summary {
  color: var(--ub-sub);
  font-size: 13px;
  line-height: 1.6;
}
.content {
  white-space: pre-wrap;
  line-height: 1.8;
  font-size: 14px;
  margin: 18px 0;
}
.content.markdown {
  white-space: normal;
}
.content.markdown :deep(pre) {
  overflow: auto;
  padding: 10px;
  border-radius: 10px;
  background: var(--ub-field-soft);
}
.content.markdown :deep(a) {
  color: var(--ub-link);
}
.article-images {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 10px 0 18px;
}
.article-image {
  width: min(100%, 320px);
  border-radius: 12px;
  border: 1px solid var(--ub-hairline);
}
.tags {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}

.feedback {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
  margin-top: 22px;
  padding-top: 16px;
  border-top: 1px solid var(--ub-hairline);
  font-size: 12px;
}

.ticket {
  margin-top: 18px;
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

.c-nav .c-nav-title {
  flex: 1;
  text-align: center;
}
.hero {
  margin: 8px 0 20px;
  align-items: center;
  color: var(--ub-link);
}
.hero > svg {
  box-sizing: content-box;
  padding: 12px;
  border-radius: 14px;
  background: var(--ub-blue-soft);
  flex-shrink: 0;
}
.hero h1 {
  font-size: 26px;
  font-weight: 650;
  letter-spacing: -0.02em;
  color: var(--ub-ink);
}
.hero p {
  color: var(--ub-sub);
  font-size: 15px;
}
.search {
  background: var(--ub-surface);
  border-color: var(--ub-hairline);
  border-radius: 16px;
  padding: 6px 6px 6px 14px;
  color: var(--ub-faint);
}
.search:focus-within {
  border-color: var(--ub-focus);
  box-shadow: var(--ub-focus-ring);
}
.search input {
  min-height: 44px;
  color: var(--ub-ink);
  font-size: 16px;
}
.search input::placeholder {
  color: var(--ub-faint);
}
.featured h3 {
  font-size: 16px;
  font-weight: 650;
  color: var(--ub-ink);
}
.featured-card strong,
.row strong {
  font-size: 15px;
  font-weight: 650;
  color: var(--ub-ink);
}
.featured-card span,
.row p {
  color: var(--ub-sub);
  font-size: 13px;
}
.row .meta {
  color: var(--ub-faint);
  font-variant-numeric: tabular-nums;
}
.arrow {
  color: var(--ub-link);
}
.article {
  padding: 24px;
}
.crumb {
  color: var(--ub-link);
  font-weight: 600;
}
.article h2 {
  font-size: 24px;
  font-weight: 650;
  letter-spacing: -0.02em;
  color: var(--ub-ink);
}
.summary {
  color: var(--ub-sub);
  font-size: 15px;
}
.content {
  color: var(--ub-ink);
  font-size: 15px;
  max-width: 680px;
}
.content.markdown :deep(pre) {
  background: var(--ub-field-soft);
  border-radius: 12px;
}
.content.markdown :deep(a) {
  color: var(--ub-link);
}
.article-image {
  border-color: var(--ub-hairline);
  border-radius: 12px;
}
.feedback {
  border-top-color: var(--ub-hairline);
  color: var(--ub-sub);
  font-size: 13px;
}
</style>
