<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowLeft,
  Heart,
  Star,
  Lock,
  Copy,
  ExternalLink,
  Pencil,
  Trash2,
  KeyRound,
} from 'lucide-vue-next'
import { resourceApi } from '../api'
import { fmtDate } from '../utils/time'
import { useToast } from '../composables/useToast'
import { askConfirm, askInput } from '../composables/useConfirm'
import { useClipboard } from '../composables/useClipboard'
import CopyFallback from '../components/CopyFallback.vue'
import { useAuthStore } from '../stores/auth'
import { queueFavorite } from '../sync/community'
import { scheduleSync } from '../sync/engine'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const { toast } = useToast()
const { copy: copyToClipboard, manualCopy } = useClipboard(toast)

const row = ref(null)
const loading = ref(true)

const id = computed(() => Number(route.params.id))

async function load() {
  try {
    row.value = await resourceApi.get(id.value)
  } catch (e) {
    toast(e.message)
    router.replace('/resources')
  } finally {
    loading.value = false
  }
}

async function copy(text, label = '链接') {
  await copyToClipboard(text, `已复制${label}`)
}

async function toggleLike() {
  try {
    const data = await resourceApi.like(id.value)
    row.value.liked = data.liked
    row.value.like_count = data.like_count
  } catch (e) {
    toast(e.message)
  }
}

async function toggleFav() {
  const next = !row.value.favorited
  try {
    await queueFavorite(id.value, next, { ...row.value })
    row.value.favorited = next
    toast(next ? '已收藏，联网后同步' : '已取消收藏，联网后同步')
    scheduleSync(0)
  } catch (e) {
    toast(e.message)
  }
}

function edit() {
  router.push(`/resources/edit/${id.value}`)
}

async function remove() {
  let reason = ''
  if (auth.isAdmin && row.value.owner?.id !== auth.user?.id) {
    reason = ((await askInput('删除原因（必填，会通知作者）')) || '').trim()
    if (!reason) return toast('管理员删除内容必须填写原因')
  }
  if (!(await askConfirm(`删除「${row.value.title}」？删除后不可恢复。`, { danger: true }))) return
  try {
    await resourceApi.remove(id.value, reason)
    toast('已删除')
    router.replace('/resources')
  } catch (e) {
    toast(e.message)
  }
}

onMounted(load)
</script>

