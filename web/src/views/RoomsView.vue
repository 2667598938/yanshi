<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import {
  ArrowLeft,
  Plus,
  Users,
  Lock,
  Globe2,
  KeyRound,
  Copy,
  ChevronRight,
  Check,
  RefreshCw,
} from 'lucide-vue-next'
import { roomApi, publicApi } from '../api'
import { useToast } from '../composables/useToast'
import { useClipboard } from '../composables/useClipboard'
import CopyFallback from '../components/CopyFallback.vue'
import { ROOM_SHARING_NOTICE } from '../utils/roomSharing'
import { askConfirm } from '../composables/useConfirm'

const router = useRouter()
const { toast } = useToast()
const { copy: copyToClipboard, manualCopy } = useClipboard(toast)

const rows = ref([])
const myRooms = computed(() =>
  rows.value.filter((room) => room.joined || room.my_role === 'owner' || room.legacy_member),
)
const publicRooms = computed(() =>
  rows.value.filter(
    (room) => room.visibility === 'public' && !myRooms.value.some((mine) => mine.id === room.id),
  ),
)
const sections = computed(() => [
  { title: '我的房间', rooms: myRooms.value, empty: '还没坐下？创建一间，或凭房间码加入研友。' },
  { title: '公开房间', rooms: publicRooms.value, empty: '暂时没有可加入的公开房间。' },
])
const loading = ref(true)
const loadError = ref('')
const sheet = ref(null)
const features = ref([])
const roomTypes = [
  { key: 'text_room', name: '文字自习室' },
  { key: 'av_room', name: '音视频自习室（6人）' },
]
const form = ref({
  name: '',
  intro: '',
  visibility: 'private',
  room_type: 'text_room',
  capacity: 50,
})
const codeInput = ref('')
const saving = ref(false)

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    const config = await publicApi.config().catch(() => ({ features: [] }))
    features.value = config.features || []
    rows.value = await roomApi.list()
  } catch (e) {
    loadError.value = e.message || '自习室列表加载失败'
  } finally {
    loading.value = false
  }
}

function openRoom(row) {
  router.push(`/rooms/${row.id}`)
}

function openCreate(type = 'text_room') {
  if (!features.value.includes(type)) return toast('该房间类型暂未开放')
  form.value = {
    name: '',
    intro: '',
    visibility: 'private',
    room_type: type,
    capacity: type === 'av_room' ? 6 : 50,
  }
  sheet.value = 'create'
}

async function create() {
  if (form.value.name.trim().length < 2) return toast('房间名至少 2 个字')
  if (saving.value || !(await askConfirm(ROOM_SHARING_NOTICE))) return
  saving.value = true
  try {
    const row = await roomApi.create({
      name: form.value.name.trim(),
      intro: form.value.intro.trim(),
      visibility: form.value.visibility,
      room_type: form.value.room_type,
      capacity: form.value.capacity,
      accept_sharing: true,
    })
    toast('自习室已创建')
    sheet.value = null
    router.push(`/rooms/${row.id}`)
  } catch (e) {
    toast(e.message)
  } finally {
    saving.value = false
  }
}

async function joinByCode() {
  if (!codeInput.value.trim()) return toast('请输入房间码')
  if (saving.value || !(await askConfirm(ROOM_SHARING_NOTICE))) return
  saving.value = true
  try {
    const data = await roomApi.joinByCode(codeInput.value.trim(), true)
    toast('已加入')
    sheet.value = null
    codeInput.value = ''
    router.push(`/rooms/${data.room.id}`)
  } catch (e) {
    toast(e.message)
  } finally {
    saving.value = false
  }
}

async function copyCode(code) {
  await copyToClipboard(code, '房间码已复制')
}

onMounted(load)
function openJoinSheet() {
  codeInput.value = ''
  sheet.value = 'join'
}
</script>

