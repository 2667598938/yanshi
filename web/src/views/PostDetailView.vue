<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ArrowLeft, Send, Trash2, MessageCircle } from 'lucide-vue-next'
import { postApi } from '../api'
import { queuePostEdit, queuePostDelete, cachedPosts } from '../sync/community'
import { scheduleSync } from '../sync/engine'
import { fmtShort } from '../utils/time'
import BlobImage from '../components/BlobImage.vue'
import { useToast } from '../composables/useToast'
import { askConfirm, askInput } from '../composables/useConfirm'
import { useAuthStore } from '../stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const { toast } = useToast()

const post = ref(null)
const comments = ref([])
const loading = ref(true)
const input = ref('')
const replyTo = ref(null)
const sending = ref(false)
const editing = ref(false)
const editText = ref('')
async function saveEdit() {
  if (!editText.value.trim()) return toast('请填写内容')
  try {
    await queuePostEdit(post.value, editText.value)
    post.value.content = editText.value.trim()
    post.value.pending = true
    editing.value = false
    scheduleSync(0)
    toast('修改已保存在本机，联网后同步')
  } catch (e) {
    toast(e.message)
  }
}

const id = computed(() => Number(route.params.id))
const roots = computed(() => comments.value.filter((c) => !c.parent_id))
const childrenOf = (cid) => comments.value.filter((c) => c.parent_id === cid)

function fmtTime(v) {
  return fmtShort(v)
}

async function load() {
  try {
    const [p, cs] = await Promise.all([postApi.get(id.value), postApi.comments(id.value)])
    const cached = (await cachedPosts()).find((x) => x.id === p.id)
    post.value = cached?.pending ? { ...p, ...cached } : p
    comments.value = cs
  } catch (e) {
    const cached = !e.status ? (await cachedPosts()).find((p) => p.id === id.value) : null
    if (cached) {
      post.value = cached
      toast('离线中，显示本机帖子')
    } else {
      toast(e.message)
      router.replace('/posts')
    }
  } finally {
    loading.value = false
  }
}

function reply(c) {
  replyTo.value = c
  input.value = ''
}

async function send() {
  const text = input.value.trim()
  if (!text) return
  sending.value = true
  try {
    const row = await postApi.comment(id.value, {
      content: text,
      parent_id: replyTo.value?.id || undefined,
    })
    comments.value.push(row)
    input.value = ''
    replyTo.value = null
    post.value.comment_count = (post.value.comment_count || 0) + 1
  } catch (e) {
    toast(e.message)
  } finally {
    sending.value = false
  }
}

async function removeComment(c) {
  let reason = ''
  if (auth.isAdmin && !c.mine) {
    reason = ((await askInput('删除原因（必填，会通知作者）', { minLength: 5 })) || '').trim()
    if (reason.length < 5) return toast('删除原因至少5字')
  }
  if (!(await askConfirm('删除这条评论？', { danger: true }))) return
  try {
    await postApi.deleteComment(c.id, reason)
    const ids = new Set([c.id, ...childrenOf(c.id).map((x) => x.id)])
    comments.value = comments.value.filter((x) => !ids.has(x.id))
  } catch (e) {
    toast(e.message)
  }
}

async function removePost() {
  let reason = ''
  if (auth.isAdmin && !post.value?.mine) {
    reason = ((await askInput('删除原因（必填，会通知作者）', { minLength: 5 })) || '').trim()
    if (reason.length < 5) return toast('删除原因至少5字')
  }
  if (!(await askConfirm('删除这条动态？', { danger: true }))) return
  try {
    if (post.value.mine) {
      await queuePostDelete(post.value)
      scheduleSync(0)
    } else await postApi.remove(id.value, reason, post.value?.revision)
    toast('已删除')
    router.replace('/posts')
  } catch (e) {
    toast(e.message)
  }
}

onMounted(load)
function startEditing() {
  editText.value = post.value.content
  editing.value = true
}
</script>

