<script setup>
import { ref, computed, watch, onMounted, onBeforeUnmount } from 'vue'
import { useSchoolsStore } from '../stores/schools'
import SchoolBullets from '../components/SchoolBullets.vue'
import BlobImage from '../components/BlobImage.vue'
import { useRouter, useRoute } from 'vue-router'
import { ArrowLeft, MapPin, Quote, ChevronRight, Upload } from 'lucide-vue-next'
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
function pickSchool(school) {
  active.value = school
  albumIndex.value = 0
  lastManual = Date.now()
}
function pickAlbum(index) {
  albumIndex.value = index
  lastManual = Date.now()
}
function merge(rows) {
  if (!Array.isArray(rows)) return
  schools.value = rows.map((row) => {
    const local = SCHOOL_MAP[row.key] || {
      color: '#526484',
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
    if (active.value)
      active.value = schools.value.find((row) => row.key === active.value.key) || null
  },
)
onMounted(async () => {
  interval = setInterval(() => {
    // 自动轮播只属于当前梦校：点开别的学校只手动切图，不自动转。
    if (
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
  <div class="ub-r2">
    <div class="nav">
      <button class="back" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="nav-title">梦校墙</div>
    </div>

    <div class="page">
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
        <button class="btn btn-primary" @click="router.push('/schools/manage')">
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
          <button class="btn btn-outline" :disabled="uploading" @click="dreamUploadInput?.click()">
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
      <div v-if="!schools.length" class="card wall-empty">
        <span class="wall-empty-ic"><MapPin :size="26" /></span>
        <div class="empty-title">还没有梦校</div>
        <div class="empty-sub">
          先添加一所想去的学校，倒计时、校园图和每天的第一眼都会围着它转。
        </div>
        <button class="btn btn-primary btn-sm" @click="router.push('/schools/manage')">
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
          @click="pickSchool(s)"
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

    <div v-if="active" class="mask" @click.self="active = null">
      <div class="sheet" :style="{ '--sc': active.color }">
        <BlobImage :key="image" class="big-view" :src="image" :alt="active.name" />
        <div class="big-body">
          <BlobImage class="big-logo" :src="active.logo" :alt="active.name" />
          <div>
            <div class="big-name">{{ active.name }}</div>
            <div class="big-city"><MapPin :size="12" />{{ active.city }}</div>
          </div>
        </div>
        <div v-if="active.album?.length > 1" class="motto">
          <button
            v-for="(key, i) in active.album"
            :key="key"
            class="btn btn-outline btn-sm"
            @click="pickAlbum(i)"
          >
            {{ i + 1 }}
          </button>
        </div>
        <p v-if="active.description || active.info?.description">
          {{ active.description || active.info?.description }}
        </p>
        <div class="motto"><Quote :size="15" />{{ active.motto }}</div>
        <button class="btn btn-ghost btn-block" @click="active = null">收好，继续学</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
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
.wall-hero {
  border-radius: 20px;
  padding: 22px 24px 16px;
  background: linear-gradient(140deg, #0f1f3a, #31547f);
  color: #eef4ff;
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
  color: rgba(238, 244, 255, 0.62);
  margin-top: 7px;
}
.wh-countdown {
  margin-top: 10px;
  font-size: 14px;
  color: #ffe9c4;
}
.wh-countdown strong {
  font-size: 24px;
}
.wh-meta {
  margin-top: 5px;
  font-size: 12px;
  color: rgba(238, 244, 255, 0.56);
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
  color: var(--sub);
  margin: 0;
}
.wall-tools {
  display: flex;
  align-items: center;
  gap: 14px;
  flex-wrap: wrap;
  margin-bottom: 14px;
}
.wall-tools > .btn {
  flex-shrink: 0;
}
.dream-upload {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
}
.dream-upload .btn {
  display: inline-flex;
  align-items: center;
  gap: 6px;
}
.upload-hint {
  font-size: 12px;
  color: var(--faint);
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
  color: var(--primary);
  background: #eef0fe;
}
.empty-title {
  font-size: 16px;
  font-weight: 800;
}
.empty-sub {
  margin: 7px 0 14px;
  font-size: 14px;
  line-height: 1.7;
  color: var(--sub);
}
.dream-badge {
  position: absolute;
  top: 8px;
  right: 8px;
  z-index: 1;
  background: var(--accent, #f0a830);
  color: #3a2700;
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
  background: rgba(30, 27, 75, 0.72);
  color: rgba(255, 255, 255, 0.9);
  font-size: 11px;
  font-weight: 700;
  border: 1px dashed rgba(255, 255, 255, 0.6);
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
  background: #fff;
  box-shadow: var(--shadow-soft);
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
  background: #fff;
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
  color: var(--ink);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.sc-city {
  display: flex;
  align-items: center;
  gap: 2px;
  font-size: 12px;
  color: var(--faint);
  margin-top: 1px;
}
.sc-arrow {
  color: #c9d2df;
  flex-shrink: 0;
}
.mask {
  position: fixed;
  inset: 0;
  background: rgba(15, 23, 42, 0.5);
  display: flex;
  align-items: flex-end;
  justify-content: center;
  z-index: 150;
}
.sheet {
  width: 100%;
  max-width: 520px;
  background: #fff;
  border-radius: 22px 22px 0 0;
  overflow: hidden;
  padding-bottom: calc(18px + env(safe-area-inset-bottom));
}
.big-view {
  width: 100%;
  height: 190px;
  object-fit: cover;
  display: block;
}
.big-body {
  display: flex;
  align-items: center;
  gap: 11px;
  padding: 16px 18px 0;
}
.big-logo {
  width: 46px;
  height: 46px;
  border-radius: 50%;
  object-fit: cover;
  border: 2px solid var(--sc);
}
.big-name {
  font-size: 16px;
  font-weight: 800;
}
.big-city {
  display: flex;
  align-items: center;
  gap: 3px;
  font-size: 12px;
  color: var(--faint);
  margin-top: 2px;
}
.motto {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 14px 18px;
  font-size: 14px;
  line-height: 1.7;
  color: var(--sc);
  font-weight: 600;
}
.sheet .btn {
  width: calc(100% - 36px);
  margin: 0 18px;
}
@media (min-width: 960px) {
  .nav,
  .page {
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
</style>

<style scoped>
.ub-r2{min-width:0;}.ub-r2 :is(a,button,input,textarea,select,[tabindex]):focus-visible{outline:2px solid var(--primary,#2866d2);outline-offset:3px;}.ub-r2 .tnum{font-variant-numeric:tabular-nums;}@keyframes ub-local-in{from{opacity:.5;transform:translateY(4px)}to{opacity:1;transform:none}}@media(prefers-reduced-motion:reduce){.ub-r2 :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-r2 .school-grid{gap:14px;}.ub-r2 .school-card{border-radius:17px;overflow:hidden;border:1px solid var(--line);transition:border-color .2s,box-shadow .2s;}.ub-r2 .school-card.is-dream{border:2px solid var(--primary);}.ub-r2 .sc-view{transition:transform .45s cubic-bezier(.2,.8,.2,1);}.ub-r2 :is(.sc-name,.wh-title){overflow-wrap:anywhere;}.ub-r2 .wall-tools{flex-wrap:wrap;gap:8px;}.ub-r2 .wh-countdown{font-variant-numeric:tabular-nums;letter-spacing:-.04em;}@media(hover:hover) and (pointer:fine){.ub-r2 .school-card:hover .sc-view{transform:scale(1.035);}.ub-r2 .school-card:hover{box-shadow:0 8px 22px #243a5e14;}}@media(max-width:520px){.ub-r2 .school-grid{gap:8px;}}
</style>
