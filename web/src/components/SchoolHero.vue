<script setup>
import { computed, nextTick, ref, watch, onMounted, onBeforeUnmount } from 'vue'
import BlobImage from './BlobImage.vue'
import { useSchoolsStore } from '../stores/schools'
import { MapPin, ChevronLeft, ChevronRight } from 'lucide-vue-next'
import { SCHOOL_MAP, SCHOOLS } from '../data/schools'
import { useAuthStore } from '../stores/auth'
import { useClockStore } from '../stores/clock'
import { useTimeNodesStore } from '../stores/timeNodes'
import { diffDayKeys } from '../utils/date'
import { useProfileStore } from '../stores/profile'
import { useToast } from '../composables/useToast'
import { useExamCountdown } from '../composables/useExamCountdown'
import { useRouter } from 'vue-router'
import SchoolBullets from './SchoolBullets.vue'

const schools = ref([])
const catalog = useSchoolsStore()
const auth = useAuthStore()
const clock = useClockStore()
const nodes = useTimeNodesStore()
const router = useRouter()
const profile = useProfileStore()
const { toast } = useToast()
const props = defineProps({
  compact: Boolean,
  banner: Boolean,
  admission: { type: Object, default: null },
})
const choosing = ref(false)
const switching = ref(false)
const schoolPicker = ref(null)
const pickerTrigger = ref(null)
const candidateSchool = ref('')
// 只认用户自己选定的梦校：target_school 为空 = 还没选，不默认展示别人的学校。
const dreamKey = computed(() => auth.user?.target_school || '')
function mergeSchools(rows) {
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
      album: row.album_keys?.length ? row.album_keys : local.assetsPending ? [] : [local.view],
      hasRealAlbum: Boolean(row.album_keys?.length),
    }
  })
}
watch(() => catalog.rows, mergeSchools, { immediate: true })
const school = computed(() => {
  if (!dreamKey.value) return null
  return (
    schools.value.find((row) => row.key === dreamKey.value) ||
    (SCHOOL_MAP[dreamKey.value] ? { ...SCHOOL_MAP[dreamKey.value], key: dreamKey.value } : null)
  )
})
// 首页第一屏最醒目的是自己的梦校风景：只轮播当前梦校的相册，有几张轮几张，
// 只有一张就静态展示；不再切到别的学校。倒计时在下方 exam-strip 同屏显示。
const albumIndex = ref(0)
let albumTimer
let albumManualAt = 0
const albumPaused = ref(false)
const hero = ref(null)
const bannerActions = ref(null)
let observer
let onScreen = true
const shownPhoto = ref(null)
const loadingPhoto = ref(null)
const failedPhoto = ref(false)
let photoId = 0
const photoLayers = computed(() => [shownPhoto.value, loadingPhoto.value].filter(Boolean))
const albumManualPaused = ref(false)
const reducedMotion = ref(false)
let motionPreference
function syncMotionPreference() {
  reducedMotion.value = Boolean(motionPreference?.matches)
}
// Demo imagery is labelled as such and never picks a target school for the user.
const sampleScenery = [
  ...new Set(SCHOOLS.filter((row) => row.view && !row.assetsPending).map((row) => row.view)),
]
const albumImages = computed(() => {
  if (!school.value) return props.banner ? sampleScenery : []
  if (school.value.assetsPending && !school.value.hasRealAlbum) return []
  const list = (school.value.album || []).filter((key) => key && key !== school.value.logo)
  return list.length
    ? [...new Set(list)]
    : school.value.view && school.value.view !== school.value.logo
      ? [school.value.view]
      : []
})
const campusImage = computed(() => albumImages.value[albumIndex.value] || '')
function requestPhoto() {
  const source = campusImage.value
  if (!source || shownPhoto.value?.source === source || loadingPhoto.value?.source === source)
    return
  failedPhoto.value = false
  loadingPhoto.value = { id: ++photoId, source }
}

watch(
  [() => auth.user?.id, () => school.value?.key],
  () => {
    shownPhoto.value = null
    loadingPhoto.value = null
    failedPhoto.value = false
    albumIndex.value = 0
    requestPhoto()
  },
  { immediate: true },
)

