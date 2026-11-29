<script setup>
import { computed, ref } from 'vue'
import SchoolHero from '../components/SchoolHero.vue'
import { useRouter } from 'vue-router'
import { Play, Pause, Square, Plus, ChevronRight, NotebookPen, Sparkles, BarChart3, AlarmClock } from 'lucide-vue-next'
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
async function add(){if(saving.value||!title.value.trim())return;saving.value=true;try{await tasks.add({title:title.value,dueDate:clock.today});title.value=''}catch(e){toast(e.message||'添加失败')}finally{saving.value=false}}
async function toggle(task){try{await tasks.toggle(task.id)}catch(e){toast(e.message||'更新失败')}}
function pause(){try{timer.isPaused?timer.resume():timer.pause()}catch(e){toast(e.message)}}
async function finish(){try{await timer.finish(false)}catch(e){toast(e.message||'保存失败，请重试')}}
</script>
<template>
 <div class="home-layout" :class="{ 'hero-collapsed': app.heroCollapsed }"><SchoolHero v-if="!app.heroCollapsed"/><div class="page home-dashboard"><header class="home-greeting"><div><small>今天也向梦校靠近一点</small><h1>{{auth.user?.nickname || app.nickname}}，欢迎回来</h1></div><button v-if="app.heroCollapsed" class="btn btn-ghost btn-sm hero-expand-btn" @click="app.setHeroCollapsed(false)">展开梦校</button></header>
  <section class="exam-strip" aria-label="考研倒计时">
   <router-link class="exam-strip-link" to="/settings/time-nodes"><span class="exam-hero-label">考研初试</span><span class="exam-hero-days">{{days<0?'已过去':'还有'}} <strong class="tnum">{{Math.abs(days)}}</strong> 天</span><span class="exam-date">{{examDate}}</span></router-link>
   <div class="exam-edit">
    <template v-if="editingExam"><input v-model="examDraft" class="exam-date-input" type="date" aria-label="考试日期" /><button class="btn btn-primary exam-save-btn" :disabled="savingExam" @click="saveExam">保存</button><button class="btn exam-cancel-btn" @click="editingExam=false">取消</button></template>
    <button v-else class="btn exam-edit-btn" @click="startEditExam">修改考试日期</button>
   </div>
  </section>
  <router-link v-if="dueCount" class="due-review-banner" to="/mistakes"><AlarmClock :size="18" /><span>今天有 <strong>{{ dueCount }}</strong> 道错题到期复习</span><span class="due-review-go">去复习</span><ChevronRight :size="16" /></router-link>
  <section class="card today-overview" aria-label="今日概览">
   <div><strong class="tnum">{{Math.round(timer.todayMin)}}</strong><span>今日分钟</span></div>
   <div><strong class="tnum">{{timer.todayCount}}</strong><span>专注颗数</span></div>
   <div><strong class="tnum">{{timer.streak}}</strong><span>连续天数</span></div>
  </section>
  <section class="focus-card" aria-label="专注计时">
   <template v-if="timer.current">
    <router-link to="/focus" class="running-clock"><span>{{timer.isPaused?'已暂停':timer.isStopwatch?'正在专注 · 正向计时':'正在专注 · 倒计时'}}</span><strong class="tnum">{{fmtClock(timer.isPaused?timer.elapsedSec:timer.remainingSec)}}</strong></router-link>
    <div class="focus-actions"><button class="btn btn-outline" @click="pause"><component :is="timer.isPaused?Play:Pause" :size="18"/>{{timer.isPaused?'继续':'暂停'}}</button><button class="btn btn-primary" :disabled="timer.persisting" @click="finish"><Square :size="16"/>结束并保存</button></div>
   </template>
   <button v-else class="btn btn-primary start-focus" @click="router.push('/focus')"><Play :size="24"/><span>{{timer.isResting?'休息中 · 查看计时':'开始一次专注'}}</span><ChevronRight :size="20"/></button>
  </section>
  <section class="goal-card" aria-label="今日目标">
   <div><strong>今日目标</strong><span>{{(timer.todayMin/60).toFixed(1)}} / {{goal/60}} 小时 · {{progress}}%</span></div>
   <div class="goal-track" role="progressbar" :aria-valuenow="progress" aria-valuemin="0" aria-valuemax="100" aria-label="今日目标完成进度"><span :style="{width:progress+'%'}"></span></div>
  </section>
  <section class="card today-tasks">
   <header><h1>今日任务</h1><router-link to="/tasks">全部 {{tasks.todayAll.length}} 项 <ChevronRight :size="16"/></router-link></header>
   <p v-if="!todayTasks.length" class="empty">写下一个小目标，开始今天的学习。</p>
   <label v-for="task in todayTasks" :key="task.id" class="task-row"><input type="checkbox" :checked="!!task.done" @change="toggle(task)"/><span :class="{done:task.done}">{{task.title}}</span></label>
   <form @submit.prevent="add"><input v-model="title" aria-label="新任务" maxlength="200" placeholder="添加今天要完成的事"/><button class="btn btn-primary" type="submit" :disabled="saving||!title.trim()" aria-label="添加任务"><Plus :size="20"/></button></form>
  </section>
  <nav class="home-shortcuts" aria-label="学习快捷入口">
   <router-link to="/mistakes" class="shortcut-card"><NotebookPen :size="20"/><span class="shortcut-title">错题复习</span><strong class="shortcut-num tnum">{{dueCount}} 道今日待复习</strong><span class="shortcut-sub">{{mistakes.totalCount()}} 道错题在库</span></router-link>
   <router-link to="/ai" class="shortcut-card"><Sparkles :size="20"/><span class="shortcut-title">AI 助教</span><strong class="shortcut-num">不懂就问，随时在</strong><span class="shortcut-sub">结合你的学习记录答疑</span></router-link>
   <router-link to="/stats" class="shortcut-card"><BarChart3 :size="20"/><span class="shortcut-title">学习统计</span><strong class="shortcut-num tnum">今日 {{Math.round(timer.todayMin)}} 分钟</strong><span class="shortcut-sub">连续专注 {{timer.streak}} 天</span></router-link>
  </nav>
 </div></div>
