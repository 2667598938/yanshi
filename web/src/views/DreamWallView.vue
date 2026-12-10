<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount, nextTick } from 'vue'
import { useSchoolsStore } from '../stores/schools'
import SchoolBullets from '../components/SchoolBullets.vue'
import BlobImage from '../components/BlobImage.vue'
import CampusAlbum from '../components/CampusAlbum.vue'
import { useRouter, useRoute } from 'vue-router'
import { ArrowLeft, MapPin, ChevronRight, Upload } from 'lucide-vue-next'
import { SCHOOL_MAP } from '../data/schools'
import { useAuthStore } from '../stores/auth'
import { schoolApi, attachmentApi } from '../api'
import { localAccountScope } from '../db'
import { useToast } from '../composables/useToast'
import { useExamCountdown } from '../composables/useExamCountdown'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()
const { toast } = useToast()
// 梦校墙是放自己梦校的地方：轮播只转当前梦校的图；倒计时和首页同一天数。
const dreamKey = computed(() => auth.user?.target_school || '')
const { examDate, days } = useExamCountdown()
const schools = ref([])
const catalog = useSchoolsStore()
const active = ref(null)
const albumIndex = ref(0)
const fullscreen = ref(false)
let albumTrigger
// P2：墙上直接上传自己的梦校图（只用本地图片与用户上传，不爬取官网图片）。
// 3 步：点上传 → 选图 → 保存后显示在墙上。上传即保存，不用再去管理页点保存。
const uploading = ref(false)
const dreamUploadInput = ref(null)
const dreamSchoolRow = computed(
  () => schools.value.find((row) => row.key === dreamKey.value) || null,
)
async function uploadDreamImages(event) {
  const files = Array.from(event?.target?.files || [])
  if (event?.target) event.target.value = ''
  if (!files.length || uploading.value) return
  const key = dreamKey.value
  if (!key || !dreamSchoolRow.value) {
    toast('先选定梦校，再上传它的校园图')
    return
  }
  if (!catalog.rows.some((row) => row.key === key)) {
    toast('先在“管理我的梦校”里添加这所学校')
    return
  }
  const scope = localAccountScope()
  const owner = auth.user?.id
  const isCurrent = () => scope.isCurrent() && auth.user?.id === owner
  uploading.value = true
  try {
    const newKeys = []
    for (const file of files) {
      const result = await attachmentApi.uploadImage(file, 'school')
      if (!isCurrent()) return
      if (result?.key) newKeys.push(result.key)
    }
    if (!newKeys.length) throw new Error('图片上传失败，请重试')
    const updated = await schoolApi.appendAlbum(key, newKeys)
    if (!isCurrent()) return
    await catalog.updateCatalog(
      catalog.rows.map((row) => (row.key === key ? updated : row)),
      scope,
    )
    if (alive && isCurrent()) toast(`已上传 ${newKeys.length} 张，已显示在梦校墙上`)
  } catch (e) {
    if (alive && isCurrent()) toast(e.message || '上传失败，请重试')
  } finally {
    uploading.value = false
  }
}
const image = computed(
  () => active.value?.album?.[albumIndex.value % active.value.album.length] || active.value?.view,
)
let interval
let alive = true
let lastManual = 0
function pickSchool(school, trigger = null) {
  albumTrigger = trigger
  active.value = school
  albumIndex.value = 0
  lastManual = Date.now()
}
function holdCarousel() {
  lastManual = Date.now()
}
function updateFullscreen(value) {
  fullscreen.value = value
  holdCarousel()
}
function pickAlbum(index) {
  albumIndex.value = index
  holdCarousel()
}
async function closeAlbum() {
  active.value = null
  fullscreen.value = false
  await nextTick()
  albumTrigger?.focus({ preventScroll: true })
  albumTrigger = null
}
function merge(rows) {
  if (!Array.isArray(rows)) return
  schools.value = rows.map((row) => {
    const local = SCHOOL_MAP[row.key] || {
      color: '#596b82',
      logo: '',
      view: '',
      motto: '',
      city: '',
    }
    return {
      ...local,
      ...row.info,
      key: row.key,
      name: row.name,
      short: row.short,
      logo: row.logo_key || local.logo,
      view: row.album_keys?.[0] || local.view,
      album: row.album_keys?.length ? row.album_keys : [local.view],
    }
  })
}
watch(
  () => catalog.rows,
  (rows) => {
    merge(rows)
    if (active.value) {
      const fresh = schools.value.find((row) => row.key === active.value.key)
      if (fresh) active.value = fresh
      else void closeAlbum()
    }
  },
)
onMounted(async () => {
  interval = setInterval(() => {
    // 自动轮播只属于当前梦校：点开别的学校只手动切图，不自动转。
    if (
      !fullscreen.value &&
      !window.matchMedia?.('(prefers-reduced-motion: reduce)').matches &&
      active.value &&
      active.value.key === dreamKey.value &&
      (active.value.album?.length || 0) > 1 &&
      document.visibilityState === 'visible' &&
      Date.now() - lastManual >= 10000
    )
      albumIndex.value += 1
  }, 5000)
  await catalog.load()
  if (!alive) return
  merge(catalog.rows)
  const requested = schools.value.find((row) => row.key === route.query.school)
  if (requested) pickSchool(requested)
})
onBeforeUnmount(() => {
  alive = false
  clearInterval(interval)
})
</script>