watch(campusImage, (source) => {
  if (loadingPhoto.value?.source !== source) loadingPhoto.value = null
  if (!source) {
    shownPhoto.value = null
    failedPhoto.value = false
    return
  }
  failedPhoto.value = false
  requestPhoto()
})

function completePhoto(id, loaded) {
  if (loadingPhoto.value?.id !== id) return
  if (loaded) shownPhoto.value = loadingPhoto.value
  else failedPhoto.value = true
  loadingPhoto.value = null
}

function retryPhoto() {
  albumManualAt = Date.now()
  requestPhoto()
}

function pickAlbum(i) {
  albumIndex.value = i
  albumManualAt = Date.now()
}
function stepAlbum(delta) {
  if (!albumImages.value.length) return
  pickAlbum((albumIndex.value + delta + albumImages.value.length) % albumImages.value.length)
}
// Hero 内倒计时（原型）：考研初试大字 + 下一个时间节点，接真实数据。
const { examDate, days: examDays } = useExamCountdown()
const primaryExamNames = new Set(['考研初试', '初试'])
const nextNode = computed(
  () =>
    nodes.list
      .filter(
        ({ value }) =>
          value.show_on_home &&
          !(value.target_date === examDate.value && primaryExamNames.has(value.node_name.trim())),
      )
      .map((row) => ({ ...row, days: diffDayKeys(clock.today, row.value.target_date) }))
      .filter((row) => row.days >= 0)
      .sort((a, b) => a.days - b.days)[0] || null,
)
onMounted(async () => {
  motionPreference = window.matchMedia?.('(prefers-reduced-motion: reduce)')
  syncMotionPreference()
  motionPreference?.addEventListener?.('change', syncMotionPreference)
  if (window.IntersectionObserver) {
    observer = new IntersectionObserver(([entry]) => {
      onScreen = entry.isIntersecting
    })
    observer.observe(hero.value)
  }
  albumTimer = setInterval(() => {
    if (
      !onScreen ||
      albumPaused.value ||
      albumManualPaused.value ||
      hero.value?.contains(document.activeElement) ||
      albumImages.value.length < 2
    )
      return
    if (
      reducedMotion.value ||
      document.visibilityState !== 'visible'
    )
      return
    if (Date.now() - albumManualAt < 12000) return
    albumIndex.value = (albumIndex.value + 1) % albumImages.value.length
  }, 5000)
  await catalog.load()
  await nodes.load().catch(() => {})
})
onBeforeUnmount(() => {
  motionPreference?.removeEventListener?.('change', syncMotionPreference)
  clearInterval(albumTimer)
  observer?.disconnect()
})
watch(
  () => albumImages.value.length,
  (n) => {
    if (albumIndex.value >= n) albumIndex.value = 0
  },
)
function goDreamWall(key) {
  router.push(key ? { path: '/dream-wall', query: { school: key } } : '/dream-wall')
}

async function openSchoolPicker() {
  if (!schools.value.length) return goDreamWall()
  candidateSchool.value = dreamKey.value
  choosing.value = true
  await nextTick()
  schoolPicker.value?.focus()
}

async function cancelSchoolPicker() {
  if (switching.value) return
  choosing.value = false
  await nextTick()
  pickerTrigger.value?.focus({ preventScroll: true })
}

async function selectDreamSchool(key) {
  const target = typeof key === 'string' ? key : candidateSchool.value
  if (!target || target === dreamKey.value || switching.value) return
  switching.value = true
  try {
    await profile.save({ target_school: target })
    choosing.value = false
    toast('梦校已切换')
  } catch (error) {
    toast(error.message || '切换失败，请重试')
  } finally {
    switching.value = false
  }
}
</script>

