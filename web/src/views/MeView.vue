<script setup>
import CampaignStrip from '../components/CampaignStrip.vue'
import { computed, onMounted } from 'vue'
import OperationContacts from '../components/OperationContacts.vue'
import { useRouter } from 'vue-router'
import ProfileCard from '../components/ProfileCard.vue'
import AchievementWall from '../components/achievements/AchievementWall.vue'
import { useAuthStore } from '../stores/auth'
import { useTimerStore } from '../stores/timer'
import { useNotificationsStore } from '../stores/notifications'
import {
  Bell,
  ChevronRight,
  SlidersHorizontal,
  BookOpen,
  UserRound,
  Users,
  Database,
  School,
  ArrowUpRight,
  Pencil,
  Clock3,
  Flame,
  CheckCircle2,
  Target,
  Star,
  GraduationCap,
  Gift,
} from 'lucide-vue-next'

const auth = useAuthStore()
const timer = useTimerStore()
const notifications = useNotificationsStore()
const router = useRouter()

const editProfile = () => router.push({ path: '/me/account', query: { edit: 'profile' } })

const week = computed(() => (timer.last30 || []).slice(-7))
const weekLabels = ['日', '一', '二', '三', '四', '五', '六']
const weekDays = computed(() =>
  week.value.map((row) => {
    const date = new Date(`${row.date}T00:00:00`)
    return {
      ...row,
      label: Number.isNaN(date.getTime()) ? row.date.slice(-2) : `周${weekLabels[date.getDay()]}`,
      min: Math.round(row.min || 0),
    }
  }),
)
const weekTotal = computed(() => weekDays.value.reduce((sum, day) => sum + day.min, 0))
const weekHours = computed(() => (weekTotal.value / 60).toFixed(weekTotal.value % 60 ? 1 : 0))
const weekMax = computed(() => Math.max(60, ...weekDays.value.map((day) => day.min)))
function barHeight(min) {
  if (!min) return '4px'
  return `${Math.max(10, Math.round((min / weekMax.value) * 82))}px`
}
const bestDay = computed(() => Math.max(0, ...weekDays.value.map((day) => day.min)))
const todayMin = computed(() => Math.round(timer.todayMin || 0))
const unread = computed(() => notifications.unread || 0)

const quickGroups = [
  {
    title: '学习与内容',
    caption: '把专注、目标和资料放在顺手的位置',
    items: [
      {
        to: '/me/learning',
        name: '学习设置',
        desc: '专注 · 通知 · 科目',
        icon: SlidersHorizontal,
        tone: 'indigo',
      },
      {
        to: '/me/content',
        name: '学习内容',
        desc: '梦校 · 收藏 · 记录',
        icon: BookOpen,
        tone: 'violet',
      },
      {
        to: '/dream-wall',
        name: '我的梦校',
        desc: '查看全部院校与校园相册',
        icon: School,
        tone: 'amber',
      },
    ],
  },
  {
    title: '账号与系统',
    caption: '资料、共享与本地数据管理',
    items: [
      {
        to: '/me/account',
        name: '账号与会员',
        desc: '账号安全 · 登录 · VIP · AI 设置',
        icon: UserRound,
        tone: 'blue',
      },
      {
        to: '/activities',
        name: '活动中心',
        desc: '福利 · 优惠券 · 参与记录',
        icon: Gift,
        tone: 'amber',
      },
      { to: '/me/group', name: '一起学', desc: '房间 · 共享 · 隐私', icon: Users, tone: 'green' },
      { to: '/support', name: '联系客服', desc: '问题反馈 · 工单进度', icon: Bell, tone: 'amber' },
      {
        to: '/me/data',
        name: '数据与关于',
        desc: '同步 · 备份 · 退出',
        icon: Database,
        tone: 'slate',
      },
    ],
  },
  {
    title: '出分之后',
    caption: '星光兑换与复试调剂',
    items: [
      { to: '/rewards', name: '星光奖励商店', desc: '用星光兑换奖励', icon: Star, tone: 'amber' },
      {
        to: '/admission',
        name: '复试与调剂工作台',
        desc: '加权换算 · 志愿锁定',
        icon: GraduationCap,
        tone: 'indigo',
      },
    ],
  },
]

onMounted(() => timer.load?.().catch(() => {}))
</script>