<template>
  <div class="b-root">
    <div class="b-nav">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="b-nav-title">动态详情</div>
      <button v-if="post?.can_delete" class="ub-icon-btn b-danger" @click="removePost">
        <Trash2 :size="17" />
      </button>
    </div>

    <div class="ub-page ub-page--narrow b-page">
      <div v-if="loading" class="ub-empty">读取中…</div>
      <template v-else-if="post">
        <div class="ub-card post">
          <div class="post-head">
            <BlobImage class="p-avatar" :src="post.author?.avatar_key" :fallback="''" />
            <div class="p-meta">
              <div class="p-name">{{ post.author?.nickname || '研友' }}</div>
              <div class="p-time">{{ fmtTime(post.created_at) }}</div>
            </div>
          </div>
          <div class="p-content">{{ post.content }}</div>
          <div v-if="post.pending" class="p-time">本机修改待同步</div>
          <button
            v-if="post.mine && !editing"
            class="ub-btn ub-btn--secondary ub-btn--sm b-mt8"
            @click="startEditing"
          >
            编辑动态
          </button>
          <div v-if="editing">
            <textarea v-model="editText" class="ub-textarea ub-input b-mt8" rows="5" maxlength="2000"></textarea>
            <button class="ub-btn ub-btn--primary b-mt8" @click="saveEdit">保存修改</button>
            <button class="ub-btn ub-btn--secondary b-mt8" @click="editing = false">取消</button>
          </div>
        </div>

        <div class="ub-section-title b-section-title">评论 {{ comments.length }}</div>
        <div v-if="!comments.length" class="ub-empty">还没有评论，说点什么</div>
        <div v-else class="ub-card comments">
          <template v-for="c in roots" :key="c.id">
            <div class="cmt">
              <div class="cmt-head">
                <span class="cmt-name">{{ c.author?.nickname }}</span>
                <span class="cmt-time">{{ fmtTime(c.created_at) }}</span>
                <button v-if="c.can_delete" class="ub-icon-btn b-cmt-del" @click="removeComment(c)">
                  <Trash2 :size="13" />
                </button>
              </div>
              <div class="cmt-text">{{ c.content }}</div>
              <button class="ub-btn ub-btn--ghost ub-btn--sm b-reply-btn" @click="reply(c)">回复</button>
            </div>
            <div v-for="r in childrenOf(c.id)" :key="r.id" class="cmt child">
              <div class="cmt-head">
                <span class="cmt-name">{{ r.author?.nickname }}</span>
                <span v-if="r.reply_to" class="cmt-reply-to">回复 @{{ r.reply_to }}</span>
                <span class="cmt-time">{{ fmtTime(r.created_at) }}</span>
                <button v-if="r.can_delete" class="ub-icon-btn b-cmt-del" @click="removeComment(r)">
                  <Trash2 :size="13" />
                </button>
              </div>
              <div class="cmt-text">{{ r.content }}</div>
              <button class="ub-btn ub-btn--ghost ub-btn--sm b-reply-btn" @click="reply(r)">回复</button>
            </div>
          </template>
        </div>

        <div class="composer">
          <div v-if="replyTo" class="reply-hint">
            回复 @{{ replyTo.author?.nickname }}
            <button class="ub-btn ub-btn--ghost ub-btn--sm" @click="replyTo = null">取消</button>
          </div>
          <div class="composer-row">
            <input class="ub-input" v-model="input" maxlength="500" placeholder="写评论…" @keyup.enter="send" />
            <button class="ub-btn ub-btn--primary b-send-btn" :disabled="sending || !input.trim()" aria-label="发送评论" @click="send"><Send :size="17" /></button>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.b-danger { margin-left: auto; background: var(--ub-danger-soft); border-color: transparent; }
.post-head {
  display: flex;
  align-items: center;
  gap: 9px;
}
.p-avatar {
  width: 34px;
  height: 34px;
  border-radius: 50%;
  object-fit: cover;
  background: var(--ub-surface-soft);
}
.p-name {
  font-size: 14px;
  font-weight: 650;
}
.p-time {
  font-size: 12px;
  color: var(--ub-faint);
  margin-top: 1px;
}
.p-content {
  margin-top: 12px;
  font-size: 14px;
  line-height: 1.8;
  white-space: pre-wrap;
  word-break: break-word;
}
.comments { padding-block: var(--ub-space-1); }
.cmt {
  padding: 12px 0;
  border-bottom: 1px solid var(--ub-hairline);
}
.cmt:last-child {
  border-bottom: none;
}
.cmt.child {
  margin-left: 14px;
  padding-left: 12px;
  border-left: 2px solid var(--ub-hairline);
  border-bottom: 1px solid var(--ub-hairline);
}
.cmt-head {
  display: flex;
  align-items: center;
  gap: 7px;
}
.cmt-name {
  font-size: 14px;
  font-weight: 650;
}
.cmt-reply-to {
  font-size: 12px;
  color: var(--ub-blue);
}
.cmt-time {
  margin-left: auto;
  font-size: 12px;
  color: var(--ub-faint);
}
.b-cmt-del { margin-left: auto; color: var(--ub-faint); }
.cmt-text {
  margin-top: 4px;
  font-size: 14px;
  line-height: 1.7;
  color: var(--ub-ink);
  word-break: break-word;
}
.b-reply-btn { padding-inline: 0; }
.composer {
  margin-top: 14px;
}
.reply-hint {
  display: flex;
  align-items: center;
  justify-content: space-between;
  font-size: 12px;
  color: var(--ub-blue);
  background: var(--ub-blue-soft);
  border-radius: 9px;
  padding: 7px 10px;
  margin-bottom: 8px;
}
.composer-row {
  display: flex;
  gap: 8px;
}
.composer-row .ub-input { flex: 1; }
.b-send-btn { width: 48px; padding: 0; flex-shrink: 0; }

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