<template>
  <div
    class="campus-presentation"
    @focusin="banner && $event.target?.matches(':focus-visible') && (albumManualPaused = true)"
  >
    <div
      ref="hero"
      class="hero"
      :class="{ 'hero-compact': compact, 'hero-choosing': choosing, 'hero-campus-banner': banner }"
      :style="{ '--sc': school?.color || '#312e81' }"
      @mouseenter="albumPaused = true"
      @mouseleave="albumPaused = false"
    >
      <TransitionGroup
        :key="`${auth.user?.id || ''}:${school?.key || ''}`"
        tag="div"
        name="hero-photo"
        class="hero-photos"
        aria-hidden="true"
      >
        <div
          v-for="photo in photoLayers"
          :key="photo.id"
          class="hero-photo"
          :class="{ 'is-shown': photo.id === shownPhoto?.id }"
        >
          <BlobImage
            class="hero-bg"
            :src="photo.source"
            alt=""
            @load="completePhoto(photo.id, true)"
            @error="completePhoto(photo.id, false)"
          />
        </div>
      </TransitionGroup>
      <div class="hero-veil"></div>
      <span v-if="banner && school && !albumImages.length" class="campus-empty-note"
        >暂无校园照片</span
      >
      <span v-else-if="banner && failedPhoto" class="campus-empty-note">照片暂未加载</span>

      <div class="hero-inner">
        <template v-if="school">
          <div class="hero-top">
            <BlobImage class="seal" :src="school.logo" alt="" />
            <div class="school-meta">
              <button
                class="school-name"
                style="background: transparent; border: none; color: inherit"
                @click="goDreamWall(school.key)"
              >
                {{ school.name }} · 查看相册
              </button>
              <div class="school-motto">
                {{ school.motto
                }}<template v-if="compact && school.city"> · {{ school.city }}</template>
              </div>
              <div class="school-city">
                <MapPin :size="11" :stroke-width="2.4" />
                <span>{{ school.city }}</span>
              </div>
            </div>
            <span v-if="!compact" class="dream-tag">我的梦校</span>
            <span
              v-if="school.assetsPending && !school.hasRealAlbum"
              class="pending-tag"
              title="该校校园风景照尚未补齐，此处不会把纹章作为校园实景"
              >照片待补</span
            >
          </div>

          <div v-if="!banner && (examDate || nextNode || compact)" class="hero-countdown">
            <div v-if="examDate" class="hero-count-main">
              <span>考研初试 · {{ examDate }}</span
              ><strong class="tnum"
                >{{ examDays < 0 ? '已过去' : '还有' }} {{ Math.abs(examDays) }} 天</strong
              >
            </div>
            <div v-if="nextNode" class="hero-count-next">
              <span>{{ nextNode.value.node_name }} · {{ nextNode.value.target_date }}</span
              ><strong class="tnum">还有 {{ Math.abs(nextNode.days) }} 天</strong>
            </div>
            <router-link v-if="compact" class="hero-node-link" to="/settings/time-nodes"
              >考试节点</router-link
            >
            <router-link
              v-if="compact && admission?.target_total != null"
              class="hero-node-link hero-score"
              to="/admission"
            >
              目标 {{ admission.target_total }} 分<template v-if="admission.initial_total != null">
                · 初试 {{ admission.initial_total }} 分</template
              >
            </router-link>
          </div>

          <div v-if="!banner" class="hero-bullets"><SchoolBullets /></div>
        </template>
        <template v-else>
          <div class="hero-empty">
            <div class="hero-empty-title">{{ banner ? '校园风景示例' : '还没有选定梦校' }}</div>
            <p>
              {{
                banner ? '选定梦校后展示对应相册' : '先选一个目标学校，首页和梦校墙都会围着它转。'
              }}
            </p>
            <button
              v-if="!banner && !choosing"
              class="btn btn-primary pick-dream-btn"
              ref="pickerTrigger"
              @click="openSchoolPicker"
            >
              选你的梦校
            </button>
          </div>
        </template>
        <div v-if="school || banner" class="hero-foot">
          <div
            v-if="school && !banner && schools.length"
            class="hero-school-pills no-scrollbar"
            aria-label="梦校快捷切换"
          >
            <button
              v-for="option in schools"
              :key="option.key"
              type="button"
              class="hero-school-pill"
              :class="{ on: option.key === dreamKey }"
              :aria-pressed="option.key === dreamKey"
              :disabled="switching"
              @click="selectDreamSchool(option.key)"
            >
              <BlobImage
                v-if="option.logo"
                class="hero-pill-logo"
                :src="option.logo"
                :alt="option.name + '校徽'"
              />
              <span>{{ option.short || option.name }}</span>
            </button>
          </div>
          <div class="hero-foot-row">
            <button
              v-if="failedPhoto"
              class="album-nav retry-photo"
              type="button"
              @click="retryPhoto"
            >
              重试校园图
            </button>
            <div v-if="albumImages.length > 1" class="album-dots">
              <button
                type="button"
                class="album-nav"
                aria-label="上一张校园图"
                @click.stop="stepAlbum(-1)"
              >
                <ChevronLeft :size="14" />
              </button>
              <button
                type="button"
                class="album-nav"
                :disabled="reducedMotion"
                :aria-label="reducedMotion ? '减少动效已启用，仅手动切换校园图' : undefined"
                :aria-pressed="!reducedMotion ? albumManualPaused : undefined"
                @click.stop="albumManualPaused = !albumManualPaused"
              >
                {{ reducedMotion ? '手动' : albumManualPaused ? '播放' : '暂停' }}
              </button>
              <span class="album-count"
                >校园图 {{ albumIndex + 1 }} / {{ albumImages.length }}</span
              >
              <button
                type="button"
                class="album-nav"
                aria-label="下一张校园图"
                @click.stop="stepAlbum(1)"
              >
                <ChevronRight :size="14" />
              </button>
              <button
                v-for="(img, i) in albumImages"
                :key="img"
                type="button"
                class="album-dot"
                :class="{ on: i === albumIndex }"
                :aria-current="i === albumIndex ? 'true' : undefined"
                :aria-label="`查看第 ${i + 1} 张校园图`"
                @click.stop="pickAlbum(i)"
              ></button>
            </div>
          </div>
        </div>
        <Teleport :to="bannerActions" :disabled="!banner || !bannerActions">
          <div class="hero-dream-actions" :class="{ 'campus-actions-primary': banner }">
            <button
              v-if="banner && !school && !choosing"
              type="button"
              class="campus-pick-link"
              ref="pickerTrigger"
              @click="openSchoolPicker"
            >
              选你的梦校
            </button>
            <button
              v-if="school && !choosing"
              type="button"
              aria-label="切换梦校"
              ref="pickerTrigger"
              @click="openSchoolPicker"
            >
              {{ compact && !banner ? '切换' : '切换梦校' }}
            </button>
            <form
              v-if="choosing"
              class="hero-dream-picker"
              @submit.prevent="selectDreamSchool()"
              @keydown.esc.prevent="cancelSchoolPicker"
            >
              <select
                ref="schoolPicker"
                v-model="candidateSchool"
                aria-label="选择梦校"
                :disabled="switching"
              >
                <option value="" disabled>选择梦校</option>
                <option v-for="option in schools" :key="option.key" :value="option.key">
                  {{ option.name }}
                </option>
              </select>
              <button
                type="submit"
                :disabled="switching || !candidateSchool || candidateSchool === dreamKey"
              >
                设为梦校
              </button>
              <button type="button" :disabled="switching" @click="cancelSchoolPicker">取消</button>
            </form>
            <button
              type="button"
              aria-label="新增梦校"
              @click="router.push({ path: '/schools/manage', query: { new: '1' } })"
            >
              {{ compact ? '+ 自定义' : '新增梦校' }}
            </button>
          </div>
        </Teleport>
      </div>
    </div>
    <div v-if="banner" ref="bannerActions" class="campus-actions-below"></div>
  </div>