<template>
  <div class="page me-page">
    <header class="me-header">
      <div class="me-heading">
        <p class="eyebrow"><span></span>个人空间</p>
        <h1>我的</h1>
        <router-link to="/spaces" class="btn btn-outline btn-sm">选择学习空间</router-link>
        <p class="me-sub">账号、梦校、VIP 与系统设置</p>
      </div>
      <div class="me-actions">
        <router-link class="round-action" to="/messages" aria-label="消息中心">
          <Bell :size="18" />
          <i v-if="unread">{{ unread > 9 ? '9+' : unread }}</i>
        </router-link>
        <button class="btn btn-outline edit-btn" @click="editProfile">
          <Pencil :size="15" />编辑资料
        </button>
      </div>
    </header>
    <CampaignStrip placement="me" />

    <div class="me-grid">
      <aside class="me-aside">
        <ProfileCard :show-edit="false" @edit="editProfile">
          <template #achievements>
            <AchievementWall :key="auth.user?.id" />
          </template>
        </ProfileCard>
      </aside>

      <section class="me-main" aria-label="学习概览与设置">
        <article class="card rhythm-card">
          <div class="rhythm-head">
            <div>
              <p class="card-kicker">WEEKLY RHYTHM</p>
              <h2>本周专注</h2>
            </div>
            <div class="rhythm-total">
              <strong>{{ weekHours }}</strong><span>小时</span>
            </div>
          </div>

          <div class="rhythm-bars" role="img" :aria-label="`最近七天专注 ${weekTotal} 分钟`">
            <div
              v-for="day in weekDays"
              :key="day.date"
              class="bar-day"
              :class="{ today: day.date === timer.last30?.[timer.last30.length - 1]?.date }"
            >
              <span class="bar-value">{{ day.min ? `${day.min}m` : '' }}</span>
              <div class="bar-track"><span :style="{ height: barHeight(day.min) }"></span></div>
              <em>{{ day.label }}</em>
            </div>
          </div>

          <div class="rhythm-foot">
            <div class="mini-metric">
              <span><Clock3 :size="13" />今日</span
              ><strong>{{ todayMin }}<small>分钟</small></strong>
            </div>
            <div class="mini-metric">
              <span><Flame :size="13" />最佳一天</span
              ><strong>{{ bestDay }}<small>分钟</small></strong>
            </div>
            <div class="mini-metric">
              <span><CheckCircle2 :size="13" />今日番茄</span
              ><strong>{{ timer.todayCount }}<small>颗</small></strong>
            </div>
            <router-link class="rhythm-link" to="/stats"
              >完整统计<ArrowUpRight :size="14"
            /></router-link>
          </div>
        </article>

        <section v-for="group in quickGroups" :key="group.title" class="quick-section">
          <div class="quick-head">
            <div>
              <h2>{{ group.title }}</h2>
              <p>{{ group.caption }}</p>
            </div>
            <span class="quick-count">{{ group.items.length }} 个入口</span>
          </div>
          <nav class="quick-grid" :aria-label="group.title">
            <router-link
              v-for="item in group.items"
              :key="item.to"
              :to="item.to"
              class="quick-card card"
            >
              <span class="quick-icon" :class="`tone-${item.tone}`"
                ><component :is="item.icon" :size="18"
              /></span>
              <span class="quick-copy"
                ><strong>{{ item.name }}</strong
                ><small>{{ item.desc }}</small></span
              >
              <ChevronRight :size="16" class="quick-arrow" />
            </router-link>
          </nav>
        </section>

        <OperationContacts placement="me" title="官方联系方式" compact />

        <div class="me-note"><Target :size="14" />学习数据优先保存在本机，联网后自动同步。</div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.me-page {
  max-width: 1320px;
  margin: 0 auto;
  padding-bottom: calc(var(--tabbar-h) + 42px + env(safe-area-inset-bottom));
}
.me-header {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 20px;
  margin: 2px 0 22px;
}
.eyebrow {
  display: flex;
  align-items: center;
  gap: 7px;
  margin: 0 0 6px;
  color: var(--faint);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.14em;
  text-transform: uppercase;
}
.eyebrow span {
  width: 18px;
  height: 2px;
  border-radius: 2px;
  background: var(--primary);
}
.me-heading h1 {
  display: inline-block;
  vertical-align: middle;
  margin: 0 12px 0 0;
  font-size: 28px;
  line-height: 36px;
  letter-spacing: -0.4px;
}
.me-heading .btn {
  vertical-align: middle;
  text-decoration: none;
}
.me-sub {
  margin: 5px 0 0;
  color: var(--sub);
  font-size: 13px;
}
.me-actions {
  display: flex;
  align-items: center;
  gap: 9px;
  flex-shrink: 0;
}
.round-action {
  position: relative;
  width: 44px;
  height: 44px;
  display: grid;
  place-items: center;
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 13px;
  background: var(--glass);
  backdrop-filter: blur(16px);
  color: var(--sub);
  text-decoration: none;
  box-shadow: var(--shadow-soft);
}
.round-action i {
  position: absolute;
  top: -4px;
  right: -4px;
  min-width: 17px;
  height: 17px;
  padding: 0 4px;
  border-radius: 999px;
  background: var(--tomato);
  color: #fff;
  font-size: 10px;
  font-style: normal;
  line-height: 17px;
  text-align: center;
}
.edit-btn {
  height: 44px;
  background: rgba(255, 255, 255, 0.72);
  backdrop-filter: blur(12px);
}
.me-grid {
  display: grid;
  grid-template-columns: minmax(300px, 360px) minmax(0, 1fr);
  gap: 24px;
  align-items: start;
}
.me-aside {
  min-width: 0;
  position: sticky;
  top: calc(var(--notice-h, 0px) + 24px);
}
@media (max-height: 740px) {
  .me-aside {
    position: static;
  }
}
.me-main {
  min-width: 0;
  display: grid;
  gap: 22px;
}
.me-main :where(.card) {
  margin-top: 0;
}
.rhythm-card {
  padding: 20px 22px;
  background: rgba(255, 255, 255, 0.72);
  border: 1px solid rgba(255, 255, 255, 0.9);
  border-radius: 22px;
  backdrop-filter: blur(16px) saturate(140%);
  box-shadow:
    0 10px 28px rgba(49, 46, 129, 0.07),
    inset 0 1px 0 rgba(255, 255, 255, 0.9);
}
.rhythm-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
}
.card-kicker {
  margin: 0 0 4px;
  color: var(--faint);
  font-size: 10px;
  font-weight: 700;
  letter-spacing: 0.16em;
}
.rhythm-head h2 {
  margin: 0;
  font-size: 19px;
  line-height: 26px;
  letter-spacing: -0.2px;
}
.rhythm-total {
  display: flex;
  align-items: baseline;
  gap: 4px;
  color: var(--primary);
}
.rhythm-total strong {
  font-size: 30px;
  line-height: 32px;
  font-variant-numeric: tabular-nums;
}
.rhythm-total span {
  font-size: 12px;
  color: var(--sub);
}
.rhythm-bars {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: 10px;
  align-items: end;
  height: 134px;
  margin: 18px 0 4px;
  padding: 0 3px;
}
.bar-day {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: flex-end;
  gap: 6px;
  min-width: 0;
  height: 100%;
}
.bar-value {
  height: 14px;
  color: var(--faint);
  font-size: 10px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.bar-track {
  display: flex;
  align-items: flex-end;
  width: 100%;
  height: 88px;
  border-radius: 8px;
  background: rgba(79, 70, 229, 0.055);
  overflow: hidden;
}
.bar-track span {
  width: 100%;
  border-radius: 8px 8px 6px 6px;
  background: linear-gradient(180deg, #818cf8, #4f46e5);
  box-shadow: 0 5px 12px rgba(79, 70, 229, 0.16);
  transition: height 0.3s;
}
.bar-day.today .bar-track span {
  background: linear-gradient(180deg, #c4b5fd, #6366f1);
}
.bar-day em {
  font-style: normal;
  color: var(--faint);
  font-size: 10px;
  white-space: nowrap;
}
.bar-day.today em {
  color: var(--primary);
  font-weight: 700;
}
.rhythm-foot {
  display: flex;
  align-items: center;
  gap: 22px;
  margin-top: 8px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
  flex-wrap: wrap;
}
.mini-metric {
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.mini-metric span {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--faint);
  font-size: 11px;
}
.mini-metric span svg {
  color: var(--primary);
}
.mini-metric strong {
  font-size: 17px;
  line-height: 22px;
  font-variant-numeric: tabular-nums;
}
.mini-metric small {
  font-size: 10px;
  color: var(--faint);
  font-weight: 400;
  margin-left: 2px;
}
.rhythm-link {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  margin-left: auto;
  color: var(--primary);
  font-size: 12px;
  font-weight: 700;
  text-decoration: none;
}
.quick-section {
  display: grid;
  gap: 10px;
}
.quick-head {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
  padding: 0 2px;
}
.quick-head h2 {
  margin: 0;
  font-size: 17px;
  line-height: 24px;
}
.quick-head p {
  margin: 3px 0 0;
  color: var(--faint);
  font-size: 12px;
}
.quick-count {
  color: var(--faint);
  font-size: 11px;
  white-space: nowrap;
}
.quick-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
}
.quick-card {
  display: flex;
  align-items: center;
  gap: 11px;
  min-height: 86px;
  padding: 14px;
  border-radius: 16px;
  text-decoration: none;
  color: var(--ink);
  background: rgba(255, 255, 255, 0.65);
  border: 1px solid rgba(255, 255, 255, 0.9);
  box-shadow: var(--shadow-soft);
  backdrop-filter: blur(12px);
  transition:
    transform 0.2s,
    box-shadow 0.2s,
    background 0.2s;
}
.quick-card:hover {
  transform: translateY(-2px);
  background: rgba(255, 255, 255, 0.82);
  box-shadow: 0 10px 24px rgba(49, 46, 129, 0.1);
}
.quick-icon {
  display: grid;
  place-items: center;
  flex-shrink: 0;
  width: 38px;
  height: 38px;
  border-radius: 12px;
}
.tone-indigo {
  color: #4f46e5;
  background: #eef0ff;
}
.tone-violet {
  color: #7c3aed;
  background: #f3edff;
}
.tone-amber {
  color: #b45309;
  background: #fff5df;
}
.tone-blue {
  color: #2563eb;
  background: #edf5ff;
}
.tone-green {
  color: #0f766e;
  background: #e9f9f5;
}
.tone-slate {
  color: #475569;
  background: #f1f4f8;
}
.quick-copy {
  min-width: 0;
  flex: 1;
}
.quick-copy strong {
  display: block;
  font-size: 14px;
  line-height: 20px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.quick-copy small {
  display: block;
  margin-top: 2px;
  color: var(--faint);
  font-size: 11px;
  line-height: 16px;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}
.quick-arrow {
  flex-shrink: 0;
  color: #c7cbd8;
}
.me-note {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--faint);
  font-size: 11px;
  padding: 0 2px 4px;
}
.me-note svg {
  color: var(--primary);
}
@media (max-width: 1199px) {
  .me-grid {
    grid-template-columns: minmax(280px, 320px) minmax(0, 1fr);
    gap: 18px;
  }
  .quick-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .quick-card:last-child:nth-child(odd) {
    grid-column: 1 / -1;
  }
  .rhythm-foot {
    gap: 16px;
  }
}
@media (max-width: 959px) {
  .me-page {
    max-width: 840px;
  }
  .me-grid {
    grid-template-columns: minmax(0, 1fr);
    gap: 18px;
  }
  .me-aside {
    position: static;
    max-width: 560px;
    width: 100%;
  }
  .me-main {
    gap: 18px;
    display: flex;
    flex-direction: column;
  }
  .rhythm-card {
    order: 0;
  }
  .quick-section {
    order: 1;
  }
  .me-note {
    order: 2;
  }
  .quick-grid {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
  .quick-card:last-child:nth-child(odd) {
    grid-column: auto;
  }
  .rhythm-card {
    padding: 18px;
  }
  .me-header {
    margin-bottom: 16px;
  }
  .me-aside :deep(.today-goal),
  .me-aside :deep(.profile-stats) {
    display: none;
  }
}
@media (max-width: 600px) {
  .me-page {
    padding-left: 16px;
    padding-right: 16px;
    padding-bottom: calc(var(--tabbar-h) + 44px + env(safe-area-inset-bottom));
  }
  .me-header {
    align-items: center;
    margin-bottom: 10px;
    gap: 6px;
  }
  .me-heading h1 {
    font-size: 22px;
    line-height: 30px;
    margin-right: 8px;
  }
  .eyebrow {
    display: none;
  }
  .me-heading .btn {
    padding-inline: 0;
    border: none;
    background: none;
    box-shadow: none;
    font-size: 12px;
  }
  .me-sub {
    display: none;
  }
  .edit-btn {
    padding: 0 12px;
    font-size: 12px;
  }
  .edit-btn svg {
    display: none;
  }
  .me-grid {
    gap: 14px;
  }
  .me-main {
    gap: 16px;
  }
  .rhythm-card {
    padding: 16px;
    border-radius: 20px;
  }
  .rhythm-head h2 {
    font-size: 17px;
  }
  .rhythm-total strong {
    font-size: 26px;
  }
  .rhythm-bars {
    height: 120px;
    gap: 6px;
    margin-top: 12px;
  }
  .bar-track {
    height: 76px;
  }
  .bar-value {
    font-size: 9px;
  }
  .bar-day em {
    font-size: 9px;
  }
  .rhythm-foot {
    gap: 10px 16px;
  }
  .mini-metric strong {
    font-size: 15px;
  }
  .rhythm-link {
    margin-left: 0;
    width: 100%;
    justify-content: flex-end;
  }
  .quick-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 9px;
  }
  .quick-card:last-child:nth-child(odd) {
    grid-column: 1 / -1;
  }
  .quick-card {
    min-height: 74px;
    padding: 11px;
    gap: 9px;
    border-radius: 14px;
  }
  .quick-icon {
    width: 34px;
    height: 34px;
    border-radius: 10px;
  }
  .quick-copy strong {
    font-size: 13px;
  }
  .quick-copy small {
    font-size: 10px;
  }
  .quick-arrow {
    display: none;
  }
  .quick-head p {
    display: none;
  }
  .quick-head h2 {
    font-size: 15px;
  }
  .quick-count {
    font-size: 10px;
  }
  .me-note {
    font-size: 10px;
    padding-bottom: 8px;
  }
}
</style>