<template>
  <div class="ub-page ub-arrive dream-wall-page">
    <div class="ub-page-head">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="ub-title">梦校墙</div>
    </div>

    <div class="page-main">
      <div class="wall-hero">
        <div class="wh-title">把想去的地方，贴在每天看得见的地方</div>
        <div class="wh-sub">
          已内置 12 所高校（含南理工、齐大、中南、东南、北航），支持自定义新增
        </div>
        <div class="wh-countdown">
          <template v-if="examDate"
            >考研初试{{ days < 0 ? '已过去' : '还有' }} <strong>{{ Math.abs(days) }}</strong> 天 ·
            {{ examDate }}</template
          >
          <template v-else>初试日期未设置</template>
        </div>
        <div class="wh-meta">
          {{ schools.length }} 所院校 · 当前 {{ dreamSchoolRow?.name || '未选定' }}
        </div>
        <SchoolBullets class="hero-bullets" />
      </div>

      <div class="wall-tools">
        <button class="ub-btn ub-btn--primary" @click="router.push('/schools/manage')">
          管理我的梦校
        </button>
        <div v-if="dreamKey" class="dream-upload">
          <input
            ref="dreamUploadInput"
            class="dream-upload-input"
            type="file"
            accept="image/jpeg,image/png,image/webp"
            multiple
            hidden
            :disabled="uploading"
            @change="uploadDreamImages"
          />
          <button class="ub-btn ub-btn--secondary" :disabled="uploading" @click="dreamUploadInput?.click()">
            <Upload :size="16" />{{ uploading ? '上传中…' : '上传我的梦校图' }}
          </button>
          <span class="upload-hint"
            >选图即保存，第一张会成为梦校主图；只传自己的照片，不爬取官网图片。</span
          >
        </div>
        <p v-else-if="schools.length" class="no-dream-hint">
          还没有选定梦校：先选定梦校，再上传它的校园图，轮播会围着它转。
        </p>
      </div>
      <div v-if="!catalog.hasSnapshot" class="ub-card wall-empty" aria-live="polite">
        <span class="wall-empty-ic"><MapPin :size="26" aria-hidden="true" /></span>
        <div class="ub-empty__title">
          {{ catalog.loading ? '正在读取梦校墙' : '暂时无法读取梦校墙' }}
        </div>
        <button
          v-if="!catalog.loading"
          type="button"
          class="ub-btn ub-btn--secondary"
          @click="catalog.load(true)"
        >
          重试读取院校
        </button>
      </div>
      <div v-else-if="!schools.length" class="ub-card wall-empty">
        <span class="wall-empty-ic"><MapPin :size="26" /></span>
        <div class="ub-empty__title">还没有梦校</div>
        <div class="ub-empty__sub">
          先添加一所想去的学校，倒计时、校园图和每天的第一眼都会围着它转。
        </div>
        <button class="ub-btn ub-btn--primary ub-btn--sm" @click="router.push('/schools/manage')">
          添加第一所梦校
        </button>
      </div>
      <div v-else class="school-grid">
        <button
          v-for="s in schools"
          :key="s.key"
          class="school-card"
          :class="{ 'is-dream': s.key === dreamKey }"
          :style="{ '--sc': s.color }"
          aria-haspopup="dialog"
          @click="pickSchool(s, $event.currentTarget)"
        >
          <BlobImage class="sc-view" :src="s.view" :alt="s.name" />
          <span v-if="s.key === dreamKey" class="dream-badge">我的梦校</span>
          <span
            v-if="s.assetsPending"
            class="pending-badge"
            title="该校校园风景照尚未补齐，当前为纹章占位图"
            >照片待补</span
          >
          <div class="sc-body">
            <BlobImage class="sc-logo" :src="s.logo" :alt="s.name" />
            <div class="sc-main">
              <div class="sc-name">{{ s.name }}</div>
              <div class="sc-city"><MapPin :size="11" />{{ s.city }}</div>
            </div>
            <ChevronRight :size="16" class="sc-arrow" />
          </div>
        </button>
      </div>
    </div>

    <CampusAlbum
      v-if="active"
      :school="active"
      :image="image"
      :index="albumIndex % (active.album?.length || 1)"
      @close="closeAlbum"
      @select="pickAlbum"
      @interaction="holdCarousel"
      @fullscreen="updateFullscreen"
    />
  </div>
