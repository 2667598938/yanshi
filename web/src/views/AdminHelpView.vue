<script setup>
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, BookOpen, FolderPlus, Plus, RefreshCw, X } from 'lucide-vue-next'
import { adminHelpApi } from '../api'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const tab = ref('articles')
const loading = ref(true)
const summary = ref(null)
const categories = ref([])
const articles = ref([])
const feedback = ref([])
const feedbackFilter = ref('open')
const feedbackNotes = ref({})
const feedbackQuery = ref('')
const feedbackTotal = ref(0)
const feedbackOffset = ref(0)
const feedbackLoading = ref(false)
const feedbackPageSize = 20
const showArticle = ref(false)
const showCategory = ref(false)
const editingId = ref(null)
const saving = ref(false)

const emptyArticle = () => ({
  category_id: '',
  title: '',
  slug: '',
  summary: '',
  content: '',
  tags: '',
  featured: false,
  sort_order: 0,
})
const emptyCategory = () => ({ name: '', slug: '', description: '', sort_order: 0 })
const articleForm = reactive(emptyArticle())
const categoryForm = reactive(emptyCategory())

function fmtDate(value) {
  return value ? new Date(value).toLocaleString() : ''
}

const publishedCount = computed(() => articles.value.filter((x) => x.status === 'published').length)
const feedbackHasMore = computed(
  () => feedbackOffset.value + feedback.value.length < feedbackTotal.value,
)

