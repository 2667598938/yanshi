<script setup>
import { computed, onMounted, ref } from 'vue'
import SchoolHero from '../components/SchoolHero.vue'
import TimeNodesHome from '../components/TimeNodesHome.vue'
import { useRouter } from 'vue-router'
import { Play, Pause, Square, Plus, ChevronRight, NotebookPen, MessagesSquare, FolderOpen, AlarmClock, ArrowUpRight } from 'lucide-vue-next'
import { useTimerStore } from '../stores/timer'
import { useTasksStore } from '../stores/tasks'
import { useMistakesStore } from '../stores/mistakes'
import { useAppStore } from '../stores/app'
import { useAuthStore } from '../stores/auth'
import { useClockStore } from '../stores/clock'
import { useProfileStore } from '../stores/profile'
import { useToast } from '../composables/useToast'
import { fmtClock, diffDayKeys } from '../utils/date'
const router=useRouter(),timer=useTimerStore(),tasks=useTasksStore(),mistakes=useMistakesStore(),app=useAppStore(),auth=useAuthStore(),clock=useClockStore(),profile=useProfileStore()
const {toast}=useToast()
const title=ref(''),saving=ref(false)
const examDate=computed(()=>auth.user?.exam_date || app.examDate || '2027-12-25')
const days=computed(()=>diffDayKeys(clock.today,examDate.value))
// 改考试日期：个人 exam_date 已在服务端落库（默认沿用全站 2027-12-25），首页直接改。
const editingExam=ref(false),examDraft=ref(''),savingExam=ref(false)
function startEditExam(){examDraft.value=examDate.value;editingExam.value=true}
function validExamDate(v){const m=/^(\d{4})-(\d{2})-(\d{2})$/.exec(v||'');if(!m)return false;const d=new Date(+m[1],+m[2]-1,+m[3]);return d.getFullYear()===+m[1]&&d.getMonth()===+m[2]-1&&d.getDate()===+m[3]}
async function saveExam(){if(savingExam.value)return;if(!validExamDate(examDraft.value)){toast('日期格式不对，请选一个有效日期');return}savingExam.value=true;try{await profile.save({exam_date:examDraft.value});editingExam.value=false;toast('考试日期已更新')}catch(e){toast(e.message||'保存失败，请重试')}finally{savingExam.value=false}}
const goal=computed(()=>Math.max(1,Number(auth.user?.daily_goal_min || app.dailyGoalMin || 300)))
// P2：错题到期提醒置顶在首页（站内提醒，不做浏览器推送）。
const dueCount=computed(()=>mistakes.dueReview.length)
const progress=computed(()=>Math.min(100,Math.round(timer.todayMin/goal.value*100)))
const todayTasks=computed(()=>[...tasks.todayAll].sort((a,b)=>a.done-b.done).slice(0,4))
const week = computed(() => timer.last30.slice(-7))
const weekLabels = ['日', '一', '二', '三', '四', '五', '六']
const weekDays = computed(() => week.value.map((row) => {
  const date = new Date(`${row.date}T00:00:00Z`)
  return { ...row, label: `周${weekLabels[date.getUTCDay()]}` }
}))
const weekTotal = computed(() => weekDays.value.reduce((sum, day) => sum + day.min, 0))
const weekHours = computed(() => (weekTotal.value / 60).toFixed(weekTotal.value % 60 ? 1 : 0))
const weekMax = computed(() => Math.max(60, ...weekDays.value.map((day) => day.min)))
const bestDay = computed(() => Math.max(0, ...weekDays.value.map((day) => day.min)))
function barHeight(min) { return min ? `${Math.max(10, Math.round((min / weekMax.value) * 58))}px` : '3px' }
onMounted(() => timer.load?.().catch(() => {}))
async function add(){if(saving.value||!title.value.trim())return;saving.value=true;try{await tasks.add({title:title.value,dueDate:clock.today});title.value=''}catch(e){toast(e.message||'添加失败')}finally{saving.value=false}}
async function toggle(task){try{await tasks.toggle(task.id)}catch(e){toast(e.message||'更新失败')}}
function pause(){try{timer.isPaused?timer.resume():timer.pause()}catch(e){toast(e.message)}}
async function finish(){try{await timer.finish(false)}catch(e){toast(e.message||'保存失败，请重试')}}
</script>
<template>
 <div class="page home-layout">
  <header class="home-greeting"><div class="home-greeting-text"><span>今天也向梦校靠近一点</span><h1>{{auth.user?.nickname || app.nickname}}，欢迎回来</h1></div><button class="btn btn-glass" :aria-expanded="!app.heroCollapsed" aria-controls="home-dream-school" @click="app.setHeroCollapsed(!app.heroCollapsed)">{{app.heroCollapsed ? '展开梦校' : '收起梦校'}}</button></header>
  <div v-if="!app.heroCollapsed" id="home-dream-school" class="home-dream-school"><SchoolHero /></div>
  <div class="exam-strip"><router-link class="exam-strip-link" to="/settings/time-nodes"><span>考研初试{{days<0?'已过去':'还有'}} <strong>{{Math.abs(days)}}</strong> 天</span><span class="exam-date">{{examDate}}</span><ChevronRight :size="16"/></router-link><template v-if="editingExam"><input v-model="examDraft" class="exam-date-input" type="date" aria-label="考试日期" /><button class="btn btn-primary exam-save-btn" :disabled="savingExam" @click="saveExam">保存</button><button class="btn btn-ghost" @click="editingExam=false">取消</button></template><button v-else class="btn btn-outline exam-edit-btn" @click="startEditExam">修改</button></div>
  <TimeNodesHome :primary-exam-date="examDate" />
  <div class="home-dashboard">
   <div class="home-main">
  <router-link v-if="dueCount" class="due-review-banner" to="/mistakes"><AlarmClock :size="18" /><span>今天有 <strong>{{ dueCount }}</strong> 道错题到期复习</span><span class="due-review-go">去复习</span><ChevronRight :size="16" /></router-link>
  <section class="card today-overview" aria-label="今日概览">
   <div><strong class="tnum">{{Math.round(timer.todayMin)}}</strong><span>今日分钟</span></div>
   <div><strong class="tnum">{{timer.todayCount}}</strong><span>专注颗数</span></div>
   <div><strong class="tnum">{{timer.streak}}</strong><span>连续天数</span></div>
   <router-link class="due-stat" to="/mistakes"><strong class="tnum">{{ dueCount }}</strong><span>到期复习</span></router-link>
  </section>
  <section class="focus-card" aria-label="专注计时">
   <template v-if="timer.current">
    <router-link to="/focus" class="running-clock"><span>{{timer.isPaused?'已暂停':timer.isStopwatch?'正在专注 · 正向计时':'正在专注 · 倒计时'}}</span><strong class="tnum">{{fmtClock(timer.isStopwatch?timer.elapsedSec:timer.remainingSec)}}</strong></router-link>
    <div class="focus-actions"><button class="btn btn-outline" @click="pause"><component :is="timer.isPaused?Play:Pause" :size="18"/>{{timer.isPaused?'继续':'暂停'}}</button><button class="btn btn-primary" :disabled="timer.persisting" @click="finish"><Square :size="16"/>结束并保存</button></div>
   </template>
   <button v-else class="btn btn-primary start-focus" @click="router.push('/focus')"><Play :size="24"/><span>{{timer.isResting?'休息中 · 查看计时':'开始一次专注'}}</span><ChevronRight :size="20"/></button>
  </section>
  <section class="goal-card" aria-label="今日目标">
   <div><strong>今日目标</strong><span>{{(timer.todayMin/60).toFixed(1)}} / {{goal/60}} 小时 ({{progress}}%)</span></div>
   <div class="goal-track" role="progressbar" :aria-valuenow="progress" aria-valuemin="0" aria-valuemax="100" aria-label="今日目标完成进度"><span :style="{width:progress+'%'}"></span></div>
  </section>
   <nav class="home-shortcuts" aria-label="学习快捷入口"><router-link to="/mistakes"><span class="shortcut-ic"><NotebookPen :size="20"/></span>错题复习</router-link><router-link to="/posts"><span class="shortcut-ic"><MessagesSquare :size="20"/></span>动态广场</router-link><router-link to="/resources"><span class="shortcut-ic"><FolderOpen :size="20"/></span>资料库</router-link></nav>
   </div>
   <div class="home-summary">
   <section class="card home-week" aria-label="近 7 天专注">
    <header><div><span class="week-eyebrow">WEEKLY RHYTHM</span><h2>近 7 天专注</h2></div><strong class="tnum">{{ weekHours }}<small>小时</small></strong></header>
    <div class="home-week-bars">
     <div v-for="day in weekDays" :key="day.date" class="home-week-day">
      <span class="home-week-track" aria-hidden="true"><i :style="{ height: barHeight(day.min) }"></i></span>
      <small :aria-label="`${day.label}，${day.min} 分钟`">{{ day.label }}</small>
     </div>
    </div>
    <footer><span>最佳一天 <strong>{{ bestDay }}</strong> 分钟</span><router-link to="/stats">完整统计 <ArrowUpRight :size="14"/></router-link></footer>
   </section>
  <section class="card today-tasks">
   <header><h2>今日任务</h2><router-link to="/tasks">全部 {{tasks.todayAll.length}} 项 <ChevronRight :size="16"/></router-link></header>
   <p v-if="!todayTasks.length" class="empty">写下一个小目标，开始今天的学习。</p>
   <label v-for="task in todayTasks" :key="task.id" class="task-row"><input type="checkbox" :checked="!!task.done" @change="toggle(task)"/><span :class="{done:task.done}">{{task.title}}</span></label>
   <form @submit.prevent="add"><input v-model="title" aria-label="新任务" maxlength="200" placeholder="添加今天要完成的事"/><button class="btn btn-primary" type="submit" :disabled="saving||!title.trim()" aria-label="添加任务"><Plus :size="20"/></button></form>
  </section>
   </div>
  </div>
 </div>
