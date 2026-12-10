<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { adminApi, resourceApi } from '../api'
import { useToast } from '../composables/useToast'
import { askInput } from '../composables/useConfirm'
const router = useRouter(),
  { toast } = useToast(),
  rows = ref([]),
  status = ref('pending'),
  busy = ref(false),
  next = ref(null),
  notes = ref({})
async function load(more = false) {
  busy.value = true
  try {
    const data = await adminApi.resourceQueue(status.value, more ? next.value || 0 : 0)
    rows.value = more ? [...rows.value, ...data.items] : data.items
    next.value = data.next
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}
async function review(row, action) {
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
  const reason = ((await askInput('下架原因（必填，会通知作者）')) || '').trim()
  if (!reason) return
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
  <div class="b-root ub-page ub-page--narrow b-page">
    <button class="ub-btn ub-btn--secondary" @click="router.back()">返回后台</button>
    <h2 class="ub-title b-page-title">资料审核</h2>
    <p>
      待审内容只用于审核。个人备注不会进入本页面；已批准资料编辑时保留旧版公开，待新版本批准后替换。
    </p>
    <div class="pill-row" role="group" aria-label="审核状态">
      <button
        class="ub-pill"
        :class="{ 'is-active': status === 'pending' }"
        :disabled="busy"
        @click="showPending"
      >
        待审核
      </button>
      <button
        class="ub-pill"
        :class="{ 'is-active': status === 'approved' }"
        :disabled="busy"
        @click="showApproved"
      >
        已通过
      </button>
      <button
        class="ub-pill"
        :class="{ 'is-active': status === 'rejected' }"
        :disabled="busy"
        @click="showRejected"
      >
        已驳回
      </button>
      <button class="ub-pill" :class="{ 'is-active': status === 'all' }" :disabled="busy" @click="showAll">
        全部
      </button>
    </div>
    <div v-for="row in rows" :key="row.id" class="ub-card b-mt16 b-review-card">
      <div class="review-top">
        <strong>{{ row.title }}</strong><span class="ub-tag" :class="'st-' + row.review_status">{{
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
        <span class="ub-tag">{{ row.category }}</span> {{ row.intro }}
      </p>
      <a :href="row.url" target="_blank" rel="noopener noreferrer">{{ row.url }}</a>
      <p>提取码：{{ row.code || '无' }}</p>
      <p v-if="row.review_note">审核说明：{{ row.review_note }}</p>
      <template v-if="row.review_status === 'pending'">
        <textarea
          v-model="notes[row.id]"
          class="ub-textarea"
          maxlength="500"
          placeholder="驳回必须填写原因"
        ></textarea>
        <div class="review-actions">
          <button class="ub-btn ub-btn--secondary" :disabled="busy" @click="review(row, 'reject')">
            驳回</button
          ><button class="ub-btn ub-btn--primary" :disabled="busy" @click="review(row, 'approve')">
            通过并公开
          </button>
        </div></template
      ><button class="ub-btn ub-btn--danger-ghost ub-btn--sm takedown" :disabled="busy" @click="takedown(row)">
        下架资料
      </button>
    </div>
    <div v-if="!rows.length" class="ub-empty">这个队列是空的，没有等着审核的资料</div>
    <button v-if="next" class="ub-btn ub-btn--secondary" :disabled="busy" @click="load(true)">
      加载更多
    </button>
  </div>
</template>
<style scoped>
.b-pill-row {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 12px 0 4px;
}
.b-review-card {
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
  color: var(--ub-faint);
}
.ub-tag.st-approved {
  background: var(--ub-success-soft);
  color: var(--ub-success);
}
.ub-tag.st-pending {
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
}
.ub-tag.st-rejected {
  background: var(--ub-danger-soft);
  color: var(--ub-danger);
}
.review-actions {
  display: flex;
  gap: 8px;
  margin-top: 8px;
}
.review-actions .ub-btn {
  flex: 1;
}
.takedown {
  margin-top: 10px;
}
p {
  color: var(--ub-sub);
  font-size: 14px;
  line-height: 1.7;
}
a { color: var(--ub-link); overflow-wrap: anywhere; }
.b-page-title { font-size: var(--ub-text-2xl); margin: var(--ub-space-4) 0 var(--ub-space-2); }
.b-pill-row .ub-pill,
.review-actions .ub-btn,
.takedown {
  margin: 0;
}
.b-review-card textarea {
  margin: 5px 0 0;
}

/* Unbound B组：页面骨架（规范 §7）——布局差异留本地，颜色/圆角/阴影只引令牌 */
.b-root{background:var(--ub-canvas);color:var(--ub-ink);font-family:var(--ub-font-sans);min-height:100%;}
.b-nav{display:flex;align-items:center;gap:var(--ub-space-3);max-width:1160px;margin-inline:auto;padding:var(--ub-space-5) var(--ub-page-pad) 0;box-sizing:border-box;}
.b-nav-title{flex:1;min-width:0;font-size:var(--ub-text-xl);font-weight:var(--ub-weight-heading);letter-spacing:var(--ub-tracking-tight);line-height:var(--ub-leading-tight);color:var(--ub-ink);overflow-wrap:anywhere;}
.b-nav-sub{font-size:var(--ub-text-sm);color:var(--ub-faint);margin-top:2px;}
.b-nav-actions{display:flex;gap:var(--ub-space-2);}
.b-page{padding-top:var(--ub-space-4);padding-bottom:calc(var(--tabbar-h,0px) + var(--ub-space-8));}
.b-mt8{margin-top:var(--ub-space-2);}
.b-mt16{margin-top:var(--ub-space-4);}
.b-section-title{margin:var(--ub-space-6) 0 var(--ub-space-3);}
.b-danger{color:var(--ub-danger);}
.b-mask{position:fixed;inset:0;z-index:120;display:flex;align-items:flex-end;justify-content:center;background:rgba(23,38,60,.44);padding:var(--ub-space-4);box-sizing:border-box;}
.b-sheet{box-sizing:border-box;width:100%;max-width:560px;max-height:calc(100dvh - 32px);overflow-y:auto;background:var(--ub-surface);color:var(--ub-ink);border:1px solid var(--ub-border);border-radius:var(--ub-radius-2xl);box-shadow:var(--ub-shadow-raised);padding:var(--ub-space-6);animation:ub-b-sheet-in var(--ub-duration-control) var(--ub-ease-control) both;}
.b-sheet-title{font-size:var(--ub-text-xl);font-weight:var(--ub-weight-heading);letter-spacing:var(--ub-tracking-tight);margin-bottom:var(--ub-space-4);}
.b-sheet-tip{color:var(--ub-sub);font-size:var(--ub-text-sm);line-height:var(--ub-leading-normal);}
.b-sheet-foot{display:flex;gap:var(--ub-space-3);justify-content:flex-end;flex-wrap:wrap;margin-top:var(--ub-space-5);}
@keyframes ub-b-sheet-in{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
.b-root :is(a,button,input,textarea,select,[tabindex]):focus-visible{outline:2px solid var(--ub-focus);outline-offset:3px;}
.b-root :is(button,a,[role='button']){-webkit-tap-highlight-color:transparent;}
.b-root input[type='checkbox'],.b-root input[type='radio']{width:20px;height:20px;accent-color:var(--ub-blue);flex-shrink:0;}
@media (max-width:720px){.b-nav{padding-inline:var(--ub-space-4);}.b-sheet{padding:var(--ub-space-5);border-radius:var(--ub-radius-xl);}}
@media (prefers-reduced-motion:reduce){.b-root :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
</style>
