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
import { hasAppBack, leaveCompanion } from '../utils/companionReturn'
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
const filteredResult = ref(false)
function clearFilters() {
  query.value = ''
  if (category.value) category.value = ''
  else load()
}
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
    if (isCurrent()) {
      filteredResult.value = selectedTab === 'all' && Boolean(selectedCategory || search)
      rows.value = result
    }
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
  <div class="ub-r2">
    <div class="nav">
      <button
        class="back"
        type="button"
        :aria-label="hasAppBack(router) ? '返回上一页' : '返回自习室'"
        @click="leaveCompanion(router, '/rooms')"
      >
        <ArrowLeft :size="20" />
      </button>
      <div class="nav-title">资料库</div>
      <button class="publish" :class="{ locked: !isVip }" @click="publish">
        <Lock v-if="!isVip" :size="15" />
        <Plus v-else :size="16" />发布资料
      </button>
    </div>

    <div class="page">
      <div class="tabs" role="group" aria-label="资料范围">
        <button
          v-for="t in TAB"
          :key="t.id"
          :aria-pressed="tab === t.id"
          :class="{ on: tab === t.id }"
          @click="tab = t.id"
        >
          {{ t.label }}
        </button>
      </div>

      <template v-if="tab === 'all'">
        <form class="search-row" @submit.prevent="load">
          <div class="search-box">
            <Search :size="16" />
            <input
              v-model="query"
              aria-label="搜索资料标题或简介"
              placeholder="搜索标题或简介"
              maxlength="40"
            />
          </div>
          <button class="btn btn-outline btn-sm" type="submit">搜索</button>
        </form>
        <div class="cat-row" role="group" aria-label="资料分类">
          <button
            class="cat-chip"
            :aria-pressed="!category"
            :class="{ on: !category }"
            @click="category = ''"
          >
            {{ '全部' }}
          </button>
          <button
            v-for="c in CATEGORIES"
            :key="c"
            class="cat-chip"
            :aria-pressed="category === c"
            :class="{ on: category === c }"
            @click="category = c"
          >
            {{ c }}
          </button>
        </div>
      </template>

      <div v-if="loading" class="empty">读取中…</div>
      <div v-else-if="loadError" class="empty-guide" role="status">
        <div class="empty-title">{{ loadError }}</div>
        <button class="btn btn-outline btn-sm" @click="load">重新加载</button>
      </div>
      <div v-else-if="!rows.length && filteredResult" class="empty-guide" role="status">
        <div class="empty-title">没有找到匹配的资料</div>
        <p>可以更换关键词或清除筛选，重新查看全部资料。</p>
        <button type="button" class="btn btn-outline btn-sm" @click="clearFilters">清除筛选</button>
      </div>
      <div v-else-if="!rows.length" class="empty-guide">
        <span class="empty-ic"><FolderOpen :size="28" /></span>
        <div class="empty-title">
          {{
            tab === 'fav' ? '还没有收藏资料' : tab === 'mine' ? '你还没有发布过资料' : '还没有资料'
          }}
        </div>
        <div class="empty-sub">
          {{
            tab === 'fav'
              ? '看到喜欢的资料就点收藏，它会出现在这里。'
              : '资料库收录研友分享的学习资料，每份资料都附一个外部网盘链接，站内不存文件。成为第一位分享者吧。'
          }}
        </div>
        <button v-if="tab === 'fav'" class="btn btn-primary btn-sm" @click="tab = 'all'">
          去资料库看看
        </button>
        <button v-else class="btn btn-primary btn-sm" @click="publish">
          <Plus :size="14" />发布第一份资料
        </button>
      </div>
      <div v-else class="res-list">
        <button v-for="r in rows" :key="r.id" class="res-card" @click="open(r)">
          <div class="res-top">
            <span class="res-title">{{ r.title }}</span><span
              v-if="r.review_status !== 'approved'"
              >{{ r.review_status === 'pending' ? '待审核' : '已驳回' }}</span
            >
            <span v-if="r.is_premium" class="res-premium">精品</span>
            <span v-if="r.category" class="res-cat">{{ r.category }}</span>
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
  .nav {
    max-width: 1100px;
    margin: 0 auto;
    padding-left: 0;
    padding-right: 0;
    padding-top: 28px;
  }
}
.empty-ic {
  width: 56px;
  height: 56px;
  margin: 0 auto 10px;
  border-radius: 16px;
  display: grid;
  place-items: center;
  color: var(--primary);
  background: #eef0fe;
}
.back {
  border: none;
  background: #fff;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--sub);
  cursor: pointer;
  box-shadow: var(--shadow-soft);
}
.publish {
  margin-left: auto;
  border: none;
  border-radius: 10px;
  background: var(--primary);
  color: #fff;
  font-size: 14px;
  font-weight: 600;
  padding: 9px 13px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  cursor: pointer;
}
.publish.locked {
  background: #eef1f6;
  color: var(--faint);
}
.tabs {
  display: flex;
  gap: 6px;
  background: #fff;
  border-radius: 12px;
  padding: 4px;
  margin-bottom: 12px;
  box-shadow: var(--shadow-soft);
}
.tabs button {
  flex: 1;
  border: none;
  background: transparent;
  padding: 9px 0;
  border-radius: 9px;
  font-size: 14px;
  color: var(--sub);
  cursor: pointer;
}
.tabs button.on {
  background: var(--primary);
  color: #fff;
  font-weight: 600;
}
.empty-guide {
  text-align: center;
  padding: 30px 18px;
  background: #fff;
  border-radius: var(--radius);
  box-shadow: var(--shadow-soft);
}
.empty-title {
  font-size: 16px;
  font-weight: 800;
}
.empty-sub {
  margin: 7px 0 14px;
  font-size: 14px;
  color: var(--sub);
  line-height: 1.7;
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
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 11px;
  padding: 0 12px;
  color: var(--faint);
}
.search-box input {
  flex: 1;
  height: 40px;
  border: none;
  background: none;
  outline: none;
  font-size: 14px;
}
.cat-row {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  overflow: visible;
  padding-bottom: 4px;
  margin-bottom: 12px;
}
.cat-chip {
  border: 1.5px solid var(--line);
  background: #fff;
  color: var(--sub);
  border-radius: 999px;
  padding: 6px 12px;
  font-size: 14px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}