</template>
<style scoped>
.home-layout { display: grid; gap: 12px; width: 100%; max-width: 1160px; margin: 0 auto; }
.home-dashboard, .home-main, .home-summary { display: grid; gap: 12px; min-width: 0; align-content: start; }
.home-dream-school { border-radius: 22px; overflow: hidden; }
.home-dream-school :deep(.hero) { border-radius: inherit; }
@media (min-width: 960px) {
  .home-layout { padding: 24px 28px 36px; gap: 16px; }
  .home-dashboard { grid-template-columns: minmax(0, 1.35fr) minmax(280px, 1fr); gap: 20px; }
  .home-main, .home-summary { gap: 16px; }
}
.home-greeting{display:flex;align-items:center;justify-content:space-between;gap:12px}.home-greeting-text span{display:block;font-size:12px;color:var(--sub)}.home-greeting h1{font-size:20px;line-height:28px;margin:4px 0}.home-greeting .btn{font-size:12px;flex-shrink:0}.btn-glass{background:rgba(255,255,255,0.68);border:1px solid rgba(255,255,255,0.88);border-radius:999px;color:var(--primary);backdrop-filter:blur(22px) saturate(170%);-webkit-backdrop-filter:blur(22px) saturate(170%);box-shadow:var(--shadow-soft)}.exam-strip{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:8px 12px;min-height:48px;border-radius:20px;background:var(--glass);border:1px solid rgba(255,255,255,0.88);backdrop-filter:blur(22px) saturate(170%);-webkit-backdrop-filter:blur(22px) saturate(170%);box-shadow:var(--shadow);color:var(--primary-deep);font-size: 16px}.exam-strip-link{flex:1;min-width:0;display:flex;align-items:center;gap:8px;color:inherit;text-decoration:none}.exam-strip strong{font-size: 28px}.exam-date{font-size:13px;color:var(--sub)}.exam-edit-btn{flex-shrink:0;font-size:12px}.exam-date-input{border:1px solid var(--line);border-radius:8px;padding:6px 8px;font-size:14px;background:var(--bg);max-width:150px}.exam-save-btn{flex-shrink:0;font-size:12px;padding:6px 12px}
.due-review-banner{display:flex;align-items:center;gap:8px;padding:12px 14px;border-radius:12px;background:linear-gradient(135deg,#fff7ed,#ffe9d6);color:var(--accent-deep);font-size:14px;font-weight:600;text-decoration:none}
.due-review-banner strong{font-size:16px}
.due-review-go{margin-left:auto}
.today-overview{display:grid;grid-template-columns:repeat(4,1fr);padding:12px!important;margin:0!important;text-align:center}.today-overview>div+div,.today-overview>.due-stat{border-left:1px solid var(--line)}.today-overview strong{display:block;font-size: 24px;line-height:32px}.today-overview span{font-size: 14px;color:var(--sub)}.due-stat{display:block;text-decoration:none;color:inherit}.due-stat strong{color:#d97706}
.focus-card{background:var(--primary);border-radius:16px;overflow:hidden}.start-focus{width:100%;min-height:76px!important;font-size: 20px!important;display:flex;gap:12px;padding:16px}.start-focus span{flex:1;text-align:left}.running-clock{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:12px 16px;color:#fff;text-decoration:none}.running-clock span{font-size: 14px}.running-clock strong{font-size: 24px}.focus-actions{display:flex;gap:8px;padding:0 12px 12px}.focus-actions button{flex:1;display:flex;align-items:center;justify-content:center;gap:8px}.focus-actions .btn-primary{border-color:#fff}
.goal-card{padding:0 4px}.goal-card>div:first-child{display:flex;justify-content:space-between;font-size: 14px;line-height:24px}.goal-card span{color:var(--sub)}.goal-track{height:8px;background:var(--line);border-radius:8px;overflow:hidden;margin-top:8px}.goal-track span{display:block;height:100%;background:var(--primary-grad);border-radius:8px}
.today-tasks{padding:12px!important;margin:0!important}.today-tasks header{display:flex;justify-content:space-between;align-items:center;gap:8px}.today-tasks h2{font-size: 16px;line-height:24px;margin:0}.today-tasks header a{display:flex;align-items:center;font-size: 14px;color:var(--sub);text-decoration:none}.empty{font-size: 14px;color:var(--sub);margin:12px 0}.task-row{display:flex;align-items:center;gap:8px;min-height:36px;font-size: 14px}.task-row input{width:18px;height:18px;accent-color:var(--primary)}.task-row span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.done{text-decoration:line-through;color:var(--sub)}form{display:flex;gap:8px;margin-top:8px}form>input{flex:1;min-width:0;border:1px solid var(--line);border-radius:8px;padding:8px 12px;font-size: 14px;background:var(--bg)}form .btn{padding:8px 12px}
.home-shortcuts{display:grid;grid-template-columns:repeat(3,1fr);gap:12px}.home-shortcuts a{display:flex;flex-direction:column;align-items:center;gap:8px;text-decoration:none;color:var(--ink);font-size:14px;font-weight:600;padding:16px 8px;background:var(--glass);border:1px solid rgba(255,255,255,0.88);border-radius:20px;box-shadow:var(--shadow-soft);backdrop-filter:blur(22px) saturate(170%);-webkit-backdrop-filter:blur(22px) saturate(170%)}.shortcut-ic{display:grid;place-items:center;width:40px;height:40px;border-radius:12px;background:rgba(79,70,229,0.08);color:var(--primary)}.home-shortcuts a:nth-child(1) .shortcut-ic{background:rgba(239,68,68,0.1);color:#ef4444}.home-shortcuts a:nth-child(3) .shortcut-ic{background:rgba(245,158,11,0.12);color:#d97706}

.home-week{padding:16px!important;margin:0!important;border-radius:20px}.home-week header{display:flex;align-items:flex-end;justify-content:space-between;gap:10px}.week-eyebrow{display:block;font-size:10px;font-weight:600;letter-spacing:1.5px;color:var(--faint)}.home-week h2{margin:3px 0 0;font-size:17px;line-height:24px}.home-week header strong{color:var(--primary);font-size:26px;line-height:30px}.home-week header strong small{display:inline;margin-left:2px;color:var(--sub);font-size:10px;letter-spacing:0;font-weight:500}.home-week-bars{display:grid;grid-template-columns:repeat(7,minmax(0,1fr));gap:7px;margin:14px 0 12px}.home-week-day{display:grid;justify-items:center;gap:5px;min-width:0}.home-week-track{display:flex;align-items:flex-end;justify-content:center;width:100%;height:60px;border-radius:8px;background:linear-gradient(180deg,rgba(79,70,229,.02),rgba(79,70,229,.065));overflow:hidden}.home-week-track i{display:block;width:100%;border-radius:7px;background:linear-gradient(180deg,#8b7cf8,#5b4bea)}.home-week-day small{font-size:9px;color:var(--faint);white-space:nowrap}.home-week footer{display:flex;align-items:center;justify-content:space-between;gap:8px;padding-top:10px;border-top:1px solid var(--line);font-size:10px;color:var(--faint)}.home-week footer strong{color:var(--sub);font-size:12px}.home-week footer a{display:flex;align-items:center;gap:3px;color:var(--primary);font-size:10px;text-decoration:none}
@media(max-width:600px){.home-greeting{align-items:flex-start}.home-greeting h1{font-size:19px;line-height:26px}.exam-strip{padding:7px 9px;gap:5px;min-height:44px;font-size:13px}.exam-strip strong{font-size:22px}.exam-date{font-size:11px}.exam-edit-btn{padding:6px 8px;font-size:11px}.due-review-banner{padding:10px 11px;font-size:12px}.today-overview strong{font-size:21px}.today-overview span{font-size:12px}.start-focus{min-height:68px!important;font-size:17px!important}.home-shortcuts a{font-size:12px;gap:5px}.home-shortcuts svg{width:17px;height:17px}}
</style>