async function load() {
  loading.value = true
  try {
    const [s, c, a, f] = await Promise.all([
      adminHelpApi.summary(),
      adminHelpApi.categories(),
      adminHelpApi.articles(),
      adminHelpApi.feedback({
        status: feedbackFilter.value,
        q: feedbackQuery.value,
        offset: 0,
        limit: feedbackPageSize,
        paged: true,
      }),
    ])
    summary.value = s
    categories.value = c
    articles.value = a
    feedback.value = f.items
    feedbackTotal.value = f.total
    feedbackOffset.value = 0
    if (!articleForm.category_id && c.length) articleForm.category_id = c[0].id
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}
function openCreateArticle() {
  Object.assign(articleForm, emptyArticle())
  if (categories.value.length) articleForm.category_id = categories.value[0].id
  editingId.value = null
  showArticle.value = true
}
async function openEditArticle(row) {
  try {
    const detail = await adminHelpApi.article(row.id)
    Object.assign(articleForm, {
      category_id: detail.category_id,
      title: detail.title,
      slug: detail.slug,
      summary: detail.summary,
      content: detail.content,
      tags: (detail.tags || []).join(','),
      featured: detail.featured,
      sort_order: detail.sort_order,
    })
    editingId.value = row.id
    showArticle.value = true
  } catch (e) {
    toast(e.message)
  }
}
async function saveArticle() {
  saving.value = true
  try {
    const body = {
      category_id: Number(articleForm.category_id),
      title: articleForm.title.trim(),
      slug: articleForm.slug.trim(),
      summary: articleForm.summary.trim(),
      content: articleForm.content,
      tags: articleForm.tags
        .split(',')
        .map((x) => x.trim())
        .filter(Boolean),
      featured: articleForm.featured,
      sort_order: Number(articleForm.sort_order || 0),
    }
    if (editingId.value) await adminHelpApi.patchArticle(editingId.value, body)
    else await adminHelpApi.createArticle(body)
    toast('文章已保存为草稿')
    showArticle.value = false
    await load()
  } catch (e) {
    toast(e.message)
  } finally {
    saving.value = false
  }
}
async function publish(row) {
  try {
    await adminHelpApi.publish(row.id)
    toast('文章已发布')
    await load()
  } catch (e) {
    toast(e.message)
  }
}
async function unpublish(row) {
  try {
    await adminHelpApi.unpublish(row.id)
    toast('文章已转为草稿')
    await load()
  } catch (e) {
    toast(e.message)
  }
}
async function saveCategory() {
  saving.value = true
  try {
    await adminHelpApi.createCategory({
      name: categoryForm.name.trim(),
      slug: categoryForm.slug.trim(),
      description: categoryForm.description.trim(),
      sort_order: Number(categoryForm.sort_order || 0),
    })
    toast('分类已创建')
    showCategory.value = false
    Object.assign(categoryForm, emptyCategory())
    await load()
  } catch (e) {
    toast(e.message)
  } finally {
    saving.value = false
  }
}
async function toggleCategory(row) {
  try {
    await adminHelpApi.patchCategory(row.id, { enabled: !row.enabled })
    toast(row.enabled ? '分类已停用' : '分类已启用')
    await load()
  } catch (e) {
    toast(e.message)
  }
}
async function loadFeedback(reset = false) {
  if (reset) feedbackOffset.value = 0
  feedbackLoading.value = true
  try {
    const page = await adminHelpApi.feedback({
      status: feedbackFilter.value,
      q: feedbackQuery.value,
      offset: feedbackOffset.value,
      limit: feedbackPageSize,
      paged: true,
    })
    feedback.value = page.items
    feedbackTotal.value = page.total
  } catch (e) {
    toast(e.message)
  } finally {
    feedbackLoading.value = false
  }
}
function searchFeedback() {
  loadFeedback(true)
}
function clearFeedbackSearch() {
  feedbackQuery.value = ''
  loadFeedback(true)
}
function nextFeedbackPage() {
  if (!feedbackHasMore.value) return
  feedbackOffset.value += feedbackPageSize
  loadFeedback()
}
function prevFeedbackPage() {
  if (feedbackOffset.value === 0) return
  feedbackOffset.value = Math.max(0, feedbackOffset.value - feedbackPageSize)
  loadFeedback()
}
async function handleFeedback(row, status) {
  try {
    await adminHelpApi.handleFeedback(row.id, {
      status,
      note: feedbackNotes.value[row.id] || '',
    })
    delete feedbackNotes.value[row.id]
    toast(status === 'handled' ? '反馈已标记处理' : '反馈已忽略')
    await loadFeedback(true)
    summary.value = await adminHelpApi.summary()
  } catch (e) {
    toast(e.message)
  }
}
onMounted(load)
</script>

<template>
  <div>
    <div class="nav">
      <button class="icon" @click="router.push('/admin')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">帮助中心</div>
      <button class="icon" :disabled="loading" @click="load"><RefreshCw :size="18" /></button>
    </div>
    <div class="page">
      <div class="intro">
        <div>
          <h2>客服知识库</h2>
          <p>分类、文章、发布与阅读反馈都在这里管理；用户端入口为 `/help`，与客服工单互通。</p>
        </div>
        <div class="actions">
          <button class="ghost" @click="showCategory = true">
            <FolderPlus :size="15" /> 新建分类
          </button>
          <button class="primary" @click="openCreateArticle"><Plus :size="15" /> 新建文章</button>
        </div>
      </div>

      <div v-if="summary" class="stats">
        <div>
          <b>{{ summary.articles }}</b><span>全部文章</span>
        </div>
        <div>
          <b>{{ summary.published }}</b><span>已发布</span>
        </div>
        <div>
          <b>{{ summary.views }}</b><span>累计阅读</span>
        </div>
        <div>
          <b>{{ summary.helpful }}</b><span>有帮助</span>
        </div>
        <div>
          <b>{{ summary.not_helpful }}</b><span>未解决</span>
        </div>
        <div>
          <b>{{ summary.feedback_open }}</b><span>待处理反馈</span>
        </div>
      </div>

      <div class="tabs">
        <button :class="{ active: tab === 'articles' }" @click="tab = 'articles'">
          文章 {{ publishedCount }}/{{ articles.length }}
        </button>
        <button :class="{ active: tab === 'categories' }" @click="tab = 'categories'">
          分类 {{ categories.length }}
        </button>
        <button :class="{ active: tab === 'feedback' }" @click="tab = 'feedback'">
          反馈 {{ summary?.feedback_open || 0 }}
        </button>
      </div>

      <div v-if="loading" class="empty">读取中…</div>
      <template v-else-if="tab === 'articles'">
        <div v-if="!articles.length" class="empty">
          <BookOpen :size="28" />
          <p>还没有文章</p>
        </div>
        <div v-else class="list">
          <article v-for="row in articles" :key="row.id" class="card">
            <div class="head">
              <strong>{{ row.title }}</strong>
              <span :class="['chip', row.status]">{{
                row.status === 'published' ? '已发布' : '草稿'
              }}</span>
            </div>
            <p class="summary">{{ row.summary || '未填写摘要' }}</p>
            <div class="meta">
              <span>{{ row.slug }}</span><span>{{ row.views }} 次阅读</span
              ><span v-if="row.featured">精选</span>
            </div>
            <div class="row-actions">
              <button class="ghost" @click="openEditArticle(row)">编辑</button>
              <button v-if="row.status !== 'published'" class="primary" @click="publish(row)">
                发布
              </button>
              <button v-else class="ghost" @click="unpublish(row)">转草稿</button>
            </div>
          </article>
        </div>
      </template>
      <template v-else-if="tab === 'categories'">
        <div class="list">
          <article v-for="row in categories" :key="row.id" class="card">
            <div class="head">
              <strong>{{ row.name }}</strong>
              <span :class="['chip', row.enabled ? 'published' : 'revoked']">{{
                row.enabled ? '启用' : '停用'
              }}</span>
            </div>
            <p class="summary">{{ row.description || '未填写说明' }}</p>
            <div class="meta">
              <span>{{ row.slug }}</span><span>{{ row.article_count }} 篇已发布</span>
            </div>
            <div class="row-actions">
              <button class="ghost" @click="toggleCategory(row)">
                {{ row.enabled ? '停用' : '启用' }}
              </button>
            </div>
          </article>
        </div>
      </template>

      <template v-else>
        <div class="feedback-toolbar">
          <select v-model="feedbackFilter" @change="loadFeedback(true)">
            <option value="open">待处理</option>
            <option value="handled">已处理</option>
            <option value="ignored">已忽略</option>
            <option value="">全部反馈</option>
          </select>
          <div class="feedback-search">
            <input
              v-model.trim="feedbackQuery"
              maxlength="100"
              placeholder="搜索评语、文章标题或用户"
              @keyup.enter="searchFeedback"
            />
            <button class="ghost" :disabled="feedbackLoading" @click="searchFeedback">搜索</button>
            <button v-if="feedbackQuery" class="ghost" @click="clearFeedbackSearch">清除</button>
          </div>
          <span class="feedback-count">
            共 {{ feedbackTotal }} 条<template v-if="feedbackLoading"> · 读取中…</template>
          </span>
        </div>
        <div v-if="!feedback.length" class="empty">
          <BookOpen :size="28" />
          <p>{{ feedbackQuery ? '没有匹配的反馈' : '当前筛选下没有反馈' }}</p>
        </div>
        <div v-else class="list">
          <article v-for="row in feedback" :key="row.id" class="card">
            <div class="head">
              <strong>{{ row.article_title }}</strong>
              <span :class="['chip', row.status]">
                {{
                  row.status === 'open' ? '待处理' : row.status === 'handled' ? '已处理' : '已忽略'
                }}
              </span>
            </div>
            <p class="summary">{{ row.comment || '未填写补充说明' }}</p>
            <div class="meta">
              <span>{{ row.user_nickname }}</span>
              <span>{{ row.helpful ? '有帮助' : '未解决' }}</span>
              <span>{{ fmtDate(row.created_at) }}</span>
            </div>
            <div v-if="row.status === 'open'" class="feedback-actions">
              <input
                v-model="feedbackNotes[row.id]"
                maxlength="500"
                placeholder="处理备注（选填，最多 500 字）"
              />
              <button class="primary" @click="handleFeedback(row, 'handled')">标记已处理</button>
              <button class="ghost" @click="handleFeedback(row, 'ignored')">忽略</button>
            </div>
            <div v-else class="feedback-result">
              <span v-if="row.admin_note">处理备注：{{ row.admin_note }}</span>
              <span>{{ fmtDate(row.handled_at) }}</span>
            </div>
          </article>
        </div>
        <div v-if="feedback.length" class="feedback-pagination">
          <button class="ghost" :disabled="feedbackOffset === 0" @click="prevFeedbackPage">
            上一页
          </button>
          <span>
            {{ feedbackOffset + 1 }}–{{ feedbackOffset + feedback.length }} / {{ feedbackTotal }}
          </span>
          <button class="ghost" :disabled="!feedbackHasMore" @click="nextFeedbackPage">
            下一页
          </button>
        </div>
      </template>

      <div v-if="showCategory" class="card form">
        <div class="head">
          <h3>新建分类</h3>
          <button class="icon" @click="showCategory = false"><X :size="18" /></button>
        </div>
        <div class="grid">
          <label>名称<input v-model="categoryForm.name" maxlength="40" /></label>
          <label
            >标识<input v-model="categoryForm.slug" placeholder="billing" maxlength="48"
          /></label>
          <label class="wide"
            >说明<input v-model="categoryForm.description" maxlength="200"
          /></label>
          <label>排序<input v-model.number="categoryForm.sort_order" type="number" /></label>
        </div>
        <div class="row-actions end">
          <button class="ghost" @click="showCategory = false">取消</button>
          <button class="primary" :disabled="saving" @click="saveCategory">
            {{ saving ? '保存中…' : '创建' }}
          </button>
        </div>
      </div>

      <div v-if="showArticle" class="card form">
        <div class="head">
          <h3>{{ editingId ? '编辑文章' : '新建文章' }}</h3>
          <button class="icon" @click="showArticle = false"><X :size="18" /></button>
        </div>
        <div class="grid">
          <label
            >分类<select v-model="articleForm.category_id">
              <option v-for="c in categories" :key="c.id" :value="c.id">{{ c.name }}</option>
            </select></label
          >
          <label
            >标识<input
              v-model="articleForm.slug"
              placeholder="manual-order-payment"
              maxlength="64"
          /></label>
          <label class="wide">标题<input v-model="articleForm.title" maxlength="120" /></label>
          <label class="wide">摘要<input v-model="articleForm.summary" maxlength="240" /></label>
          <label class="wide"
            >正文<textarea v-model="articleForm.content" rows="10" maxlength="20000" />
          </label>
          <label class="wide"
            >标签<input v-model="articleForm.tags" placeholder="逗号分隔"
          /></label>
          <label>排序<input v-model.number="articleForm.sort_order" type="number" /></label>
          <label class="check"
            ><input v-model="articleForm.featured" type="checkbox" /> 设为精选</label
          >
        </div>
        <div class="row-actions end">
          <button class="ghost" @click="showArticle = false">取消</button>
          <button class="primary" :disabled="saving" @click="saveArticle">
            {{ saving ? '保存中…' : '保存草稿' }}
          </button>
        </div>
      </div>
      <p class="fine">正文当前按纯文本渲染；发布后才对用户可见，停用分类会同时隐藏其下文章。</p>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 1000px;
  margin: 0 auto;
  padding: 14px 18px 80px;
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
.icon {
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  border: 0;
  background: none;
  color: inherit;
}
.intro {
  display: flex;
  justify-content: space-between;
  gap: 16px;
  align-items: flex-start;
  margin: 10px 0 18px;
}
.intro h2 {
  margin: 0 0 5px;
  font-size: 20px;
}
.intro p {
  margin: 0;
  max-width: 620px;
  color: var(--muted, #6b7280);
  font-size: 13px;
  line-height: 1.55;
}
.actions,
.row-actions {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
.stats {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(110px, 1fr));
  gap: 10px;
  margin-bottom: 18px;
}
.stats div {
  background: #f6f8f2;
  border-radius: 12px;
  padding: 12px;
}
.stats b {
  display: block;
  font-size: 20px;
}
.stats span {
  color: var(--muted, #6b7280);
  font-size: 12px;
}
.tabs {
  display: flex;
  gap: 8px;
  margin-bottom: 12px;
}
.tabs button {
  border: 1px solid var(--line, #e6e8e2);
  background: var(--card, #fff);
  border-radius: 9px;
  padding: 7px 12px;
  cursor: pointer;
  color: inherit;
  font-size: 13px;
}
.tabs button.active {
  border-color: #2f6b4f;
  color: #2f6b4f;
  background: rgba(47, 107, 79, 0.07);
}
.list {
  display: grid;
  gap: 12px;
}
.card {
  border: 1px solid var(--line, #e6e8e2);
  border-radius: 16px;
  background: var(--card, #fff);
  padding: 16px;
  margin-bottom: 12px;
}
.head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
}
.chip {
  padding: 4px 8px;
  border-radius: 999px;
  background: #f1f3ee;
  font-size: 12px;
}
.chip.published {
  background: #e5f5eb;
  color: #2f6b4f;
}
.chip.revoked {
  background: #f1f3ee;
  color: #6b7280;
}
.summary {
  margin: 8px 0;
  color: var(--muted, #6b7280);
  font-size: 13px;
  line-height: 1.55;
}
.meta {
  display: flex;
  gap: 14px;
  color: #9ca3af;
  font-size: 11px;
  margin-bottom: 10px;
}
.primary,
.ghost {
  border: 1px solid transparent;
  border-radius: 9px;
  padding: 7px 11px;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
}
.primary {
  background: #2f6b4f;
  color: #fff;
}
.ghost {
  background: transparent;
  border-color: var(--line, #e6e8e2);
  color: inherit;
}
.form {
  margin-top: 18px;
}
.grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 12px;
  margin-top: 14px;
}
.grid label {
  display: grid;
  gap: 5px;
  font-size: 13px;
  color: var(--muted, #6b7280);
}
.grid input,
.grid select,
.grid textarea {
  width: 100%;
  box-sizing: border-box;
  border: 1px solid var(--line, #e6e8e2);
  border-radius: 8px;
  padding: 8px 9px;
  font: inherit;
  color: inherit;
  background: var(--card, #fff);
}
.grid .wide {
  grid-column: 1 / -1;
}
.grid .check {
  display: flex;
  align-items: center;
  gap: 6px;
}
.grid .check input {
  width: auto;
}
.row-actions.end {
  justify-content: flex-end;
  margin-top: 14px;
}
.empty {
  padding: 40px;
  text-align: center;
  color: var(--muted, #6b7280);
}
.fine {
  color: var(--muted, #6b7280);
  font-size: 12px;
  line-height: 1.6;
}
@media (max-width: 680px) {
  .grid {
    grid-template-columns: 1fr;
  }
  .intro {
    flex-direction: column;
  }
}

.feedback-toolbar {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
  margin-bottom: 10px;
}
.feedback-toolbar select {
  width: 150px;
}
.feedback-search {
  display: flex;
  flex: 1;
  gap: 6px;
  min-width: 260px;
}
.feedback-search input {
  flex: 1;
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid var(--line, #e6e8e2);
  border-radius: 8px;
}
.feedback-count {
  color: var(--muted, #6b7280);
  font-size: 12px;
}
.feedback-pagination {
  display: flex;
  justify-content: center;
  align-items: center;
  gap: 12px;
  margin-top: 12px;
  color: var(--muted, #6b7280);
  font-size: 12px;
}
.feedback-actions {
  display: grid;
  grid-template-columns: 1fr auto auto;
  gap: 8px;
  align-items: center;
  margin-top: 10px;
}
.feedback-actions input {
  min-width: 0;
  padding: 8px 10px;
  border: 1px solid var(--line, #e6e8e2);
  border-radius: 8px;
}
.feedback-result {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 8px;
  color: var(--muted, #6b7280);
  font-size: 12px;
}
.chip.open {
  background: #fff4e5;
  color: #9a5b00;
}
.chip.handled {
  background: #e5f5eb;
  color: #2f6b4f;
}
.chip.ignored {
  background: #f1f3ee;
  color: #6b7280;
}
</style>
