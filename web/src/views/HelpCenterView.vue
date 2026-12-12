<script setup>
import { computed, onMounted, ref, useId } from 'vue'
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
const searchFailed = ref(false)
let searchVersion = 0
const searchHintId = useId()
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
  const version = ++searchVersion
  article.value = null
  searchFailed.value = false
  loading.value = true
  try {
    const rows = await helpApi.articles({
      category: category.value,
      q: q.value.trim(),
    })
    if (version === searchVersion) articles.value = rows
  } catch {
    if (version === searchVersion) searchFailed.value = true
  } finally {
    if (version === searchVersion) loading.value = false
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
  const target = article.value
  const comment = target.my_feedback?.comment || ''
  try {
    await helpApi.feedback(target.slug, { helpful, comment })
    if (article.value !== target) return
    target.my_feedback = { helpful, comment }
    toast(helpful ? '已标记为有帮助' : '已记录，我们会继续改进')
  } catch (e) {
    if (article.value === target) toast(e.message)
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
  <div class="ub-r2">
    <div class="nav">
      <button class="icon" aria-label="返回客服中心" @click="router.push('/support')">
        <ArrowLeft :size="20" />
      </button>
      <div class="nav-title">帮助中心</div>
      <span class="icon-placeholder" />
    </div>
    <div class="page">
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
          aria-label="搜索帮助文章"
          :aria-describedby="searchHintId"
          placeholder="输入关键词"
          @keyup.enter="search"
        />
        <button @click="search">搜索</button>
      </div>
      <p :id="searchHintId" class="search-hint">例如：人工订单、Token、退款</p>
      <div class="cats">
        <button
          v-for="cat in categories"
          :key="cat.id"
          :class="['cat', { active: category === cat.slug }]"
          @click="selectCategory(cat.slug)"
        >
          {{ cat.name }}<span>{{ cat.article_count }}</span>
        </button>
      </div>

      <div v-if="article" class="article card">
        <button class="link" @click="article = null">← 返回列表</button>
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
          <span v-for="t in article.tags" :key="t">{{ t }}</span>
        </div>
        <div class="feedback">
          <span>{{ article.my_feedback ? '你的反馈已记录' : '这篇内容对你有帮助吗？' }}</span>
          <button :disabled="feedbackBusy" @click="sendFeedback(true)">
            <ThumbsUp :size="15" /> 有帮助
          </button>
          <button :disabled="feedbackBusy" @click="sendFeedback(false)">
            <ThumbsDown :size="15" /> 没解决
          </button>
        </div>
        <button class="ticket" @click="router.push('/support')">仍然没解决？提交客服工单</button>
      </div>

      <template v-else>
        <div v-if="!loading && !searchFailed && !q && featured.length" class="featured">
          <h3>常见问题</h3>
          <button
            v-for="item in featured"
            :key="item.id"
            class="featured-card"
            @click="open(item.slug)"
          >
            <strong>{{ item.title }}</strong>
            <span>{{ item.summary }}</span>
          </button>
        </div>
        <div v-if="loading" class="empty">读取中…</div>
        <div v-else-if="searchFailed" class="empty" role="alert">
          帮助文章暂时无法读取。<button class="link" @click="search">重试搜索</button>
        </div>
        <div v-else-if="!articles.length" class="empty">
          没有找到相关文章，可以换个关键词。
          <button class="link" @click="router.push('/support')">前往客服工单</button>
        </div>
        <div v-else class="list">
          <button v-for="item in articles" :key="item.id" class="row" @click="open(item.slug)">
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
.page {
  max-width: 860px;
  margin: 0 auto;
  padding: 12px 18px 80px;
}
.nav {
  position: sticky;
  top: 0;
  z-index: 5;
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  background: var(--bg, #f7f8f6);
}
.nav-title {
  flex: 1;
  text-align: center;
  font-weight: 700;
}
.icon,
.icon-placeholder {
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  border: 0;
  background: none;
  color: inherit;
}
.hero {
  display: flex;
  gap: 12px;
  align-items: flex-start;
  margin: 18px 0;
  color: #2f6b4f;
}
.hero h1 {
  margin: 0 0 4px;
  font-size: 22px;
  color: var(--text, #1f2933);
}
.hero p {
  margin: 0;
  color: var(--muted, #6b7280);
  font-size: 13px;
  line-height: 1.6;
}
.search {
  display: flex;
  align-items: center;
  gap: 8px;
  border: 1px solid var(--line, #e6e8e2);
  background: var(--card, #fff);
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
.search button {
  border: 0;
  border-radius: 8px;
  background: #2f6b4f;
  color: #fff;
  padding: 7px 12px;
  cursor: pointer;
}
.search-hint {
  margin: 6px 0 0;
  color: var(--sub);
  font-size: 13px;
  line-height: 1.6;
  overflow-wrap: anywhere;
}
.cats {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin: 14px 0 18px;
}
.cat {
  display: inline-flex;
  gap: 6px;
  align-items: center;
  border: 1px solid var(--line, #e6e8e2);
  background: var(--card, #fff);
  border-radius: 999px;
  padding: 7px 12px;
  color: inherit;
  cursor: pointer;
  font-size: 13px;
}
.cat span {
  color: var(--muted, #6b7280);
  font-size: 11px;
}
.cat.active {
  border-color: #2f6b4f;
  color: #2f6b4f;
  background: rgba(47, 107, 79, 0.07);
}
.card {
  background: var(--card, #fff);
  border: 1px solid var(--line, #e6e8e2);
  border-radius: 16px;
  padding: 20px;
}
.featured h3 {
  margin: 0 0 10px;
  font-size: 14px;
}
.featured-card {
  display: block;
  width: 100%;
  text-align: left;
  border: 1px solid var(--line, #e6e8e2);
  background: var(--card, #fff);
  border-radius: 12px;
  padding: 12px;
  margin-bottom: 8px;
  cursor: pointer;
}
.featured-card strong {
  display: block;
  margin-bottom: 4px;
}
.featured-card span {
  color: var(--muted, #6b7280);
  font-size: 12px;
}
.list {
  display: grid;
  gap: 10px;
}
.row {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  width: 100%;
  text-align: left;
  border: 1px solid var(--line, #e6e8e2);
  background: var(--card, #fff);
  border-radius: 12px;
  padding: 14px;
  cursor: pointer;
  color: inherit;
}
.row strong {
  font-size: 14px;
}
.row p {
  margin: 5px 0;
  color: var(--muted, #6b7280);
  font-size: 12px;
  line-height: 1.5;
}
.row .meta {
  color: #9ca3af;
  font-size: 11px;
}
.arrow {
  align-self: center;
  color: #2f6b4f;
}
.article .link {
  border: 0;
  background: none;
  color: #2f6b4f;
  padding: 0;
  font-size: 12px;
  cursor: pointer;
}
.crumb {
  margin-top: 14px;
  color: #2f6b4f;
  font-size: 12px;
}
.article h2 {
  margin: 8px 0;
  font-size: 22px;
}
.summary {
  color: var(--muted, #6b7280);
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
  background: #f3f5f1;
}
.content.markdown :deep(a) {
  color: #2f6b4f;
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
  border: 1px solid var(--line, #e6e8e2);
}
.tags {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}
.tags span {
  background: #f1f4ec;
  border-radius: 999px;
  padding: 4px 8px;
  font-size: 11px;
  color: #4b5563;
}
.feedback {
  display: flex;
  gap: 8px;
  align-items: center;
  flex-wrap: wrap;
  margin-top: 22px;
  padding-top: 16px;
  border-top: 1px solid var(--line, #e6e8e2);
  font-size: 12px;
}
.feedback button {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid var(--line, #e6e8e2);
  background: none;
  border-radius: 8px;
  padding: 6px 9px;
  cursor: pointer;
  color: inherit;
}
.ticket {
  margin-top: 18px;
  border: 1px solid #2f6b4f;
  background: rgba(47, 107, 79, 0.08);
  color: #2f6b4f;
  border-radius: 10px;
  padding: 9px 12px;
  font-weight: 600;
  cursor: pointer;
}
.empty {
  padding: 32px;
  text-align: center;
  color: var(--muted, #6b7280);
  font-size: 13px;
}
</style>

<style scoped>
.ub-r2 {
  min-width: 0;
}
.ub-r2 :is(a, button, input, textarea, select, [tabindex]):focus-visible {
  outline: 2px solid var(--primary, #2866d2);
  outline-offset: 3px;
}
.ub-r2 .tnum {
  font-variant-numeric: tabular-nums;
}
@keyframes ub-local-in {
  from {
    opacity: 0.5;
    transform: translateY(4px);
  }
  to {
    opacity: 1;
    transform: none;
  }
}
@media (prefers-reduced-motion: reduce) {
  .ub-r2 :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
.ub-r2 .search {
  min-width: 0;
}
.ub-r2 .cats {
  gap: 8px;
}
.ub-r2 .category {
  min-height: 40px;
}
.ub-r2 .featured-card {
  border: 1px solid var(--line);
  border-radius: 15px;
  transition: border-color 0.2s;
}
.ub-r2 .article .content {
  line-height: 1.85;
  overflow-wrap: anywhere;
}
.ub-r2 .article-image {
  max-width: 100%;
  border-radius: 11px;
}
.ub-r2 .feedback {
  border: 1px solid var(--line);
  border-radius: 13px;
  padding: 14px;
}
.ub-r2 .row {
  gap: 10px;
}
.ub-r2 .row .arrow {
  transition: transform 0.2s;
}
@media (hover: hover) {
  .ub-r2 .row:hover .arrow {
    transform: translateX(3px);
  }
  .ub-r2 .featured-card:hover {
    border-color: var(--primary);
  }
}
</style>