<template>
  <div class="b-root">
    <CopyFallback v-model="manualCopy" />
    <div class="b-nav">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="b-nav-title">资料详情</div>
      <div v-if="row?.can_edit || row?.can_delete" class="b-nav-actions">
        <button v-if="row.can_edit" class="ub-icon-btn" @click="edit"><Pencil :size="16" /></button>
        <button v-if="row.can_delete" class="ub-icon-btn b-danger" @click="remove">
          <Trash2 :size="16" />
        </button>
      </div>
    </div>

    <div class="ub-page ub-page--narrow b-page">
      <div v-if="loading" class="ub-empty">读取中…</div>
      <template v-else-if="row">
        <div class="ub-card">
          <div class="head">
            <span v-if="row.category" class="ub-tag ub-tag--blue">{{ row.category }}</span>
            <span v-if="row.is_premium" class="ub-tag ub-tag--warning">精品</span>
            <h1>{{ row.title }}</h1>
            <div class="meta">
              {{ row.owner?.nickname || '研友' }} · {{ fmtDate(row.created_at) }}
            </div>
          </div>

          <p v-if="row.review_status !== 'approved'">
            {{ row.review_status === 'pending' ? '当前版本待审核' : '当前版本未通过审核'
            }}{{ row.has_published_version ? '，其他人仍可查看上次批准的版本' : '，尚未公开'
            }}<span v-if="row.review_note"> · {{ row.review_note }}</span>
          </p>
          <p v-if="row.personal_note">我的个人备注：{{ row.personal_note }}</p>
          <div v-if="row.intro" class="intro">{{ row.intro }}</div>
          <div class="link-note">外部网盘链接 · 站内不存储文件，点击后在新窗口打开</div>

          <div class="link-box" :class="{ masked: row.masked }">
            <template v-if="row.masked">
              <Lock :size="18" />
              <div class="mask-main">
                <div class="mask-url">{{ row.url }}</div>
                <div class="mask-tip">
                  {{ row.premium_hint || 'VIP 或经资料权限审批授权可查看完整链接与提取码' }}
                </div>
              </div>
              <button class="ub-btn ub-btn--primary ub-btn--sm" @click="router.push('/vip')">开通 VIP</button>
              <button
                class="ub-btn ub-btn--secondary ub-btn--sm"
                @click="router.push('/requests?feature=materials')"
              >
                申请查看
              </button>
            </template>
            <template v-else>
              <div class="link-main">
                <div class="link-url">{{ row.url }}</div>
                <div v-if="row.code" class="link-code">提取码：{{ row.code }}</div>
              </div>
              <button class="ub-icon-btn" title="复制链接" @click="copy(row.url, '链接')">
                <Copy :size="16" />
              </button>
              <a class="ub-icon-btn" :href="row.url" target="_blank" rel="noopener" title="打开"
                ><ExternalLink :size="16"
              /></a>
            </template>
          </div>

          <button v-if="!row.masked && row.code" class="ub-btn ub-btn--secondary ub-btn--sm b-code-btn" @click="copy(row.code, '提取码')">
            <KeyRound :size="14" />复制提取码
          </button>
        </div>

        <div class="action-row">
          <button class="ub-btn ub-btn--secondary b-act" :class="{ on: row.liked }" @click="toggleLike">
            <Heart :size="18" :class="{ fill: row.liked }" />{{ row.like_count }}
          </button>
          <button class="ub-btn ub-btn--secondary b-act" :class="{ on: row.favorited }" @click="toggleFav">
            <Star :size="18" :class="{ fill: row.favorited }" />{{
              row.favorited ? '已收藏' : '收藏'
            }}
          </button>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.b-nav-actions {
  margin-left: auto;
  display: flex;
  gap: 6px;
}
.ub-icon-btn.b-danger {
  color: var(--ub-danger);
}
.head h1 {
  margin: 6px 0 0;
  font-size: 20px;
  font-weight: 650;
  line-height: 1.4;
}
.meta {
  font-size: 12px;
  color: var(--ub-faint);
  margin-top: 6px;
}
.intro {
  margin-top: 14px;
  font-size: 14px;
  color: var(--ub-sub);
  line-height: 1.75;
}
.link-note {
  margin-top: 14px;
  font-size: 12px;
  color: var(--ub-faint);
}
.link-box {
  margin-top: 16px;
  display: flex;
  align-items: center;
  gap: 10px;
  border: 1px solid var(--ub-hairline);
  border-radius: var(--ub-radius-lg);
  background: var(--ub-canvas);
  padding: 13px;
  color: var(--ub-sub);
}
.link-box.masked {
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
}
.b-mask-main,
.link-main {
  flex: 1;
  min-width: 0;
}
.b-mask-url {
  font-size: 14px;
  word-break: break-all;
}
.b-mask-tip {
  font-size: 12px;
  margin-top: 3px;
  color: var(--ub-faint);
}
.link-url {
  font-size: 14px;
  word-break: break-all;
  color: var(--ub-ink);
}
.link-code {
  font-size: 14px;
  margin-top: 5px;
  color: var(--ub-blue);
  font-weight: 650;
}
.b-code-btn { margin-top: var(--ub-space-3); }
.action-row {
  display: flex;
  gap: 10px;
  margin-top: 14px;
}
.b-act { flex: 1; }
.b-act.on {
  color: var(--ub-warning);
  border-color: var(--ub-warning);
  background: var(--ub-warning-soft);
}
.fill {
  fill: currentColor;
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
