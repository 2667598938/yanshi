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
  return `${Math.max(10, Math.round((min / weekMax.value) * 100))}%`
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
        <h1>个人中心</h1>
        <router-link to="/spaces" class="btn btn-outline btn-sm">选择学习空间</router-link>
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

      <article class="card rhythm-card">
        <div class="rhythm-head">
          <div>
            <h2>近 7 天专注</h2>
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
            <span><Clock3 :size="13" />今日</span><strong>{{ todayMin }}<small>分钟</small></strong>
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

      <section class="me-main" aria-label="学习概览与设置">
        <section v-for="group in quickGroups" :key="group.title" class="quick-section">
          <div class="quick-head">
            <div>
              <h2>{{ group.title }}</h2>
              <p>{{ group.caption }}</p>
            </div>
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
.me-page.page {
  padding: clamp(16px, 3vw, 36px) var(--gutter);
  margin: auto;
}
.me-header,
.me-heading,
.me-actions,
.rhythm-head,
.rhythm-foot,
.mini-metric span,
.rhythm-link,
.quick-card,
.round-action {
  display: flex;
  align-items: center;
  gap: 10px;
}
.me-header,
.rhythm-head,
.rhythm-foot {
  justify-content: space-between;
}
.me-header {
  flex-wrap: wrap;
  margin: 0 0 22px;
}
.me-heading h1 {
  font-size: clamp(22px, 2.1vw, 30px);
  font-weight: 750;
}
.round-action {
  border: 1px solid var(--line);
  justify-content: center;
  width: 40px;
  height: 40px;
  background: var(--card);
  color: var(--primary);
  border-radius: 50%;
  position: relative;
}
.round-action i {
  position: absolute;
  top: -6px;
  right: -3px;
  font-size: 10px;
  background: var(--red);
  color: white;
  font-style: normal;
  border-radius: 12px;
  padding: 2px 5px;
}
.me-grid,
.me-main {
  display: grid;
  gap: clamp(16px, 1.5vw, 24px);
  grid-template-columns: minmax(0, 1fr);
  align-items: start;
}
.me-main,
.me-main > :not(.quick-section) {
  grid-column: 1/-1;
}
.me-aside,
.rhythm-card,
.quick-section,
.mini-metric {
  min-width: 0;
}
.me-page .rhythm-card,
.quick-section {
  background: var(--card);
  border: 1px solid var(--line);
  border-radius: 22px;
  box-shadow: var(--shadow);
  padding: clamp(16px, 1.8vw, 26px);
  margin: 0;
}
.me-aside {
  align-self: stretch;
}
.me-page .rhythm-card {
  align-self: stretch;
  display: grid;
  grid-template-rows: auto 1fr auto;
  gap: 24px;
}
.rhythm-head h2,
.quick-head h2 {
  font-size: 17px;
}
.rhythm-total {
  font-size: 13px;
  color: var(--primary);
}
.rhythm-total strong {
  font-size: 26px;
  margin-right: 4px;
}
.rhythm-bars {
  display: grid;
  grid-template-columns: repeat(7, minmax(0, 1fr));
  gap: clamp(5px, 1vw, 16px);
  font-size: 11px;
  color: var(--sub);
  text-align: center;
  align-self: center;
  width: 100%;
  height: 100%;
  max-height: 256px;
}
.bar-day {
  display: grid;
  gap: 6px;
  grid-template-rows: 18px minmax(86px, 1fr) 18px;
}
.bar-track {
  display: flex;
  align-items: end;
  width: min(100%, 36px);
  margin: auto;
  border-radius: 8px 8px 3px 3px;
  height: 100%;
  background: #f0f5ef;
}
.bar-track span {
  width: 100%;
  background: #80aa96;
  border-radius: inherit;
}
.today .bar-track span {
  background: var(--primary);
}
.bar-day em {
  font-style: normal;
}
.today em {
  color: var(--primary);
  font-weight: 750;
}
.rhythm-foot {
  border-top: 1px solid var(--line);
  padding-top: 14px;
  flex-wrap: wrap;
}
.mini-metric span,
.rhythm-link {
  gap: 3px;
  font-size: 12px;
  color: var(--sub);
  white-space: nowrap;
}
.mini-metric strong {
  display: block;
  margin-top: 4px;
  font-size: 16px;
}
.mini-metric small {
  font-weight: 500;
  font-size: 11px;
  margin-left: 3px;
}
.rhythm-link {
  font-weight: 650;
  color: var(--primary);
}
.quick-head {
  padding-bottom: 16px;
  border-bottom: 1px solid var(--line);
}
.quick-head p,
.quick-card small {
  font-size: 12px;
  color: var(--sub);
  margin-top: 4px;
}
.me-page .quick-card {
  border: 0;
  margin: 0;
  background: transparent;
  padding: 14px 0;
  border-radius: 0;
  color: var(--ink);
  box-shadow: none;
  text-decoration: none;
}
.quick-card + .quick-card {
  border-top: 1px solid var(--line);
}
.quick-copy {
  flex: 1;
  display: grid;
  min-width: 0;
  font-size: 14px;
}
.quick-icon {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  background: var(--mint);
  color: var(--pine);
  border-radius: 12px;
}
.quick-section:nth-child(2) .quick-icon {
  background: #fff1cc;
  color: #94591a;
}
.quick-section:nth-child(3) .quick-icon {
  background: #e7effa;
  color: #375b87;
}
.quick-arrow {
  color: var(--faint);
}
.me-note {
  text-align: center;
  color: var(--sub);
  font-size: 13px;
}
.me-note svg {
  margin-right: 6px;
  vertical-align: middle;
}
@media (hover: hover) {
  .me-page .quick-card:hover {
    color: var(--primary);
    background: var(--brand-wash);
  }
}
@media (min-width: 790px) {
  .me-grid {
    grid-template-columns: minmax(340px, 0.86fr) minmax(0, 1.14fr);
  }
  .me-main {
    grid-template-columns: repeat(3, minmax(0, 1fr));
    align-items: start;
  }
}
@media (min-width: 1200px) {
  .me-grid {
    grid-template-columns: minmax(0, 1.58fr) minmax(0, 1fr);
  }
  .me-aside :deep(.profile-card.with-wall) {
    display: grid;
    max-width: none;
    min-height: 100%;
    grid-template-columns: minmax(0, 1.34fr) minmax(0, 1fr);
    grid-template-rows: 1fr auto auto 1fr;
    align-items: center;
    padding: 0 22px 0 0;
    column-gap: 22px;
  }
  .me-aside :deep(.with-wall .profile-cover) {
    align-self: stretch;
    grid-row: 1/5;
    margin: 0;
    display: flex;
    flex-direction: column;
    justify-content: space-between;
  }
  .me-aside :deep(.with-wall .school-chip) {
    justify-self: start;
    margin: 0;
  }
  .me-aside :deep(.with-wall .profile-stats) {
    margin-top: 0;
  }
}
@media (max-width: 789px) {
  .me-page {
    max-width: 580px;
  }
  .me-header {
    gap: 6px;
    margin-bottom: 14px;
  }
  .me-page .me-heading a {
    font-size: 12px;
    padding: 0 6px;
    border: none;
    background: transparent;
    color: var(--primary);
  }
  .round-action {
    display: none;
  }
  .me-heading {
    gap: 4px;
  }
  .me-page .edit-btn {
    padding: 8px 10px;
    font-size: 12px;
  }
  .me-page .rhythm-card {
    gap: 16px;
  }
  .rhythm-foot {
    gap: 8px;
  }
  .bar-value {
    font-size: 10px;
  }
}
</style>