<template>
  <div class="b-root">
    <CopyFallback v-model="manualCopy" />
    <div class="b-nav">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div class="b-nav-title">一起学</div>
    </div>

    <div class="ub-page ub-page--narrow b-page">
      <div class="room-top-actions">
        <button class="ub-btn ub-btn--primary" @click="openCreate()">创建自习室</button
        ><button class="ub-btn ub-btn--secondary" @click="openJoinSheet">凭房间码进入</button
        ><router-link class="ub-btn ub-btn--secondary" to="/group-learning">学习互助</router-link>
      </div>
      <div v-if="loading" class="ub-skeleton b-sk-list" role="status">
        <span class="sr-only">正在读取自习室列表，请稍候…</span>
        <div v-for="i in 3" :key="i" class="sk-room">
          <i class="sk-ic"></i>
          <div class="sk-lines"><i></i><i class="w60"></i></div>
        </div>
      </div>
      <div v-else-if="loadError" class="ub-empty b-empty-card">
        <div class="b-empty-ic"><RefreshCw :size="22" /></div>
        <div class="ub-empty__title">列表没有加载出来</div>
        <div class="ub-empty__sub">{{ loadError }}</div>
        <button class="ub-btn ub-btn--primary ub-btn--sm" @click="load">重新加载</button>
      </div>
      <div v-else-if="!rows.length" class="ub-empty b-empty-card">
        <div class="b-empty-ic"><Users :size="22" /></div>
        <div class="ub-empty__title">还没有自习室</div>
        <div class="ub-empty__sub">创建一间，或凭 6 位房间码加入研友的自习室</div>
        <button class="ub-btn ub-btn--primary ub-btn--sm" @click="openCreate()">
          <Plus :size="14" />创建自习室
        </button>
      </div>
      <div v-else class="room-sections">
        <section v-for="section in sections" :key="section.title">
          <h2>
            {{ section.title }} <small>{{ section.rooms.length }}</small>
          </h2>
          <p v-if="!section.rooms.length" class="room-empty">{{ section.empty }}</p>
          <div class="room-list">
            <button v-for="r in section.rooms" :key="r.id" class="ub-card ub-card--interactive b-room-card" @click="openRoom(r)">
              <div class="rc-top">
                <div class="rc-icon"><Users :size="19" /></div>
                <div class="rc-main">
                  <div class="rc-name">
                    {{ r.name }}
                    <span v-if="r.my_role === 'owner'" class="ub-tag ub-tag--warning">房主</span>
                    <span v-else-if="r.joined" class="ub-tag ub-tag--success">已加入</span>
                  </div>
                  <div class="rc-sub">
                    {{ r.visibility === 'private' ? '私密房间' : '公开房间' }}
                    · 成员 {{ r.member_count }} ·
                    {{ r.capacity > 0 ? r.capacity + '人上限' : '不限人数' }}
                    <span> · {{ r.online_count || 0 }} 连接</span>
                  </div>
                </div>
                <ChevronRight :size="17" class="rc-arrow" />
              </div>
              <div v-if="r.intro" class="rc-intro">{{ r.intro }}</div>
              <div class="rc-foot">
                <span class="rc-vis">
                  <Lock v-if="r.visibility === 'private'" :size="12" />
                  <Globe2 v-else :size="12" />
                  {{ r.visibility === 'private' ? '凭码加入' : '公开' }}
                </span>
                <span v-if="r.joined && r.code" class="rc-code" @click.stop="copyCode(r.code)">
                  房间码 {{ r.code }}<Copy :size="12" />
                </span>
                <span class="rc-owner">{{ r.owner?.nickname || '官方' }} 创建</span>
              </div>
            </button>
          </div>
        </section>
      </div>
    </div>

    <div v-if="sheet" class="b-mask" @click.self="sheet = null">
      <div class="b-sheet">
        <template v-if="sheet === 'create'">
          <div class="b-sheet-title">
            创建{{ roomTypes.find((t) => t.key === form.room_type)?.name }}
          </div>
          <p class="sheet-tip">
            {{ features.includes('av_room') ? '文字房看状态、聊学习；音视频房支持最多6人开麦、开摄像头。私密房只展示给已加入的成员。' : '文字房看状态、聊学习。私密房只展示给已加入的成员。' }}
          </p>
          <label class="ub-field b-sf"
            ><span>房间类型</span
            ><select class="ub-select"
              v-model="form.room_type"
              @change="form.capacity = form.room_type === 'av_room' ? 6 : 50"
            >
              <option
                v-for="type in roomTypes.filter((t) => features.includes(t.key))"
                :key="type.key"
                :value="type.key"
              >
                {{ type.name }}
              </option>
            </select></label
          >
          <label v-if="form.room_type === 'text_room'" class="ub-field b-sf"
            ><span>房间容量</span
            ><select class="ub-select" v-model.number="form.capacity">
              <option :value="20">20人</option>
              <option :value="50">50人</option>
              <option :value="100">100人（VIP）</option>
            </select></label
          >
          <label class="ub-field b-sf">
            <span>房间名</span>
            <input class="ub-input" v-model="form.name" maxlength="20" placeholder="如：冲刺 408 小组" />
          </label>
          <label class="ub-field b-sf">
            <span>简介（可选）</span>
            <input class="ub-input" v-model="form.intro" maxlength="200" placeholder="一句话说明这个房间的节奏" />
          </label>
          <div class="ub-segmented b-vis-row">
            <button
              :class="{ 'is-active': form.visibility === 'public' }"
              @click="form.visibility = 'public'"
            >
              <Globe2 :size="15" />公开
            </button>
            <button
              :class="{ 'is-active': form.visibility === 'private' }"
              @click="form.visibility = 'private'"
            >
              <Lock :size="15" />私密（凭码）
            </button>
          </div>
          <button class="ub-btn ub-btn--primary ub-btn--block b-mt16" :disabled="saving" @click="create">
            <Check :size="16" />{{ saving ? '创建中…' : '创建并进入' }}
          </button>
        </template>

        <template v-else>
          <div class="b-sheet-title">凭房间码加入</div>
          <p class="sheet-tip">
            向朋友要 6
            位邀请房间码；公开房可申请加入；私密房请向房主要邀请码。加入后默认共享学习数据，隐私模式可隐藏。
          </p>
          <input
            v-model="codeInput"
            class="ub-input ub-num b-code-input"
            maxlength="32"
            placeholder="输入房间码"
          />
          <button class="ub-btn ub-btn--primary ub-btn--block b-mt16" :disabled="saving" @click="joinByCode">
            {{ saving ? '加入中…' : '加入' }}
          </button>
        </template>
        <button class="ub-btn ub-btn--ghost ub-btn--block b-mt8" @click="sheet = null">取消</button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.room-sections {
  display: grid;
  gap: 24px;
}
.room-sections h2 {
  font-size: 16px;
  margin: 0 0 12px;
}
.room-sections h2 small {
  font-size: 12px;
  color: var(--ub-sub);
}
.room-empty { font-size: var(--ub-text-sm); color: var(--ub-sub); padding: var(--ub-space-4); background: var(--ub-surface); border: 1px dashed var(--ub-border); border-radius: var(--ub-radius-lg); }
.room-top-actions {
  display: flex;
  gap: 12px;
  margin-bottom: 16px;
}
.room-top-actions .ub-btn {
  flex: 1;
}