</template>
<style scoped>
.home-greeting{display:flex;align-items:center;justify-content:space-between;gap:12px}.home-greeting small{color:var(--sub);font-size:12px}.home-greeting h1{font-size:20px;line-height:28px;margin:4px 0}.home-greeting .btn{flex-shrink:0}.hero-expand-btn{font-size:12px}
.home-dashboard{display:grid;gap:12px;max-width:900px;margin:auto;padding-top:12px}
/* 倒计时是第一屏主视觉：整块紫渐变卡，大字天数 + 日期；改日期只是右上角安静的小按钮。 */
.exam-strip{display:flex;align-items:flex-start;justify-content:space-between;gap:12px;padding:20px 20px 16px;border-radius:20px;background:var(--primary-grad);color:#fff;box-shadow:0 12px 28px rgba(79,70,229,.28)}
.exam-strip-link{flex:1;min-width:0;display:flex;flex-direction:column;align-items:flex-start;gap:2px;color:inherit;text-decoration:none}
.exam-hero-label{font-size:15px;font-weight:600;color:rgba(255,255,255,.92)}
.exam-hero-days{font-size:16px;font-weight:600;line-height:1.1}
.exam-hero-days strong{font-size:64px;line-height:72px;font-weight:800}
.exam-date{font-size:15px;color:rgba(255,255,255,.88)}
.exam-edit{flex-shrink:0;padding-top:2px;display:flex;gap:6px;flex-wrap:wrap;justify-content:flex-end;align-items:center}
.exam-edit-btn{min-height:32px;padding:6px 12px;font-size:12px;border:none;border-radius:999px;background:rgba(255,255,255,.96);color:var(--primary);box-shadow:none}
.exam-date-input{border:1px solid transparent;border-radius:8px;padding:6px 8px;font-size:14px;background:#fff;color:var(--ink);max-width:150px}
.exam-save-btn{flex-shrink:0;font-size:12px;padding:6px 12px;min-height:32px}
.exam-cancel-btn{flex-shrink:0;min-height:32px;padding:6px 12px;font-size:12px;background:rgba(255,255,255,.18);color:#fff}
.due-review-banner{display:flex;align-items:center;gap:8px;padding:12px 14px;border-radius:12px;background:linear-gradient(135deg,#fff7ed,#ffe9d6);color:var(--accent-deep);font-size:14px;font-weight:600;text-decoration:none}
.due-review-banner strong{font-size:16px}
.due-review-go{margin-left:auto}
.today-overview{display:grid;grid-template-columns:repeat(3,1fr);padding:16px!important;margin:0!important;text-align:center}.today-overview>div+div{border-left:1px solid var(--line)}.today-overview strong{display:block;font-size: 24px;line-height:32px}.today-overview span{font-size: 14px;color:var(--sub)}
.focus-card{background:var(--primary);border-radius:16px;overflow:hidden}.start-focus{width:100%;min-height:76px!important;font-size: 20px!important;display:flex;gap:12px;padding:16px}.start-focus span{flex:1;text-align:left}.running-clock{display:flex;align-items:center;justify-content:space-between;gap:8px;padding:12px 16px;color:#fff;text-decoration:none}.running-clock span{font-size: 14px}.running-clock strong{font-size: 24px}.focus-actions{display:flex;gap:8px;padding:0 12px 12px}.focus-actions button{flex:1;display:flex;align-items:center;justify-content:center;gap:8px}.focus-actions .btn-primary{border-color:#fff}
.goal-card{padding:0 4px}.goal-card>div:first-child{display:flex;justify-content:space-between;font-size: 14px;line-height:24px}.goal-card span{color:var(--sub)}.goal-track{height:12px;background:var(--line);border-radius:8px;overflow:hidden;margin-top:8px}.goal-track span{display:block;height:100%;background:var(--primary);border-radius:8px}
.today-tasks{padding:16px!important;margin:0!important}.today-tasks header{display:flex;justify-content:space-between;align-items:center;gap:8px}.today-tasks h1{font-size: 16px;line-height:24px;margin:0}.today-tasks header a{display:flex;align-items:center;font-size: 14px;color:var(--sub);text-decoration:none}.today-tasks .empty{text-align:left;padding:16px 4px;margin:0}.task-row{display:flex;align-items:center;gap:8px;min-height:36px;font-size: 14px}.task-row input{width:18px;height:18px;accent-color:var(--primary)}.task-row span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}.done{text-decoration:line-through;color:var(--sub)}form{display:flex;gap:8px;margin-top:12px}form>input{flex:1;min-width:0;border:1px solid var(--line);border-radius:8px;padding:8px 12px;font-size: 14px;background:var(--bg)}form .btn{padding:8px 12px}
/* 底部快捷入口改成带数的卡片，数字全部走现有 store，不写死。 */
.home-shortcuts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px}
.shortcut-card{display:flex;flex-direction:column;align-items:flex-start;gap:2px;min-width:0;padding:14px 16px;border-radius:16px;background:var(--card);border:1px solid rgba(255,255,255,.85);box-shadow:var(--shadow-soft);color:var(--ink);text-decoration:none}
.shortcut-card svg{color:var(--primary);margin-bottom:4px}
.shortcut-title{font-size:14px;font-weight:700}
.shortcut-num{font-size:15px;font-weight:700;color:var(--primary)}
.shortcut-sub{font-size:12px;color:var(--sub);overflow:hidden;text-overflow:ellipsis;white-space:nowrap;max-width:100%}
@media(max-width:520px){
 .exam-strip{padding:18px 16px 14px}
 .exam-hero-days strong{font-size:56px;line-height:64px}
 .home-shortcuts{gap:8px}
 .shortcut-card{padding:12px}
 .shortcut-num{font-size:13px}
 .shortcut-sub{font-size:11px}
}
@media(min-width:1024px){.home-dashboard{gap:16px;padding-top:24px}.start-focus{min-height:96px!important}.today-tasks{padding:16px!important}}
</style>