.cat-chip.on {
  border-color: transparent;
  background: var(--primary);
  color: #fff;
}
.res-list {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.res-card {
  text-align: left;
  background: #fff;
  border: none;
  border-radius: var(--radius);
  padding: 15px 16px 13px;
  box-shadow: var(--shadow-soft);
  cursor: pointer;
  color: var(--ink);
}
.res-top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.res-title {
  flex: 1;
  font-size: 14px;
  font-weight: 700;
}
.res-cat {
  font-size: 12px;
  font-weight: 700;
  color: var(--primary);
  background: #eef4fb;
  padding: 2px 8px;
  border-radius: 999px;
}
.res-premium {
  font-size: 12px;
  font-weight: 700;
  color: #b45309;
  background: #fff3df;
  padding: 2px 8px;
  border-radius: 999px;
}
.res-premium-hint {
  font-size: 12px;
  color: var(--tomato-deep);
  margin-top: 6px;
}
.res-intro {
  margin-top: 5px;
  font-size: 14px;
  color: var(--sub);
  line-height: 1.6;
}
.res-link {
  margin-top: 9px;
  display: flex;
  align-items: center;
  gap: 6px;
  background: #f7f9fc;
  border-radius: 9px;
  padding: 8px 10px;
  color: var(--faint);
  font-size: 12px;
}
.res-url {
  flex: 1;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.res-ext {
  color: var(--primary);
  font-weight: 700;
  flex-shrink: 0;
}
.res-mask {
  color: var(--tomato-deep);
  font-weight: 600;
  flex-shrink: 0;
}
.res-foot {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-top: 10px;
  font-size: 12px;
  color: var(--faint);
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
  color: var(--accent-deep);
  fill: currentColor;
}
.res-arrow {
  color: #cad2de;
}

.ub-r2 .back {
  min-width: 44px;
  min-height: 44px;
}
</style>

<style scoped>
/* R2: preserve existing business events, permissions and data. */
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
.ub-r2 :is(.btn, .primary, .ghost):active:not(:disabled) {
  transform: scale(0.98);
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
.ub-r2 .res-list {
  display: grid;
  gap: 12px;
}
.ub-r2 .res-card {
  border: 1px solid var(--line);
  border-radius: 16px;
  box-shadow: 0 4px 16px #243a5e08;
  transition: border-color 0.2s;
}
.ub-r2 .res-top {
  gap: 8px;
  flex-wrap: wrap;
}
.ub-r2 .res-title,
.ub-r2 .res-intro,
.ub-r2 .res-url {
  overflow-wrap: anywhere;
}
.ub-r2 .res-intro {
  line-height: 1.7;
}
.ub-r2 .cat-chip {
  min-height: 36px;
}
.ub-r2 .search-box {
  min-height: 44px;
}
.ub-r2 .res-premium-hint {
  border-radius: 9px;
}
.ub-r2 .res-foot {
  flex-wrap: wrap;
  gap: 8px;
}
@media (hover: hover) {
  .ub-r2 .res-card:hover {
    border-color: var(--primary);
  }
}
</style>
