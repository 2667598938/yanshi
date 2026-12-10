<script setup>
import { ref, computed, onMounted, onBeforeUnmount, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ArrowLeft,
  Plus,
  Search,
  Heart,
  Star,
  Link as LinkIcon,
  Lock,
  ChevronRight,
  FolderOpen,
} from 'lucide-vue-next'
import { resourceApi } from '../api'
import { fmtDate as formatDate } from '../utils/time'
import { useAuthStore } from '../stores/auth'
import { useToast } from '../composables/useToast'
import { localAccountScope } from '../db'
import { toPlain } from '../utils/plain'
import { favoriteRows, pullCommunityMirrors } from '../sync/community'

const FAV_CACHE = 'resourceFavCache'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const { toast } = useToast()

const TAB = [
  { id: 'all', label: '全部资料' },
  { id: 'fav', label: '我的收藏' },
  { id: 'mine', label: '我发布的' },
]
const CATEGORIES = ['英语', '数学', '政治', '专业课', '其他']

const tab = ref(['fav', 'mine'].includes(route.query.tab) ? route.query.tab : 'all')
const query = ref('')
const category = ref('')
const rows = ref([])
const loading = ref(true)
const loadError = ref('')
let requestId = 0

const isVip = computed(() => auth.isVip)

async function load() {
  const id = ++requestId
  const owner = auth.user?.id
  const scope = localAccountScope()
  const path = route.path
  const selectedTab = tab.value
  const selectedCategory = category.value
  const search = query.value.trim()
  const sameRequest = () =>
    id === requestId &&
    owner === auth.user?.id &&
    path === route.path &&
    selectedTab === tab.value &&
    selectedCategory === category.value
  const isCurrent = () => sameRequest() && scope.isCurrent()

  rows.value = []
  loadError.value = ''
  loading.value = Boolean(owner)
  if (!owner) return

  let result
  try {
    if (selectedTab === 'fav') {
      try {
        await pullCommunityMirrors()
        if (!isCurrent()) return
        result = await favoriteRows()
        if (!isCurrent()) return
        await scope.db.kv.put({ key: FAV_CACHE, value: toPlain(result) })
      } catch (e) {
        if (!isCurrent()) return
        if (e.status && e.status < 500) throw e
        const cached = await scope.db.kv.get(FAV_CACHE)
        if (!isCurrent()) return
        result = await favoriteRows()
        if (!isCurrent()) return
        if (!result.length) result = cached?.value || []
        toast('离线中，显示本机缓存的收藏')
      }
    } else if (selectedTab === 'mine') result = await resourceApi.mine()
    else {
      const params = {}
      if (search) params.q = search
      if (selectedCategory) params.category = selectedCategory
      result = await resourceApi.list(params)
    }
    if (isCurrent()) rows.value = result
  } catch (e) {
    if (isCurrent()) loadError.value = e.message || '资料加载失败，请重试'
  } finally {
    if (sameRequest()) {
      loading.value = false
      if (!scope.isCurrent()) loadError.value = '账号数据已切换，请重新加载'
    }
  }
}

function publish() {
  if (!isVip.value) {
    toast('仅 VIP 可发布资料')
    router.push('/vip')
    return
  }
  router.push('/resources/edit')
}

function open(row) {
  router.push(`/resources/${row.id}`)
}

function fmtDate(v) {
  return formatDate(v)
}

watch([tab, category, () => auth.user?.id], load)
onMounted(load)
onBeforeUnmount(() => {
  requestId += 1
})
</script>