/* 页首说明卡：与主色同源的蓝紫渐变 */

.room-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
/* 快捷入口：两列等宽网格 */
/* 空态：虚线占位卡 + 主按钮 */
.b-empty-card {
  border: 1px dashed var(--ub-border);
  border-radius: var(--ub-radius-xl);
  background: var(--ub-surface);
}
.b-empty-ic {
  width: 40px;
  height: 40px;
  margin: 0 auto 8px;
  border-radius: 12px;
  background: var(--ub-blue-soft);
  color: var(--ub-blue);
  display: flex;
  align-items: center;
  justify-content: center;
}
/* 列表骨架：先给出结构，避免"读取中"空等 */
.b-sk-list {
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.sk-room {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 16px;
  border-radius: 12px;
  background: var(--ub-surface);
  border: 1px solid var(--ub-border);
  box-shadow: var(--ub-shadow-card);
}
.sk-ic {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  background: var(--ub-blue-soft);
  flex-shrink: 0;
}
.sk-lines {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.sk-lines i {
  display: block;
  width: 100%;
  height: 12px;
  border-radius: 6px;
  background: var(--ub-blue-soft);
}
.sk-lines i.w60 {
  width: 60%;
  height: 8px;
}
.b-sk-list i {
  animation: sk-breathe 1.45s ease-in-out infinite;
}
@keyframes sk-breathe {
  0%,
  100% {
    opacity: 0.5;
  }
  50% {
    opacity: 1;
  }
}
@media (prefers-reduced-motion: reduce) {
  .b-sk-list i {
    animation: none;
  }
}
.sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}
.b-room-card {
  text-align: left;
  background: var(--ub-surface);
  border: 1px solid var(--ub-border);
  font: inherit;
  width: 100%;
  padding: var(--ub-space-5);
  color: var(--ub-ink);
  cursor: pointer;
  transition:
    transform 0.24s ease,
    box-shadow 0.24s ease;
}
.b-room-card:active {
  transform: scale(0.995);
}
@media (hover: hover) and (pointer: fine) {
  .b-room-card:hover {
    transform: translateY(-2px);
    box-shadow: var(--ub-shadow-hover);
  }
}
.rc-top {
  display: flex;
  align-items: center;
  gap: 8px;
}
.rc-icon {
  width: 40px;
  height: 40px;
  border-radius: 12px;
  background: var(--ub-blue-soft);
  color: var(--ub-blue);
  display: flex;
  align-items: center;
  justify-content: center;
  flex-shrink: 0;
}
.rc-main {
  flex: 1;
  min-width: 0;
}
.rc-name {
  font-size: 14px;
  font-weight: 650;
  display: flex;
  align-items: center;
  gap: 8px;
}
.rc-sub {
  font-size: 14px;
  color: var(--ub-faint);
  margin-top: 4px;
}
.rc-arrow {
  color: var(--ub-border);
}
.rc-intro {
  margin-top: 8px;
  font-size: 14px;
  color: var(--ub-sub);
  line-height: 1.6;
}
.rc-foot {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
  font-size: 14px;
  color: var(--ub-faint);
}
.rc-vis {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--ub-blue);
}
.rc-code {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--ub-warning);
  font-weight: 650;
}
.rc-owner {
  margin-left: auto;
}

