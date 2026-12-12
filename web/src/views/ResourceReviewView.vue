<script setup>
import AdminPageHelp from '../components/AdminPageHelp.vue'
import { ref, onMounted, onBeforeUnmount } from 'vue'
import { useRouter } from 'vue-router'
import { adminApi, resourceApi } from '../api'
import { useToast } from '../composables/useToast'
import { askInput } from '../composables/useConfirm'
const router = useRouter(),
  { toast } = useToast(),
  rows = ref([]),
  queueReadable = ref(false),
  status = ref('pending'),
  busy = ref(false),
  loading = ref(true),
  failed = ref(false),
  next = ref(null),
  notes = ref({})
let generation = 0
onBeforeUnmount(() => {
  generation++
})
function current(row) {
  return !busy.value && !loading.value && queueReadable.value && rows.value.includes(row)
}
async function load(more = false) {
  const token = ++generation
  loading.value = true
  failed.value = false
  if (!more) {
    rows.value = []
    next.value = null
    queueReadable.value = false
  }
  try {
    const data = await adminApi.resourceQueue(status.value, more ? next.value || 0 : 0)
    if (token !== generation) return
    queueReadable.value = true
    rows.value = more ? [...rows.value, ...data.items] : data.items
    next.value = data.next
  } catch (e) {
    if (token !== generation) return
    rows.value = []
    next.value = null
    queueReadable.value = false
    failed.value = true
  } finally {
    if (token === generation) loading.value = false
  }
}
async function review(row, action) {
  if (!current(row)) return
  const note = (notes.value[row.id] || '').trim()
  if (action === 'reject' && !note) return toast('请填写驳回原因')
  busy.value = true
  try {
    await adminApi.reviewResource(row.id, { action, expected_revision: row.revision, note })
    toast(action === 'approve' ? '已通过并公开' : '已驳回并通知作者')
    await load()
  } catch (e) {
    toast(e.message)
    if (e.status === 409) await load()
  } finally {
    busy.value = false
  }
}
async function takedown(row) {
  if (!current(row)) return
  const token = generation
  const reason = ((await askInput('下架原因（必填，会通知作者）')) || '').trim()
  if (!reason || token !== generation || !current(row)) return
  busy.value = true
  try {
    await resourceApi.remove(row.id, reason)
    toast('已下架并通知作者')
    await load()
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}
onMounted(() => load())
function showPending() {
  status.value = 'pending'
  load()
}
function showApproved() {
  status.value = 'approved'
  load()
}
function showRejected() {
  status.value = 'rejected'
  load()
}
function showAll() {
  status.value = 'all'
  load()
}
</script>
<template>
  <div class="page ub-studio">
    <button class="btn btn-outline" @click="router.back()">返回后台</button>
    <h2>资料审核</h2>
    <AdminPageHelp v-if="queueReadable" title="资料审核"
      ><p>默认只看待审核。切换到「已通过」「已驳回」或「全部」可查其他记录。</p>
      <p>核对资料标题和版本再操作。驳回需要填写原因；本页不显示个人备注。</p></AdminPageHelp
    >
    <p>
      待审内容只用于审核。个人备注不会进入本页面；已批准资料编辑时保留旧版公开，待新版本批准后替换。
    </p>
    <div class="pill-row" role="group" aria-label="审核状态">
      <button
        class="pill"
        :class="{ active: status === 'pending' }"
        :disabled="busy"
        @click="showPending"
      >
        待审核
      </button>
      <button
        class="pill"
        :class="{ active: status === 'approved' }"
        :disabled="busy"
        @click="showApproved"
      >
        已通过
      </button>
      <button
        class="pill"
        :class="{ active: status === 'rejected' }"
        :disabled="busy"
        @click="showRejected"
      >
        已驳回
      </button>
      <button class="pill" :class="{ active: status === 'all' }" :disabled="busy" @click="showAll">
        全部
      </button>
    </div>
    <div v-for="row in rows" :key="row.id" class="card mt16 review-card">
      <div class="review-top">
        <strong>{{ row.title }}</strong><span class="tag" :class="'st-' + row.review_status">{{
          row.review_status === 'pending'
            ? '待审核'
            : row.review_status === 'approved'
              ? '已通过'
              : row.review_status === 'rejected'
                ? '已驳回'
                : row.review_status
        }}</span>
      </div>
      <p class="review-meta">
        作者ID {{ row.user_id }} · 版本 {{ row.revision
        }}<span v-if="row.has_published_version"> · 有已公开版本</span>
      </p>
      <p>
        <span class="cat-chip">{{ row.category }}</span> {{ row.intro }}
      </p>
      <a :href="row.url" target="_blank" rel="noopener noreferrer">{{ row.url }}</a>
      <p>提取码：{{ row.code || '无' }}</p>
      <p v-if="row.review_note">审核说明：{{ row.review_note }}</p>
      <template v-if="row.review_status === 'pending'">
        <textarea
          v-model="notes[row.id]"
          class="input"
          maxlength="500"
          placeholder="驳回必须填写原因"
        ></textarea>
        <div class="review-actions">
          <button
            class="btn btn-outline"
            :disabled="busy || loading"
            @click="review(row, 'reject')"
          >
            驳回</button
          ><button
            class="btn btn-primary"
            :disabled="busy || loading"
            @click="review(row, 'approve')"
          >
            通过并公开
          </button>
        </div></template
      ><button
        class="btn btn-outline btn-sm takedown"
        :disabled="busy || loading"
        @click="takedown(row)"
      >
        下架资料
      </button>
    </div>
    <p v-if="loading" role="status">正在读取审核队列…</p>
    <div v-else-if="failed" role="alert">
      {{ '审核队列读取失败。' }}<button class="btn btn-outline" @click="load()">重试</button>
    </div>
    <div v-else-if="queueReadable && !rows.length" class="empty">
      {{ '这个队列是空的，没有等着审核的资料' }}
    </div>
    <button v-if="next" class="btn btn-outline" :disabled="busy || loading" @click="load(true)">
      加载更多
    </button>
  </div>
</template>
<style scoped>
.pill-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 12px 0 4px;
}
.review-card {
  overflow-wrap: anywhere;
}
.review-top {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px;
}
.review-top strong {
  font-size: 15px;
}
.review-meta {
  color: var(--faint);
}
.tag {
  flex-shrink: 0;
  font-size: 12px;
  padding: 2px 8px;
  border-radius: 999px;
  font-weight: 700;
  background: #eef1f6;
  color: var(--sub);
}
.tag.st-approved {
  background: #ecfdf5;
  color: #10b981;
}
.tag.st-pending {
  background: #fff3df;
  color: #b06000;
}
.tag.st-rejected {
  background: #fdecec;
  color: var(--red);
}
.cat-chip {
  display: inline-block;
  background: #eef0fe;
  color: var(--primary);
  border-radius: 999px;
  padding: 1px 8px;
  font-size: 12px;
  font-weight: 700;
  margin-right: 4px;
}
.review-actions {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
.review-actions .btn {
  flex: 1;
}
.takedown {
  margin-top: 10px;
}
p {
  font-size: 14px;
  line-height: 1.7;
}
a {
  overflow-wrap: anywhere;
}
button {
  margin: 5px;
}
.pill-row .pill,
.review-actions .btn,
.takedown {
  margin: 0;
}
.review-card textarea {
  margin: 5px 0 0;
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
.ub-studio .review-card {
  padding: 16px;
}
.ub-studio .review-top,
.ub-studio .review-meta,
.ub-studio .review-actions {
  gap: 8px;
  flex-wrap: wrap;
}
.ub-studio .review-card .input {
  min-width: 0;
}
.ub-studio .takedown {
  border: 1px solid #d15c67;
}
.ub-studio .review-card p {
  overflow-wrap: anywhere;
  line-height: 1.65;
}
</style>
