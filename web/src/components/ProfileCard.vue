<script setup>
import { computed, ref, onMounted } from 'vue'
import { Camera, Pencil, Crown, Mail, School, GraduationCap } from 'lucide-vue-next'
import BlobImage from './BlobImage.vue'
import { useAuthStore } from '../stores/auth'
import { useAppStore } from '../stores/app'
import { useTimerStore } from '../stores/timer'
import { useSchoolsStore } from '../stores/schools'
import { SCHOOL_MAP } from '../data/schools'
import { attachmentApi } from '../api'
import { fmtMinutes } from '../utils/date'
import { useToast } from '../composables/useToast'
import { goalCompletionPercent, useDailyGoalMinutes } from '../composables/useStudyGoal'
defineProps({ showEdit: { type: Boolean, default: true } })
defineEmits(['edit'])
const auth = useAuthStore(),
  app = useAppStore(),
  timer = useTimerStore(),
  catalog = useSchoolsStore(),
  { toast } = useToast()
const fileInput = ref(null),
  uploading = ref(false)
const school = computed(() => {
  const key = auth.user?.target_school
  if (!key) return { name: '选择你的梦校', logo: '' }
  const saved = catalog.rows.find((row) => row.key === key)
  return {
    ...(SCHOOL_MAP[key] || {}),
    ...saved?.info,
    ...saved,
    name: saved?.name || SCHOOL_MAP[key]?.name || '梦校资料暂不可用',
    logo: saved?.logo_key || SCHOOL_MAP[key]?.logo || '',
  }
})
const goalMinutes = useDailyGoalMinutes()
const todayMinutes = computed(() => Math.max(0, Math.round(timer.todayMin || 0)))
const goalPercent = computed(() => goalCompletionPercent(timer.todayMin, goalMinutes.value))
const goalFill = computed(() => Math.min(100, Math.max(0, goalPercent.value)))
const goalText = computed(() => [todayMinutes.value, goalMinutes.value].map(duration).join(' / '))
function duration(min) {
  const total = Math.max(0, Math.round(min || 0)),
    h = Math.floor(total / 60),
    m = total % 60
  return h ? `${h}h${m ? ` ${m}m` : ''}` : `${m}m`
}
const totalText = computed(() => duration(timer.totalMin))
const streakText = computed(() => `${timer.streak || 0} 天`)
const countText = computed(() => `${timer.totalCount || 0} 颗`)
async function upload(event) {
  const file = event.target.files?.[0],
    owner = auth.user?.id
  if (!file || uploading.value) return
  uploading.value = true
  try {
    const result = await attachmentApi.uploadAvatar(file)
    if (auth.user?.id !== owner) return
    auth.updateAvatar(result.key)
    await auth.fetchMe()
    toast('头像已更新')
  } catch (error) {
    toast(error.message || '头像上传失败，请重试')
  } finally {
    uploading.value = false
    if (fileInput.value) fileInput.value.value = ''
  }
}
onMounted(() => {
  catalog.load().catch(() => {})
  timer.load?.().catch(() => {})
})
</script>
<template>
  <section
    class="profile-card"
    :class="{ 'with-wall': !!$slots.achievements }"
    aria-label="个人名片"
  >
    <div class="profile-orb orb-a" aria-hidden="true"></div>
    <div class="profile-orb orb-b" aria-hidden="true"></div>
    <div class="profile-cover">
      <div class="profile-top">
        <button
          class="avatar-button"
          :disabled="uploading"
          aria-label="上传新头像"
          @click="fileInput?.click()"
        >
          <BlobImage
            class="profile-avatar"
            :src="auth.user?.avatar_key || ''"
            :fallback="school.logo"
            :alt="auth.user?.nickname || '我的头像'"
          />
          <span class="camera"><Camera :size="14" /></span>
        </button>
        <div class="profile-meta">
          <div class="name-row">
            <strong>{{ auth.user?.nickname || app.nickname }}</strong>
            <span v-if="auth.isVip" class="vip"><Crown :size="11" />VIP</span>
          </div>
          <p class="email-line">
            <Mail :size="13" /><span>{{ auth.user?.email }}</span>
          </p>
        </div>
        <button
          v-if="showEdit"
          class="profile-edit"
          aria-label="编辑昵称、签名与形象"
          @click="$emit('edit')"
        >
          <Pencil :size="17" />
        </button>
      </div>

      <slot name="achievements" />
    </div>
    <p class="signature">
      {{
        uploading
          ? '头像上传中…'
          : auth.user?.signature || '点此写下你的签名，让每一次专注都有迹可循。'
      }}
    </p>

    <router-link class="school-chip" to="/dream-wall">
      <School :size="14" />
      <span>{{ school.name }}</span>
      <small v-if="school.city">{{ school.city }}</small>
    </router-link>

    <div class="today-goal">
      <div class="goal-head">
        <span><GraduationCap :size="13" />今日专注</span>
        <strong>{{ goalPercent === null ? duration(todayMinutes) : goalText }}</strong>
      </div>
      <div
        v-if="goalPercent !== null"
        class="goal-track"
        role="progressbar"
        aria-label="今日专注目标完成进度"
        aria-valuemin="0"
        aria-valuemax="100"
        :aria-valuenow="goalFill"
        :aria-valuetext="goalPercent > 100 ? `${goalPercent}%` : undefined"
      >
        <span :style="{ width: `${goalFill}%` }"></span>
      </div>
      <small v-if="goalPercent !== null"
        >{{ goalPercent }}% · 目标 {{ fmtMinutes(goalMinutes) }}</small
      >
      <small v-else>{{ goalMinutes === 0 ? '休息日' : '目标待设置' }}</small>
    </div>

    <div class="profile-stats">
      <div>
        <strong>{{ totalText }}</strong><span>累计专注</span>
      </div>
      <div>
        <strong>{{ streakText }}</strong><span>连续天数</span>
      </div>
      <div>
        <strong>{{ countText }}</strong><span>完成番茄</span>
      </div>
    </div>
    <input ref="fileInput" type="file" accept="image/*" hidden @change="upload" />
  </section>