.b-sheet-tip {
  font-size: 14px;
  color: var(--ub-faint);
  text-align: center;
  margin: 0 0 16px;
}
.b-sf {
  display: flex;
  flex-direction: column;
  gap: 4px;
  margin-bottom: 16px;
}
.b-sf > span { font-size: var(--ub-text-sm); font-weight: var(--ub-weight-semibold); color: var(--ub-ink); }
.b-vis-row { margin: var(--ub-space-3) 0; }
.b-code-input { height: 56px; font-size: 20px; font-weight: 650; letter-spacing: 3px; text-align: center; text-transform: uppercase; }

/* Unbound B组：页面骨架（规范 §7）——布局差异留本地，颜色/圆角/阴影只引令牌 */
.b-root{background:var(--ub-canvas);color:var(--ub-ink);font-family:var(--ub-font-sans);min-height:100%;}
.b-nav{display:flex;align-items:center;gap:var(--ub-space-3);max-width:1160px;margin-inline:auto;padding:var(--ub-space-5) var(--ub-page-pad) 0;box-sizing:border-box;}
.b-nav-title{flex:1;min-width:0;font-size:var(--ub-text-xl);font-weight:var(--ub-weight-heading);letter-spacing:var(--ub-tracking-tight);line-height:var(--ub-leading-tight);color:var(--ub-ink);overflow-wrap:anywhere;}
.b-nav-sub{font-size:var(--ub-text-sm);color:var(--ub-faint);margin-top:2px;}
.b-nav-actions{display:flex;gap:var(--ub-space-2);}
.b-page{padding-top:var(--ub-space-4);padding-bottom:calc(var(--tabbar-h,0px) + var(--ub-space-8));}
.b-mt8{margin-top:var(--ub-space-2);}
.b-mt16{margin-top:var(--ub-space-4);}
.b-section-title{margin:var(--ub-space-6) 0 var(--ub-space-3);}
.b-danger{color:var(--ub-danger);}
.b-sheet-tip{color:var(--ub-sub);font-size:var(--ub-text-sm);line-height:var(--ub-leading-normal);}
.b-sheet-foot{display:flex;gap:var(--ub-space-3);justify-content:flex-end;flex-wrap:wrap;margin-top:var(--ub-space-5);}
@keyframes ub-b-sheet-in{from{opacity:0;transform:translateY(12px)}to{opacity:1;transform:none}}
.b-root :is(a,button,input,textarea,select,[tabindex]):focus-visible{outline:2px solid var(--ub-focus);outline-offset:3px;}
.b-root :is(button,a,[role='button']){-webkit-tap-highlight-color:transparent;}
.b-root input[type='checkbox'],.b-root input[type='radio']{width:20px;height:20px;accent-color:var(--ub-blue);flex-shrink:0;}
@media (max-width:720px){.b-nav{padding-inline:var(--ub-space-4);}.b-sheet{padding:var(--ub-space-5);border-radius:var(--ub-radius-xl);}}
@media (prefers-reduced-motion:reduce){.b-root :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
</style>