</template>

<style scoped>
.hero {
  position: relative;
  min-height: 300px;
  color: #fff;
  overflow: hidden;
  /* 与蓝紫主题同源的深靛色，避免藏青割裂 */
  background: linear-gradient(160deg, #312e81, #1e1b4b);
  border-radius: 20px;
  box-shadow:
    0 10px 32px rgba(79, 70, 229, 0.09),
    0 2px 8px rgba(17, 24, 39, 0.03);
}
.hero-dream-actions {
  position: relative;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}
.hero-dream-picker {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  max-width: 100%;
}
.hero-dream-actions button,
.hero-dream-actions select {
  min-height: 36px;
  max-width: 100%;
  padding: 6px 12px;
  border: 1px solid rgba(255, 255, 255, 0.55);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.16);
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  color: #fff;
  font: inherit;
  font-size: 13px;
}
.hero-dream-actions button:hover {
  background: rgba(255, 255, 255, 0.28);
}
.hero-node-link {
  align-self: center;
  color: #f1edff;
  font-size: 12px;
}
.hero.hero-compact {
  min-height: 150px;
}
.hero-compact .hero-inner {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  grid-template-areas: 'school actions' 'countdown countdown' 'bullets bullets' 'album album';
  align-items: center;
  min-height: 150px;
  gap: 4px 8px;
  padding: 10px 12px;
}
.hero-compact.hero-choosing .hero-inner {
  grid-template-areas: 'school school' 'countdown countdown' 'bullets bullets' 'album album' 'actions actions';
}
.hero-compact :is(.hero-top, .hero-empty) {
  grid-area: school;
  min-width: 0;
}
.hero-compact .hero-countdown {
  grid-area: countdown;
  align-items: end;
  gap: 4px 12px;
  margin: 0;
}
.hero-compact .hero-bullets {
  grid-area: bullets;
  margin: 0;
}
.hero-compact .hero-foot {
  grid-area: album;
  margin: 0;
  min-width: 0;
}
.hero-compact .school-city {
  display: none;
}
.hero-compact .school-name {
  font-size: 14px;
}
.hero-compact .school-motto {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.hero-compact .hero-count-main strong {
  font-size: clamp(18px, 3vw, 25px);
}
.hero-compact .hero-count-next strong {
  font-size: 14px;
}
.hero-compact .hero-top .seal {
  width: 35px;
  height: 35px;
}
.hero-compact .hero-school-pills {
  padding: 0 2px 2px;
  gap: 5px;
}
.hero-compact .hero-school-pill {
  min-height: 27px;
  padding-top: 2px;
  padding-bottom: 2px;
}
.hero-compact .hero-pill-logo {
  width: 18px;
  height: 18px;
}
.hero-compact .hero-dream-actions {
  grid-area: actions;
  justify-content: flex-end;
  margin: 0;
  gap: 5px;
}
.hero-compact .hero-dream-actions button {
  min-height: 30px;
  padding: 3px 8px;
  font-size: 11px;
}
.hero-compact .hero-bullets :deep(.school-bullets) {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: center;
  margin: 0;
}
.hero-compact .hero-bullets :deep(.bullet-actions) {
  grid-column: 2;
  flex-wrap: nowrap;
}
.hero-compact .hero-bullets :deep(.bullet-window) {
  grid-column: 1;
  grid-row: 1;
}
.hero-compact .hero-bullets :deep(.bullet-actions button) {
  font-size: 11px;
  padding: 4px 6px;
}
.hero-compact .hero-veil {
  background: linear-gradient(
    180deg,
    rgba(15, 23, 42, 0.44),
    rgba(30, 27, 75, 0.56) 50%,
    rgba(15, 23, 42, 0.92)
  );
}
@media (max-width: 520px) {
  .hero-compact .hero-count-next {
    display: none;
  }
}
/* Hero 内倒计时（原型）：左下双倒计时，大字天数 */
.hero-countdown {
  display: flex;
  flex-wrap: wrap;
  gap: 8px 32px;
  margin-top: 18px;
}
.hero-count-main,
.hero-count-next {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.hero-count-main span,
.hero-count-next span {
  font-size: 12px;
  color: rgba(255, 255, 255, 0.78);
}
.hero-count-main strong {
  font-size: 30px;
  line-height: 1.15;
  font-weight: 800;
}
.hero-count-next strong {
  font-size: 18px;
  line-height: 1.3;
  font-weight: 700;
}
/* 12 校 pills 行（原型 hero 底部）：玻璃 pill，当前校高亮 */
.hero-foot {
  margin-top: auto;
}
.hero-school-pills {
  display: flex;
  gap: 8px;
  overflow-x: auto;
  padding: 12px 2px 4px;
  scrollbar-width: none;
}
.hero-school-pills::-webkit-scrollbar {
  display: none;
}
.hero-school-pill {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex-shrink: 0;
  min-height: 32px;
  padding: 4px 12px 4px 5px;
  border: 1px solid rgba(255, 255, 255, 0.5);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.16);
  color: #fff;
  backdrop-filter: blur(12px);
  -webkit-backdrop-filter: blur(12px);
  font: inherit;
  font-size: 12px;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
}
.hero-school-pill:hover {
  background: rgba(255, 255, 255, 0.28);
}
.hero-school-pill.on {
  background: #fff;
  color: var(--primary);
  border-color: #fff;
}
.hero-pill-logo {
  width: 22px;
  height: 22px;
  border-radius: 50%;
  object-fit: cover;
  background: #fff;
}
.hero-foot-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}
.hero-photos,
.hero-photo,
.hero-bg {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}
.hero-photo {
  opacity: 0;
  transform: scale(1.035);
  transition:
    opacity 420ms var(--ease-out),
    transform 480ms var(--ease-out);
}
.hero-photo.is-shown {
  opacity: 1;
  transform: scale(1);
}
.hero-photo.hero-photo-leave-to {
  opacity: 0;
}
.hero-bg {
  object-fit: cover;
}
.retry-photo {
  width: auto;
  min-height: 44px;
  padding-inline: 10px;
}
@media (prefers-reduced-motion: reduce) {
  .hero-photo {
    transition: none;
    transform: none;
  }
}
.hero-veil {
  position: absolute;
  inset: 0;
  /* 靛紫蒙层：把校园照片统一进主色系 */
  background: linear-gradient(
    180deg,
    rgba(49, 46, 129, 0.55) 0%,
    rgba(49, 46, 129, 0.3) 34%,
    rgba(30, 27, 75, 0.66) 78%,
    rgba(17, 20, 50, 0.94) 100%
  );
}
.hero-inner {
  position: relative;
  z-index: 2;
  padding: 16px;
  min-height: 300px;
  display: flex;
  flex-direction: column;
}

