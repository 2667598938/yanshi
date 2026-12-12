<script setup>
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowLeft,
  BookOpen,
  Download,
  FolderPlus,
  History,
  ImagePlus,
  Plus,
  RefreshCw,
  Trash2,
  X,
} from 'lucide-vue-next'
import { adminHelpApi, attachmentApi } from '../api'
import BlobImage from '../components/BlobImage.vue'
import RichTextEditor from '../components/RichTextEditor.vue'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const route = useRoute()
const queue = computed(() =>
  ['drafts', 'feedback-open'].includes(route.query.queue) ? route.query.queue : '',
)
const tab = ref(queue.value === 'feedback-open' ? 'feedback' : 'articles')
const draftOffset = ref(0)
function selectTab(next) {
  if (queue.value) router.replace({ query: { ...route.query, queue: undefined } })
  tab.value = next
}
function changeFeedbackStatus() {
  if (queue.value === 'feedback-open' && feedbackFilter.value !== 'open') selectTab('feedback')
  else loadFeedback(true)
}
async function pageDrafts(delta) {
  draftOffset.value = Math.max(0, draftOffset.value + delta)
  await load()
}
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
const uploading = ref(false)
const selectedFeedback = ref([])
const bulkStatus = ref('handled')
const bulkNote = ref('')
const bulkBusy = ref(false)
const historyFor = ref(null)
const historyRows = ref([])
const historyLoading = ref(false)
const revisionsFor = ref(null)
const revisions = ref([])
const revisionsLoading = ref(false)