</template>

<style scoped>
.ub-icon-btn {
  border: none;
  background: var(--ub-surface);
  width: 36px;
  height: 36px;
  border-radius: 10px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--ub-sub);
  cursor: pointer;
  box-shadow: var(--ub-shadow-card);
}
.wall-hero {
  border-radius: 20px;
  padding: 22px 24px 16px;
  background: linear-gradient(140deg, var(--ub-ink), var(--ub-link));
  color: var(--ub-surface);
  margin-bottom: 14px;
  overflow: hidden;
}
.wh-title {
  font-size: 17px;
  font-weight: 700;
  line-height: 1.6;
}
.wh-sub {
  font-size: 12px;
  color: var(--ub-surface);
  margin-top: 7px;
}
.wh-countdown {
  margin-top: 10px;
  font-size: 14px;
  color: var(--ub-warning);
}
.wh-countdown strong {
  font-size: 24px;
}
.wh-meta {
  margin-top: 5px;
  font-size: 12px;
  color: var(--ub-surface);
}
.hero-bullets {
  margin-top: 8px;
}
.hero-bullets :deep(.bullet-actions) {
  justify-content: flex-start !important;
}
.hero-bullets :deep(.bullet-window) {
  height: 24px;
}
.hero-bullets :deep(.bullet) {
  line-height: 24px;
}
.no-dream-hint {
  font-size: 13px;
  color: var(--ub-sub);
  margin: 0;
}
.wall-tools {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}
.wall-tools > .ub-btn {
  flex-shrink: 0;
}
.dream-upload {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.dream-upload .ub-btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.upload-hint {
  font-size: 12px;
  color: var(--ub-faint);
  line-height: 1.6;
}
.wall-empty {
  text-align: center;
  padding: 40px 20px;
}
.wall-empty-ic {
  width: 58px;
  height: 58px;
  border-radius: 17px;
  margin: 0 auto 12px;
  display: grid;
  place-items: center;
  color: var(--ub-blue);
  background: var(--ub-surface-soft);
}
.ub-empty__title {
  font-size: 16px;
  font-weight: 800;
}
.ub-empty__sub {
  margin: 7px 0 14px;
  font-size: 14px;
  line-height: 1.7;
  color: var(--ub-sub);
}
.dream-badge {
  position: absolute;
  top: 8px;
  right: 8px;
  z-index: 1;
  background: var(--ub-warning);
  color: var(--ub-warning);
  font-size: 11px;
  font-weight: 700;
  border-radius: 999px;
  padding: 3px 8px;
}
.pending-badge {
  position: absolute;
  top: 8px;
  left: 8px;
  z-index: 1;
  background: rgba(15, 23, 42, 0.72);
  color: var(--ub-surface);
  font-size: 11px;
  font-weight: 700;
  border: 1px dashed var(--ub-surface);
  border-radius: 999px;
  padding: 3px 8px;
}
.school-grid {
  display: grid;
  grid-template-columns: 1fr 1fr;
  gap: 10px;
  align-items: start;
}
.school-card.is-dream {
  grid-column: 1 / -1;
  order: -1;
}
.school-card {
  position: relative;
  border: none;
  padding: 0;
  border-radius: 14px;
  overflow: hidden;
  background: var(--ub-surface);
  box-shadow: var(--ub-shadow-card);
  cursor: pointer;
  text-align: left;
}
.sc-view {
  width: 100%;
  height: 104px;
  object-fit: cover;
  display: block;
}
.sc-body {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 9px 10px;
  background: var(--ub-surface);
}
.sc-logo {
  width: 28px;
  height: 28px;
  border-radius: 50%;
  object-fit: cover;
  border: 1.5px solid var(--sc);
}
.sc-main {
  flex: 1;
  min-width: 0;
}
.sc-name {
  font-size: 14px;
  font-weight: 700;
  color: var(--ub-ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.sc-city {
  display: flex;
  align-items: center;
  gap: 2px;
  font-size: 12px;
  color: var(--ub-faint);
  margin-top: 1px;
}
.sc-arrow {
  color: var(--ub-border);
  flex-shrink: 0;
}
@media (min-width: 960px) {
  .ub-page-head,
  .dream-wall-page {
    max-width: 1180px;
    margin: 0 auto;
    padding-left: 0;
    padding-right: 0;
  }
  .school-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .school-card.is-dream {
    grid-column: span 2;
    order: -1;
  }
}
@media (max-width: 600px) {
  .hero-bullets :deep(.bullet) {
    animation: none;
    white-space: normal;
    line-height: 1.7;
  }
  .hero-bullets :deep(.bullet-window) {
    height: auto;
  }
}
/* ===== Unbound 全站补齐（A 组学习类）：与批准页同一套令牌/共享类 =====
   页面骨架、标题层级、焦点、触控、弹层与减少动态在此收口；
   颜色一律 var(--ub-*)，深色随令牌切换，不写页面级深色色值。 */
.ub-page {
  min-height: calc(100dvh - var(--tabbar-h, 0px));
}
.ub-page-head {
  justify-content: flex-start;
  align-items: flex-start;
}
.ub-page-head > div {
  flex: 1;
  min-width: 0;
}
.ub-title {
  font-size: clamp(24px, 3vw, 32px);
}
.ub-page-head .ub-icon-btn {
  width: var(--ub-touch-min);
  height: var(--ub-touch-min);
  flex: none;
}
.ub-subtitle {
  margin-top: var(--ub-space-1);
  font-size: var(--ub-text-sm);
  line-height: var(--ub-leading-snug);
}
.ub-label {
  display: block;
  margin: var(--ub-space-4) 0 var(--ub-space-2);
}
.ub-field > .ub-label,
.ub-field > span {
  margin: 0;
}
:where(button, a, input, select, textarea, summary, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
input[type='checkbox'],
input[type='radio'],
input[type='range'] {
  accent-color: var(--ub-blue);
}
.sheet {
  background: var(--ub-surface);
  color: var(--ub-ink);
  border: 1px solid var(--ub-border);
  box-shadow: var(--ub-shadow-raised);
}
.sheet-title {
  font-size: var(--ub-text-xl);
  font-weight: var(--ub-weight-heading);
  letter-spacing: var(--ub-tracking-tight);
  color: var(--ub-ink);
}
.mask {
  background: rgba(15, 23, 42, 0.42);
}
@media (prefers-reduced-motion: reduce) {
  :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}

.wall-hero {
  background: var(--ub-surface);
  border: 1px solid var(--ub-border);
  border-radius: var(--ub-radius-2xl);
  box-shadow: var(--ub-shadow-card);
  color: var(--ub-ink);
}
.wh-title {
  color: var(--ub-ink);
  font-size: var(--ub-text-lg);
  font-weight: var(--ub-weight-heading);
  letter-spacing: var(--ub-tracking-tight);
}
.wh-sub,
.wh-meta {
  color: var(--ub-sub);
}
.wh-countdown {
  color: var(--ub-link);
}
.school-card:focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
.hero-bullets :deep(button) {
  min-height: var(--ub-touch-min);
}
</style>