.hero-top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.seal {
  flex-shrink: 0;
  width: 50px;
  height: 50px;
  border-radius: 50%;
  object-fit: cover;
  background: #fff;
  border: 2px solid rgba(255, 255, 255, 0.75);
  box-shadow: 0 4px 12px rgba(0, 0, 0, 0.25);
}
.school-meta {
  flex: 1;
  min-width: 0;
}
.school-name {
  padding: 0;
  text-align: left;
  line-height: 24px;
  font-size: 16px;
  font-weight: 800;
  letter-spacing: 0;
}
.school-motto {
  font-size: 14px;
  color: rgba(255, 255, 255, 0.86);
  margin-top: 1px;
}
.school-city {
  display: flex;
  align-items: center;
  gap: 3px;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.72);
  margin-top: 2px;
}
.dream-tag {
  flex-shrink: 0;
  white-space: nowrap;
  min-height: 44px;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid rgba(255, 255, 255, 0.55);
  background: var(--sc);
  color: #fff;
  border-radius: 999px;
  padding: 8px 12px;
  font-size: 12px;
  font-weight: 600;
}
.pending-tag {
  flex-shrink: 0;
  white-space: nowrap;
  min-height: 44px;
  display: inline-flex;
  align-items: center;
  border: 1px dashed rgba(255, 255, 255, 0.55);
  background: rgba(30, 27, 75, 0.55);
  color: rgba(255, 255, 255, 0.85);
  border-radius: 999px;
  padding: 8px 10px;
  font-size: 12px;
}
.hero-empty {
  flex: 1;
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  text-align: center;
  gap: 8px;
  padding: 16px 0;
}
.hero-empty-title {
  font-size: 18px;
  font-weight: 800;
}
.hero-empty p {
  margin: 0;
  font-size: 14px;
  color: rgba(255, 255, 255, 0.8);
}
.hero-bullets {
  margin-top: 12px;
  min-width: 0;
}
.album-dots {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
  padding: 4px 2px 0;
}
.album-nav {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 24px;
  height: 24px;
  padding: 0;
  border: 1px solid rgba(255, 255, 255, 0.5);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.16);
  color: #fff;
  cursor: pointer;
}
.album-count {
  margin-right: 2px;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.7);
  letter-spacing: 0.3px;
}
.album-dot {
  width: 6px;
  height: 6px;
  padding: 0;
  border: none;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.42);
  cursor: pointer;
  transition:
    width 0.24s ease,
    background-color 0.24s ease;
}
.album-dot.on {
  width: 18px;
  background: #fff;
}