const emptyArticle = () => ({
  category_id: '',
  title: '',
  slug: '',
  summary: '',
  content: '',
  content_format: 'plain',
  image_keys: [],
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

let listRequest = 0
async function load() {
  const request = ++listRequest
  loading.value = true
  try {
    const [s, c, a, f] = await Promise.all([
      adminHelpApi.summary(),
      adminHelpApi.categories(),
      adminHelpApi.articles(
        queue.value === 'drafts' ? { status: 'draft', offset: draftOffset.value } : {},
      ),
      adminHelpApi.feedback({
        status: feedbackFilter.value,
        q: feedbackQuery.value,
        offset: 0,
        limit: feedbackPageSize,
        paged: true,
      }),
    ])
    if (request !== listRequest) return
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
    if (request === listRequest) loading.value = false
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
      content_format: detail.content_format || 'plain',
      image_keys: [...(detail.image_keys || [])],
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
      content_format: articleForm.content_format,
      image_keys: [...articleForm.image_keys],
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
async function uploadArticleImages(event) {
  const files = [...(event.target.files || [])]
  event.target.value = ''
  if (!files.length || uploading.value) return
  uploading.value = true
  try {
    for (const file of files) {
      if (articleForm.image_keys.length >= 9) break
      const row = await attachmentApi.uploadImage(file, 'ops')
      articleForm.image_keys.push(row.key)
    }
    toast('图片已加入文章')
  } catch (e) {
    toast(e.message)
  } finally {
    uploading.value = false
  }
}
function removeArticleImage(key) {
  articleForm.image_keys = articleForm.image_keys.filter((item) => item !== key)
}
async function uploadBodyImage(file) {
  const row = await attachmentApi.uploadImage(file, 'ops')
  return attachmentApi.viewUrl(row.key)
}
async function loadRevisions(row) {
  revisionsFor.value = row
  revisions.value = []
  revisionsLoading.value = true
  try {
    revisions.value = await adminHelpApi.revisions(row.id)
  } catch (e) {
    toast(e.message)
  } finally {
    revisionsLoading.value = false
  }
}
async function restoreRevision(item) {
  if (!revisionsFor.value) return
  if (!window.confirm(`恢复到 v${item.version}？当前内容会另存为新版本。`)) return
  try {
    await adminHelpApi.restoreRevision(revisionsFor.value.id, item.id)
    toast('已恢复历史版本')
    revisionsFor.value = null
    await load()
  } catch (e) {
    toast(e.message)
  }
}
async function loadHistory(row) {
  historyFor.value = row
  historyRows.value = []
  historyLoading.value = true
  try {
    historyRows.value = await adminHelpApi.feedbackHistory(row.id)
  } catch (e) {
    toast(e.message)
  } finally {
    historyLoading.value = false
  }
}
function toggleFeedback(id) {
  selectedFeedback.value = selectedFeedback.value.includes(id)
    ? selectedFeedback.value.filter((x) => x !== id)
    : [...selectedFeedback.value, id]
}
function toggleAllFeedback() {
  const ids = feedback.value.map((row) => row.id)
  selectedFeedback.value = selectedFeedback.value.length === ids.length ? [] : ids
}
async function bulkHandle() {
  if (!selectedFeedback.value.length || bulkBusy.value) return
  bulkBusy.value = true
  try {
    const result = await adminHelpApi.bulkFeedback({
      ids: selectedFeedback.value,
      status: bulkStatus.value,
      note: bulkNote.value,
    })
    toast(`已批量处置 ${result.updated} 条反馈`)
    selectedFeedback.value = []
    bulkNote.value = ''
    await loadFeedback(true)
    summary.value = await adminHelpApi.summary()
  } catch (e) {
    toast(e.message)
  } finally {
    bulkBusy.value = false
  }
}
async function exportFeedback() {
  try {
    const { res } = await adminHelpApi.exportFeedback({
      status: feedbackFilter.value,
      q: feedbackQuery.value,
    })
    const blob = await res.blob()
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = 'help-feedback.csv'
    link.click()
    URL.revokeObjectURL(url)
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
  if (reset) {
    feedbackOffset.value = 0
    selectedFeedback.value = []
  }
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
watch(queue, (next) => {
  draftOffset.value = 0
  if (next) {
    tab.value = next === 'feedback-open' ? 'feedback' : 'articles'
    feedbackFilter.value = 'open'
    feedbackQuery.value = ''
  }
  selectedFeedback.value = []
  load()
})
onMounted(load)
</script>

<template>
  <div class="ub-studio">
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
        <button :class="{ active: tab === 'articles' }" @click="selectTab('articles')">
          文章 {{ summary?.published ?? publishedCount }}/{{ summary?.articles ?? articles.length }}
        </button>
        <button :class="{ active: tab === 'categories' }" @click="selectTab('categories')">
          分类 {{ categories.length }}
        </button>
        <button :class="{ active: tab === 'feedback' }" @click="selectTab('feedback')">
          反馈 {{ summary?.feedback_open || 0 }}
        </button>
      </div>

      <div v-if="loading" class="empty">读取中…</div>
      <template v-else-if="tab === 'articles'">
        <div v-if="queue === 'drafts'" class="feedback-toolbar">
          <strong>文章草稿</strong
          ><button class="ghost" @click="selectTab('articles')">查看全部文章</button>
          <button v-if="draftOffset" class="ghost" @click="pageDrafts(-100)">上一页草稿</button>
          <button
            v-if="
              draftOffset + articles.length < (summary?.articles || 0) - (summary?.published || 0)
            "
            class="ghost"
            @click="pageDrafts(100)"
          >
            {{ '下一页草稿' }}
          </button>
        </div>
        <div v-if="!articles.length" class="empty">
          <BookOpen :size="28" />
          <p>{{ queue === 'drafts' ? '没有待发布的草稿' : '还没有文章' }}</p>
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
              <button class="ghost" @click="loadRevisions(row)"><History :size="14" /> 版本</button>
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
          <select v-model="feedbackFilter" aria-label="反馈状态" @change="changeFeedbackStatus">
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
          <button class="ghost" @click="exportFeedback"><Download :size="14" /> 导出 CSV</button>
        </div>
        <div v-if="feedback.length" class="bulk-bar">
          <label class="check">
            <input
              type="checkbox"
              :checked="selectedFeedback.length === feedback.length"
              @change="toggleAllFeedback"
            />
            全选
          </label>
          <span>已选 {{ selectedFeedback.length }} 条</span>
          <select v-model="bulkStatus">
            <option value="handled">标记已处理</option>
            <option value="ignored">忽略</option>
          </select>
          <input v-model="bulkNote" maxlength="500" placeholder="批量备注（选填）" />
          <button
            class="primary"
            :disabled="!selectedFeedback.length || bulkBusy"
            @click="bulkHandle"
          >
            {{ bulkBusy ? '处理中…' : '批量处置' }}
          </button>
        </div>
        <div v-if="!feedback.length" class="empty">
          <BookOpen :size="28" />
          <p>{{ feedbackQuery ? '没有匹配的反馈' : '当前筛选下没有反馈' }}</p>
        </div>
        <div v-else class="list">
          <article v-for="row in feedback" :key="row.id" class="card">
            <div class="head">
              <label class="check feedback-check">
                <input
                  type="checkbox"
                  :checked="selectedFeedback.includes(row.id)"
                  @change="toggleFeedback(row.id)"
                />
              </label>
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
              <span>{{ row.handled_by_nickname || '客服' }} · {{ fmtDate(row.handled_at) }}</span>
            </div>
            <button class="history-link" @click="loadHistory(row)">
              <History :size="13" /> 处理历史
            </button>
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
          <label
            >正文格式<select v-model="articleForm.content_format">
              <option value="plain">纯文本</option>
              <option value="markdown">Markdown（标题/列表/链接）</option>
              <option value="html">可视化富文本</option>
            </select></label
          >
          <div v-if="articleForm.content_format === 'html'" class="wide">
            <span class="field-label">正文（可视化编辑）</span>
            <RichTextEditor
              v-model="articleForm.content"
              :image-uploader="uploadBodyImage"
              placeholder="写帮助正文，可加粗、列表、引用和插图…"
            />
          </div>
          <label v-else class="wide"
            >正文<textarea v-model="articleForm.content" rows="12" maxlength="20000" />
          </label>
          <div class="wide image-field">
            <div class="image-head">
              <span>文章配图（公开运营图片，最多 9 张）</span>
              <label class="upload-label">
                <ImagePlus :size="14" />
                {{ uploading ? '上传中…' : '添加图片' }}
                <input
                  type="file"
                  accept="image/*"
                  multiple
                  :disabled="uploading || articleForm.image_keys.length >= 9"
                  @change="uploadArticleImages"
                />
              </label>
            </div>
            <div v-if="articleForm.image_keys.length" class="image-list">
              <div v-for="key in articleForm.image_keys" :key="key" class="image-item">
                <BlobImage :src="key" alt="文章配图" />
                <button type="button" class="remove" @click="removeArticleImage(key)">
                  <Trash2 :size="13" />
                </button>
              </div>
            </div>
          </div>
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
      <div v-if="revisionsFor" class="card form">
        <div class="head">
          <h3>版本历史 · {{ revisionsFor.title }}</h3>
          <button class="icon" @click="revisionsFor = null"><X :size="18" /></button>
        </div>
        <div v-if="revisionsLoading" class="empty small">读取中…</div>
        <div v-else-if="!revisions.length" class="empty small">还没有保存版本</div>
        <div v-else class="revision-list">
          <div v-for="item in revisions" :key="item.id" class="revision-row">
            <div>
              <strong>v{{ item.version }} · {{ item.title }}</strong>
              <span>{{ fmtDate(item.created_at) }} · {{ item.status }}</span>
            </div>
            <button class="ghost" @click="restoreRevision(item)">恢复此版</button>
          </div>
        </div>
      </div>

      <div v-if="historyFor" class="card form">
        <div class="head">
          <h3>处理历史 · {{ historyFor.article_title }}</h3>
          <button class="icon" @click="historyFor = null"><X :size="18" /></button>
        </div>
        <div v-if="historyLoading" class="empty small">读取中…</div>
        <div v-else-if="!historyRows.length" class="empty small">还没有处置记录</div>
        <div v-else class="revision-list">
          <div v-for="item in historyRows" :key="item.id" class="revision-row">
            <div>
              <strong>{{ item.action }} · {{ item.status }}</strong>
              <span>{{ item.actor_nickname || '系统' }} · {{ fmtDate(item.created_at) }}</span>
              <p v-if="item.note">{{ item.note }}</p>
            </div>
          </div>
        </div>
      </div>

      <p class="fine">
        正文支持纯文本或 Markdown；Markdown
        在用户端先转义再渲染。配图使用公开运营图片。发布后才对用户可见，停用分类会同时隐藏其下文章。
      </p>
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
.field-label {
  display: block;
  margin-bottom: 5px;
  font-size: 13px;
  color: var(--muted, #6b7280);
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
.bulk-bar {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
  padding: 9px 10px;
  margin-bottom: 8px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: #f8faf7;
}
.bulk-bar select,
.bulk-bar input {
  border: 1px solid var(--line);
  border-radius: 9px;
  padding: 7px 8px;
  font: inherit;
  font-size: 12px;
}
.bulk-bar input {
  flex: 1;
  min-width: 130px;
}
.feedback-check {
  margin: 0;
  flex: none;
}
.history-link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-top: 9px;
  border: 0;
  background: none;
  color: #4f46e5;
  padding: 0;
  font-size: 12px;
  cursor: pointer;
}
.image-field {
  border: 1px dashed var(--line);
  border-radius: 10px;
  padding: 9px;
}
.image-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--sub);
}
.upload-label {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
  color: #4f46e5;
  font-weight: 700;
}
.upload-label input {
  display: none;
}
.image-list {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  margin-top: 8px;
}
.image-item {
  position: relative;
  width: 74px;
  height: 74px;
}
.image-item :deep(img) {
  width: 74px;
  height: 74px;
  object-fit: cover;
  border-radius: 8px;
  border: 1px solid var(--line);
}
.image-item .remove {
  position: absolute;
  right: -4px;
  top: -4px;
  width: 20px;
  height: 20px;
  border: 0;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: #fff;
  color: #b91c1c;
  box-shadow: 0 1px 4px rgba(0, 0, 0, 0.16);
  cursor: pointer;
}
.revision-list {
  display: grid;
  gap: 8px;
}
.revision-row {
  display: flex;
  justify-content: space-between;
  gap: 8px;
  align-items: flex-start;
  padding-top: 8px;
  border-top: 1px solid var(--line);
}
.revision-row:first-child {
  border-top: 0;
  padding-top: 0;
}
.revision-row strong {
  display: block;
  font-size: 13px;
}
.revision-row span {
  display: block;
  color: var(--faint);
  font-size: 11px;
  margin-top: 3px;
}
.revision-row p {
  margin: 5px 0 0;
  font-size: 12px;
  color: var(--sub);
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

<style scoped>
.ub-studio {
  min-width: 0;
}
.ub-studio .card {
  border: 1px solid var(--line);
  border-radius: 15px;
}
.ub-studio :is(button, input, select, textarea, a):focus-visible {
  outline: 2px solid var(--primary, #2866d2);
  outline-offset: 3px;
}
.ub-studio :is(.primary, .ghost, .danger, .btn-primary, .btn-outline) {
  min-height: 38px;
  transition:
    background-color 0.18s,
    border-color 0.18s;
}
.ub-studio :is(.actions, .end, .row-actions) {
  gap: 8px;
  flex-wrap: wrap;
}
.ub-studio :is(.form, .field-grid, .grid, .grid2) > * {
  min-width: 0;
}
@media (max-width: 520px) {
  .ub-studio
    :is(
      input:not([type='checkbox']):not([type='radio']):not([type='color']):not([type='range']),
      select,
      textarea
    ) {
    font-size: 16px;
    max-width: 100%;
  }
  .ub-studio .card {
    padding-inline: 12px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .ub-studio :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
.ub-studio .feedback-toolbar,
.ub-studio .feedback-pagination,
.ub-studio .bulk-bar {
  gap: 8px;
  flex-wrap: wrap;
}
.ub-studio .feedback-search {
  min-width: 0;
}
.ub-studio .summary,
.ub-studio .feedback-result {
  line-height: 1.65;
  overflow-wrap: anywhere;
}
.ub-studio .revision-row {
  padding-block: 12px;
  gap: 8px;
}
.ub-studio .image-item {
  border-radius: 10px;
}
.ub-studio .tabs {
  gap: 6px;
}
</style>