<template>
  <div class="b-root">
    <div class="b-nav">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="b-nav-title">资料库</div>
      <button class="ub-btn ub-btn--primary b-publish" :class="{ locked: !isVip }" @click="publish">
        <Lock v-if="!isVip" :size="15" />
        <Plus v-else :size="16" />发布资料
      </button>
    </div>

    <div class="ub-page ub-page--narrow b-page">
      <div class="ub-segmented b-tabs">
        <button v-for="t in TAB" :key="t.id" :class="{ 'is-active': tab === t.id }" @click="tab = t.id">
          {{ t.label }}
        </button>
      </div>

      <template v-if="tab === 'all'">
        <form class="search-row" @submit.prevent="load">
          <div class="search-box">
            <Search :size="16" />
            <input class="ub-input" v-model="query" placeholder="搜索标题或简介" maxlength="40" />
          </div>
          <button class="ub-btn ub-btn--secondary ub-btn--sm" type="submit">搜索</button>
        </form>
        <div class="cat-row">
          <button class="ub-pill" :class="{ 'is-active': !category }" @click="category = ''">全部</button>
          <button
            v-for="c in CATEGORIES"
            :key="c"
            class="ub-pill"
            :class="{ 'is-active': category === c }"
            @click="category = c"
          >
            {{ c }}
          </button>
        </div>
      </template>

      <div v-if="loading" class="ub-empty">读取中…</div>
      <div v-else-if="loadError" class="ub-empty b-empty-card" role="status">
        <div class="ub-empty__title">{{ loadError }}</div>
        <button class="ub-btn ub-btn--secondary ub-btn--sm" @click="load">重新加载</button>
      </div>
      <div v-else-if="!rows.length" class="ub-empty b-empty-card">
        <span class="b-empty-ic"><FolderOpen :size="28" /></span>
        <div class="ub-empty__title">
          {{
            tab === 'fav' ? '还没有收藏资料' : tab === 'mine' ? '你还没有发布过资料' : '还没有资料'
          }}
        </div>
        <div class="ub-empty__sub">
          {{
            tab === 'fav'
              ? '看到喜欢的资料就点收藏，它会出现在这里。'
              : '资料库收录研友分享的学习资料，每份资料都附一个外部网盘链接，站内不存文件。成为第一位分享者吧。'
          }}
        </div>
        <button v-if="tab === 'fav'" class="ub-btn ub-btn--primary ub-btn--sm" @click="tab = 'all'">
          去资料库看看
        </button>
        <button v-else class="ub-btn ub-btn--primary ub-btn--sm" @click="publish">
          <Plus :size="14" />发布第一份资料
        </button>
      </div>
      <div v-else class="res-list">
        <button v-for="r in rows" :key="r.id" class="ub-card ub-card--interactive b-res-card" @click="open(r)">
          <div class="res-top">
            <span class="res-title">{{ r.title }}</span><span
              v-if="r.review_status !== 'approved'"
              >{{ r.review_status === 'pending' ? '待审核' : '已驳回' }}</span
            >
            <span v-if="r.is_premium" class="ub-tag ub-tag--warning">精品</span>
            <span v-if="r.category" class="ub-tag ub-tag--blue">{{ r.category }}</span>
          </div>
          <div v-if="r.intro" class="res-intro">{{ r.intro }}</div>
          <div class="res-link">
            <LinkIcon :size="13" />
            <span class="res-ext">外部网盘链接</span>
            <span class="res-url">{{ r.url }}</span>
            <span v-if="r.masked" class="res-mask">仅 VIP 可见完整链接</span>
          </div>
          <div v-if="r.premium_hint" class="res-premium-hint">{{ r.premium_hint }}</div>
          <div class="res-foot">
            <span class="res-owner"
              >{{ r.owner?.nickname || '研友' }} · {{ fmtDate(r.created_at) }}</span
            >
            <span class="res-stat"><Heart :size="13" />{{ r.like_count }}</span>
            <Star :size="13" :class="{ on: r.favorited }" />
            <ChevronRight :size="15" class="res-arrow" />
          </div>
        </button>
      </div>
    </div>
  </div>
</template>

<style scoped>
@media (min-width: 960px) {
  .b-nav {
    max-width: 1100px;
    margin: 0 auto;
    padding-left: 0;
    padding-right: 0;
    padding-top: 28px;
  }
}
.b-empty-ic {
  width: 56px;
  height: 56px;
  margin: 0 auto 10px;
  border-radius: 16px;
  display: grid;
  place-items: center;
  color: var(--ub-blue);
  background: var(--ub-blue-soft);
}
.b-publish { margin-left: auto; }
.b-publish.locked {
  background: var(--ub-field-soft);
  border: 1px solid var(--ub-border);
  box-shadow: none;
  color: var(--ub-faint);
}
.b-tabs { margin-bottom: var(--ub-space-4); }
.b-empty-card {
  border: 1px solid var(--ub-border);
  text-align: center;
  padding: 30px 18px;
  background: var(--ub-surface);
  border-radius: var(--ub-radius-xl);
  box-shadow: var(--ub-shadow-card);
}
.search-row {
  display: flex;
  gap: 8px;
  margin-bottom: 10px;
}
.search-box {
  flex: 1;
  display: flex;
  align-items: center;
  gap: 7px;
  background: var(--ub-surface);
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-md);
  padding: 0 12px;
  color: var(--ub-faint);
}
.search-box:focus-within { border-color: var(--ub-focus); box-shadow: var(--ub-focus-ring); }
.search-box .ub-input {
  flex: 1; min-height: 46px; border: none; background: transparent; box-shadow: none; padding: 0;
}
.b-cat-row {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  overflow: visible;
  padding-bottom: 4px;
  margin-bottom: 12px;
}
.res-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.b-res-card {
  text-align: left;
  background: var(--ub-surface);
  font: inherit;
  width: 100%;
  padding: var(--ub-space-5);
  box-shadow: var(--ub-shadow-card);
  cursor: pointer;
  color: var(--ub-ink);
}
.res-top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.res-title {
  flex: 1;
  font-size: 14px;
  font-weight: 650;
}
.b-res-premium-hint {
  font-size: 12px;
  color: var(--ub-danger);
  margin-top: 6px;
}
.res-intro {
  margin-top: 5px;
  font-size: 14px;
  color: var(--ub-sub);
  line-height: 1.6;
}
.res-link {
  margin-top: 9px;
  display: flex;
  align-items: center;
  gap: 6px;
  background: var(--ub-canvas);
  border-radius: 9px;
  padding: 8px 10px;
  color: var(--ub-faint);
  font-size: 12px;
}
.res-url {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.res-ext {
  color: var(--ub-blue);
  font-weight: 650;
  flex-shrink: 0;
}
.res-mask {
  color: var(--ub-danger);
  font-weight: 600;
  flex-shrink: 0;
}
.res-foot {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 10px;
  font-size: 12px;
  color: var(--ub-faint);
}
.res-owner {
  flex: 1;
}
.res-stat {
  display: inline-flex;
  align-items: center;
  gap: 3px;
}
.res-foot svg.on {
  color: var(--ub-warning);
  fill: currentColor;
}
.res-arrow {
  color: var(--ub-border);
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