@media (max-height: 560px) and (min-width: 600px) {
  .hero,
  .hero-inner {
    min-height: 210px;
  }
  .hero-inner {
    padding: 12px 16px;
  }
  .hero-top .seal {
    width: 42px;
    height: 42px;
  }
  .album-dots {
    padding-bottom: 2px;
  }
}
</style>

<style scoped src="../assets/styles/home-campus-redesign.css"></style>

<style scoped>
.hero.hero-campus-banner {
  min-height: 0;
}
.hero-compact.hero-campus-banner .hero-inner {
  min-height: 185px;
  padding: 14px 18px;
  grid-template-areas: 'school actions' '. .' 'album album';
  grid-template-rows: auto minmax(12px, 1fr) auto;
  gap: 8px;
  align-items: start;
}
.hero-compact.hero-campus-banner.hero-choosing .hero-inner {
  grid-template-areas: 'school school' 'actions actions' 'album album';
  grid-template-rows: auto auto auto;
}
.hero-campus-banner .hero-empty {
  padding: 0;
  text-align: left;
}
.hero-campus-banner .hero-empty p {
  margin: 4px 0 8px;
}
.hero-campus-banner .hero-dream-actions {
  margin-top: 0;
}
.hero-campus-banner .album-dots {
  justify-content: flex-start;
  flex-wrap: wrap;
}
.hero-campus-banner .album-nav {
  min-width: 38px;
  min-height: 34px;
}
@media (max-width: 720px) {
  .hero-compact.hero-campus-banner .hero-inner {
    min-height: 145px;
    padding: 10px 12px;
  }
  .hero-campus-banner .album-dot {
    display: none;
  }
  .hero-campus-banner .hero-top .seal {
    width: 32px;
    height: 32px;
  }
}
</style>