</template>
<style scoped>
.profile-card {
  position: relative;
  isolation: isolate;
  overflow: hidden;
  color: #fff;
  width: 100%;
  max-width: 560px;
  background: linear-gradient(148deg, #4f46e5 0%, #3730a3 46%, #25205f 100%);
  border: 1px solid rgba(255, 255, 255, 0.32);
  border-radius: 24px;
  padding: 22px;
  box-shadow:
    0 18px 40px rgba(49, 46, 129, 0.22),
    inset 0 1px 0 rgba(255, 255, 255, 0.3);
}
.profile-orb {
  position: absolute;
  z-index: -1;
  border-radius: 50%;
  filter: blur(2px);
  pointer-events: none;
}
.orb-a {
  width: 180px;
  height: 180px;
  right: -64px;
  top: -70px;
  background: radial-gradient(circle, rgba(196, 181, 253, 0.5), rgba(196, 181, 253, 0) 70%);
}
.orb-b {
  width: 140px;
  height: 140px;
  left: -60px;
  bottom: -70px;
  background: radial-gradient(circle, rgba(129, 140, 248, 0.3), rgba(129, 140, 248, 0) 70%);
}
.profile-top {
  display: flex;
  align-items: center;
  gap: 14px;
  position: relative;
}
.avatar-button {
  position: relative;
  flex-shrink: 0;
  background: transparent;
  border: 0;
  padding: 0;
  cursor: pointer;
}
.profile-avatar {
  display: block;
  width: 72px;
  height: 72px;
  border-radius: 22px;
  object-fit: cover;
  background: rgba(255, 255, 255, 0.8);
  border: 2px solid rgba(255, 255, 255, 0.72);
  box-shadow: 0 8px 20px rgba(15, 23, 42, 0.2);
}
.camera {
  position: absolute;
  right: -5px;
  bottom: -4px;
  width: 25px;
  height: 25px;
  border: 2px solid #4338ca;
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: #fff;
  color: #4338ca;
}
.profile-meta {
  min-width: 0;
  flex: 1;
}
.name-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}
.name-row strong {
  font-size: 20px;
  line-height: 28px;
  overflow-wrap: anywhere;
  letter-spacing: 0.2px;
}
.vip {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  border-radius: 999px;
  background: linear-gradient(135deg, #fde68a, #fbbf24);
  color: #713f12;
  font-size: 11px;
  font-weight: 800;
  padding: 3px 7px;
  white-space: nowrap;
}
.email-line {
  display: flex;
  align-items: center;
  gap: 5px;
  margin: 5px 0 0;
  color: rgba(255, 255, 255, 0.7);
  font-size: 12px;
  min-width: 0;
}
.email-line svg {
  flex-shrink: 0;
}
.email-line span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.profile-edit {
  position: absolute;
  right: 0;
  top: 0;
  width: 32px;
  height: 32px;
  display: grid;
  place-items: center;
  border: 1px solid rgba(255, 255, 255, 0.22);
  border-radius: 50%;
  background: rgba(255, 255, 255, 0.1);
  color: #fff;
  cursor: pointer;
  transition: background 0.2s;
}
.signature {
  margin: 14px 0 0;
  font-size: 13px;
  line-height: 20px;
  color: rgba(255, 255, 255, 0.78);
  min-height: 20px;
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}
.school-chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  max-width: 100%;
  margin-top: 13px;
  padding: 7px 11px;
  border-radius: 999px;
  border: 1px solid rgba(255, 255, 255, 0.22);
  background: rgba(255, 255, 255, 0.1);
  color: #fff;
  text-decoration: none;
  font-size: 12px;
  backdrop-filter: blur(10px);
}
.school-chip span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.school-chip small {
  color: rgba(255, 255, 255, 0.55);
  white-space: nowrap;
}
.today-goal {
  margin-top: 18px;
  padding: 13px 14px;
  border: 1px solid rgba(255, 255, 255, 0.14);
  border-radius: 16px;
  background: rgba(15, 23, 42, 0.16);
}
.goal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 12px;
  color: rgba(255, 255, 255, 0.7);
}
.goal-head span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.goal-head strong {
  color: #fff;
  font-size: 12px;
  white-space: nowrap;
}
.goal-track {
  height: 5px;
  margin: 9px 0 6px;
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.16);
  overflow: hidden;
}
.goal-track span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: linear-gradient(90deg, #c4b5fd, #fff);
  transition: width 0.3s;
}
.today-goal small {
  font-size: 11px;
  color: rgba(255, 255, 255, 0.55);
}
.profile-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  margin-top: 18px;
  padding-top: 16px;
  border-top: 1px solid rgba(255, 255, 255, 0.16);
  text-align: center;
}
.profile-stats > div + div {
  border-left: 1px solid rgba(255, 255, 255, 0.1);
}
.profile-stats strong {
  display: block;
  font-size: 18px;
  line-height: 24px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
  letter-spacing: -0.2px;
}
.profile-stats span {
  display: block;
  margin-top: 3px;
  font-size: 11px;
  color: rgba(255, 255, 255, 0.6);
  white-space: nowrap;
}
@media (max-width: 600px) {
  .profile-card {
    padding: 17px;
    border-radius: 22px;
  }
  .profile-avatar {
    width: 62px;
    height: 62px;
    border-radius: 19px;
  }
  .name-row strong {
    font-size: 18px;
    line-height: 24px;
  }
  .profile-stats strong {
    font-size: 16px;
  }
  .signature {
    font-size: 12px;
    margin-top: 11px;
  }
  .today-goal {
    margin-top: 14px;
    padding: 11px 12px;
  }
  .school-chip {
    margin-top: 10px;
  }
}
/* 个人中心的收藏墙与头像共用一张封面。设置页继续使用原名片。 */
.profile-card.with-wall {
  --gutter: 16px;
  padding: 0 var(--gutter) var(--gutter);
  border-color: var(--line);
  background: var(--card);
  color: var(--ink);
  box-shadow: var(--shadow);
}
.with-wall .profile-orb {
  display: none;
}
.with-wall .profile-cover {
  margin: 0 calc(-1 * var(--gutter));
  background:
    radial-gradient(ellipse 80% 64% at 0% 0%, #dcf3d4, transparent 90%),
    radial-gradient(ellipse 85% 70% at 100% 0%, #ffcddd, transparent 86%),
    linear-gradient(160deg, #ffebd3, #f4eff9 52%, #edecf6);
  color: #1e1b29;
}
.with-wall .profile-top {
  position: relative;
  padding: var(--gutter) var(--gutter) 0;
  gap: 11px;
}
.with-wall .profile-avatar {
  width: 46px;
  height: 46px;
  border-radius: 50%;
}
.with-wall .camera {
  width: 21px;
  height: 21px;
  border-color: #fff;
}
.with-wall .email-line {
  margin-top: 1px;
  color: #605661;
}
.with-wall .signature,
.with-wall .school-chip small,
.with-wall .goal-head,
.with-wall .today-goal small,
.with-wall .profile-stats span {
  color: var(--sub);
}
.with-wall .school-chip,
.with-wall .today-goal {
  color: var(--primary);
  background: color-mix(in srgb, var(--primary) 6%, transparent);
  border-color: transparent;
}
.with-wall .goal-head strong {
  color: var(--ink);
}
.with-wall .goal-track {
  background: var(--line);
}
.with-wall .goal-track span {
  background: var(--primary-grad);
}
.with-wall .profile-stats,
.with-wall .profile-stats > div + div {
  border-color: var(--line);
}
</style>
