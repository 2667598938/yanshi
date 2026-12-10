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
  const key = auth.user?.target_school || app.dreamSchool
  const saved = catalog.rows.find((row) => row.key === key)
  return {
    ...(SCHOOL_MAP[key] || {}),
    ...saved?.info,
    ...saved,
    logo: saved?.logo_key || SCHOOL_MAP[key]?.logo || '',
  }
})
const goalMinutes = useDailyGoalMinutes()
const todayMinutes = computed(() => Math.max(0, Math.round(timer.todayMin || 0)))
const goalPercent = computed(() => goalCompletionPercent(timer.todayMin, goalMinutes.value))
const goalFill = computed(() => Math.min(100, Math.max(0, goalPercent.value)))
const goalText = computed(() => {
  const h = goalMinutes.value / 60
  return `${(todayMinutes.value / 60).toFixed(todayMinutes.value % 60 ? 1 : 0)}h / ${Number.isInteger(h) ? h : h.toFixed(1)}h`
})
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
  <section class="ub-card ub-card--lg profile-card" aria-label="个人名片">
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
          <span v-if="auth.isVip" class="ub-tag ub-tag--warning vip"><Crown :size="11" />VIP</span>
        </div>
        <p class="email-line">
          <Mail :size="13" /><span>{{ auth.user?.email }}</span>
        </p>
      </div>
      <button
        v-if="showEdit"
        class="ub-icon-btn profile-edit"
        aria-label="编辑昵称、签名与形象"
        @click="$emit('edit')"
      >
        <Pencil :size="17" />
      </button>
    </div>

    <p class="signature">
      {{
        uploading
          ? '头像上传中…'
          : auth.user?.signature || '点此写下你的签名，让每一次专注都有迹可循。'
      }}
    </p>

    <router-link class="ub-pill school-chip" to="/dream-wall">
      <School :size="14" />
      <span>{{ school.name || '选择你的梦校' }}</span>
      <small v-if="school.city">{{ school.city }}</small>
    </router-link>

    <div class="today-goal">
      <div class="goal-head">
        <span><GraduationCap :size="13" />今日专注</span>
        <strong>{{ goalPercent === null ? duration(todayMinutes) : goalText }}</strong>
      </div>
      <div
        v-if="goalPercent !== null"
        class="ub-progress goal-track"
        role="progressbar"
        aria-label="今日专注目标完成进度"
        aria-valuemin="0"
        aria-valuemax="100"
        :aria-valuenow="goalFill"
        :aria-valuetext="goalPercent > 100 ? `${goalPercent}%` : undefined"
      >
        <span class="ub-progress__bar" :style="{ width: `${goalFill}%` }"></span>
      </div>
      <small v-if="goalPercent !== null"
        >{{ goalPercent }}% · 目标 {{ goalMinutes / 60 }} 小时</small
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
/* Unbound C 组：个人名片（仅 Me/Settings 使用） */
.profile-card {
  position: relative;
  width: 100%;
  max-width: 560px;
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
  border-radius: 22px;
}
.profile-avatar {
  display: block;
  width: 72px;
  height: 72px;
  border-radius: 22px;
  object-fit: cover;
  background: var(--ub-surface-soft);
  border: 1px solid var(--ub-hairline);
}
.camera {
  position: absolute;
  right: -5px;
  bottom: -4px;
  width: 25px;
  height: 25px;
  border: 1px solid var(--ub-hairline);
  border-radius: 50%;
  display: grid;
  place-items: center;
  background: var(--ub-surface);
  color: var(--ub-link);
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
  font-weight: 650;
  letter-spacing: -0.02em;
  color: var(--ub-ink);
  overflow-wrap: anywhere;
}
.email-line {
  display: flex;
  align-items: center;
  gap: 5px;
  margin: 5px 0 0;
  color: var(--ub-faint);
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
}
.signature {
  margin: 14px 0 0;
  font-size: 14px;
  line-height: 1.6;
  color: var(--ub-sub);
  min-height: 20px;
  overflow: hidden;
  text-overflow: ellipsis;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
}
.school-chip {
  max-width: 100%;
  margin-top: 13px;
  text-decoration: none;
}
.school-chip span {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.school-chip small {
  color: var(--ub-faint);
  white-space: nowrap;
}
.today-goal {
  margin-top: 18px;
  padding: 14px;
  border: 1px solid var(--ub-hairline);
  border-radius: 16px;
  background: var(--ub-canvas);
}
.goal-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 13px;
  color: var(--ub-sub);
}
.goal-head span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.goal-head strong {
  color: var(--ub-ink);
  font-size: 13px;
  font-weight: 650;
  white-space: nowrap;
  font-variant-numeric: tabular-nums;
}
.goal-track {
  margin: 9px 0 6px;
}
.today-goal small {
  font-size: 12px;
  color: var(--ub-faint);
  font-variant-numeric: tabular-nums;
}
.profile-stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  margin-top: 18px;
  padding-top: 16px;
  border-top: 1px solid var(--ub-hairline);
  text-align: center;
}
.profile-stats > div + div {
  border-left: 1px solid var(--ub-hairline);
}
.profile-stats strong {
  display: block;
  font-size: 18px;
  line-height: 24px;
  font-weight: 650;
  color: var(--ub-ink);
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
  letter-spacing: -0.02em;
}
.profile-stats span {
  display: block;
  margin-top: 3px;
  font-size: 12px;
  color: var(--ub-faint);
  white-space: nowrap;
}
.profile-card :is(button, a):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
@media (max-width: 600px) {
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
    font-size: 13px;
    margin-top: 11px;
  }
  .today-goal {
    margin-top: 14px;
    padding: 12px;
  }
  .school-chip {
    margin-top: 10px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .profile-card :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}
</style>