<style scoped>
.campus-actions-below .campus-actions-primary {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 6px 14px;
  margin: 0;
  padding: 3px 6px 0;
}
.campus-actions-below .campus-actions-primary > button {
  padding: 0 4px;
  min-height: 32px;
  color: var(--primary, #4f46e5);
  border: 0;
  border-radius: 3px;
  background: none;
  backdrop-filter: none;
  text-decoration: underline;
  text-underline-offset: 3px;
}
.campus-actions-below .hero-dream-picker :is(button, select) {
  color: var(--ink);
  border-color: var(--line);
  background: var(--card);
}
</style>

<style scoped>
.campus-empty-note {
  position: absolute;
  inset: auto auto 25% 16px;
  z-index: 2;
  background: #18232f;
  color: #fff;
  border-radius: 8px;
  padding: 4px 10px;
}
.hero-compact.hero-campus-banner .hero-inner {
  min-height: clamp(168px, 20vw, 248px);
}
.campus-actions-below .campus-actions-primary > button,
.hero-campus-banner .album-nav {
  min-height: var(--study-hit, 44px);
  min-width: 44px;
}
.campus-presentation :is(button, select):focus-visible {
  outline: 3px solid var(--study-focus, #0f766e);
  outline-offset: 2px;
}
@media (prefers-reduced-motion: reduce) {
  .hero-photo,
  .hero-photos * {
    animation: none !important;
    transition: none !important;
  }
}
</style>
