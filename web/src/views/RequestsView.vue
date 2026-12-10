<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter, useRoute } from 'vue-router'
import {
  ArrowLeft,
  Send,
  Sparkles,
  BookOpen,
  Users,
  Ellipsis,
  Crown,
  ChevronRight,
} from 'lucide-vue-next'
import { useAuthStore } from '../stores/auth'
import { requestApi } from '../api'
import { fmtDateTime } from '../utils/time'
import { useToast } from '../composables/useToast'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const { toast } = useToast()

const FEATURES = [
  { id: 'ai', label: 'AI 问答权限', icon: Sparkles },
  { id: 'materials', label: '资料区完整链接', icon: BookOpen },
  { id: 'room', label: '房间类型权限（未开放）', icon: Users },
  { id: 'other', label: '其他功能', icon: Ellipsis },
]
const STATUS = {
  pending: { label: '审核中', cls: 'tag-pending' },
  approved: { label: '已通过', cls: 'tag-approved' },
  rejected: { label: '已驳回', cls: 'tag-rejected' },
  withdrawn: { label: '已撤回', cls: 'tag-withdrawn' },
  revoked: { label: '已撤销', cls: 'tag-rejected' },
}

const feature = ref(FEATURES.some((f) => f.id === route.query.feature) ? route.query.feature : 'ai')
const reason = ref('')
const submitting = ref(false)
const rows = ref([])
const loading = ref(true)

const isVip = computed(() => auth.isVip)

function fmtDate(v) {
  return fmtDateTime(v)
}

async function load() {
  try {
    rows.value = await requestApi.mine()
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}

async function submit() {
  const text = reason.value.trim()
  if (text.length < 5) return toast('请至少写 5 个字的申请理由')
  submitting.value = true
  try {
    const row = await requestApi.create({ feature: feature.value, reason: text })
    rows.value.unshift(row)
    reason.value = ''
    toast(
      row.status === 'approved' ? '权限已通过，功能以站点开放状态为准' : '已提交，等待管理员审批',
    )
  } catch (e) {
    toast(e.message)
  } finally {
    submitting.value = false
  }
}

async function withdraw(row) {
  try {
    const next = await requestApi.withdraw(row.id)
    Object.assign(row, next)
    toast('已撤回')
  } catch (e) {
    toast(e.message)
  }
}

onMounted(load)
</script>

<template>
  <div class="b-root">
    <div class="b-nav">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="b-nav-title">功能申请</div>
    </div>

    <div class="ub-page ub-page--narrow b-page">
      <!-- VIP 提示 -->
      <button v-if="isVip" class="ub-card b-vip-banner on" @click="router.push('/vip')">
        <Crown :size="17" />
        <span class="vb-txt">VIP 免人工审批，功能以站点开放状态为准</span>
        <ChevronRight :size="16" />
      </button>
      <button v-else class="ub-card b-vip-banner" @click="router.push('/vip')">
        <Crown :size="17" />
        <span class="vb-txt">开通 VIP 可免审核，提交即通过</span>
        <ChevronRight :size="16" />
      </button>

      <!-- 申请表单 -->
      <div class="ub-card">
        <div class="form-title">申请开通</div>
        <div class="feature-grid">
          <button
            v-for="f in FEATURES.filter((item) => item.id !== 'room')"
            :key="f.id"
            class="ub-pill b-feature-pill"
            :class="{ 'is-active': feature === f.id }"
            @click="feature = f.id"
          >
            <component :is="f.icon" :size="15" />{{ f.label }}
          </button>
        </div>
        <textarea
          v-model="reason"
          class="ub-textarea"
          rows="4"
          maxlength="500"
          placeholder="说明用途，例如：需要下载数学讲义，用于强化阶段"
        ></textarea>
        <div class="form-foot">
          <span class="count">{{ reason.trim().length }}/500</span>
          <button
            class="ub-btn ub-btn--primary ub-btn--sm"
            :disabled="submitting || reason.trim().length < 5"
            @click="submit"
          >
            <Send :size="15" />{{ submitting ? '提交中…' : '提交申请' }}
          </button>
        </div>
      </div>

      <!-- 我的申请 -->
      <div class="ub-section-title b-section-title">我的申请</div>
      <div v-if="loading" class="ub-empty">读取中…</div>
      <div v-else-if="!rows.length" class="ub-empty">还没有申请记录</div>
      <div v-else class="ub-card b-list-card">
        <div v-for="r in rows" :key="r.id" class="req-row">
          <div class="req-head">
            <div class="req-name">{{ r.feature_label }}</div>
            <span class="ub-tag" :class="STATUS[r.status]?.cls">{{ STATUS[r.status]?.label }}</span>
          </div>
          <div class="req-reason">{{ r.reason }}</div>
          <div v-if="r.review_note" class="req-note">审批备注：{{ r.review_note }}</div>
          <div class="req-foot">
            <span>{{ fmtDate(r.created_at) }}</span>
            <button v-if="r.status === 'pending'" class="ub-btn ub-btn--danger-ghost ub-btn--sm" @click="withdraw(r)">撤回</button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.b-vip-banner {
  width: 100%;
  display: flex;
  align-items: center;
  gap: 9px;
  min-height: 56px;
  font: inherit;
  text-align: left;
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
  font-size: 14px;
  font-weight: 650;
  margin-bottom: 12px;
  cursor: pointer;
}
.b-vip-banner.on {
  background: var(--ub-warning-soft);
  border: 1px solid var(--ub-warning);
  color: var(--ub-warning);
}
.vb-txt {
  flex: 1;
  text-align: left;
}
.form-title {
  font-size: 14px;
  font-weight: 650;
  margin-bottom: 12px;
}
.feature-grid {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.b-feature-pill { gap: 5px; }
.form-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 10px;
}
.count {
  font-size: 12px;
  color: var(--ub-faint);
}
.b-list-card { padding-block: var(--ub-space-1); }
.b-root .ub-textarea { margin-top: var(--ub-space-3); }
.req-row {
  padding: 14px 0;
  border-bottom: 1px solid var(--ub-hairline);
}
.req-row:last-child {
  border-bottom: none;
}
.req-head {
  display: flex;
  align-items: center;
  gap: 8px;
}
.req-name {
  flex: 1;
  font-size: 14px;
  font-weight: 650;
}
.req-reason {
  margin-top: 6px;
  font-size: 14px;
  color: var(--ub-sub);
  line-height: 1.65;
  background: var(--ub-canvas);
  border-radius: 9px;
  padding: 8px 10px;
}
.req-note {
  margin-top: 7px;
  font-size: 14px;
  color: var(--ub-link);
}
.req-foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-top: 8px;
  font-size: 12px;
  color: var(--ub-faint);
}
.b-tag-pending {
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
}
.b-tag-approved {
  background: var(--ub-success-soft);
  color: var(--ub-success);
}
.b-tag-rejected {
  background: var(--ub-danger-soft);
  color: var(--ub-danger);
}
.b-tag-withdrawn {
  background: var(--ub-field-soft);
  color: var(--ub-faint);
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
