<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Star, Gift, Pencil, Trash2, Plus, X } from 'lucide-vue-next'
import { http } from '../api/http'
import { useToast } from '../composables/useToast'
import { askConfirm } from '../composables/useConfirm'

const router = useRouter()
const { toast } = useToast()

const stars = ref(null)
const rewards = ref([])
const redemptions = ref([])
const loading = ref(true)
const form = ref(null)
const editingId = ref(null)
const redeemingId = ref(null)

const SOURCE_LABELS = {
  focus: '专注会话',
  task: '完成任务',
  checkin: '每日打卡',
  paper: '套卷得分',
  review: '专注复盘',
}

const officialRewards = computed(() => rewards.value.filter((r) => r.official))
const customRewards = computed(() => rewards.value.filter((r) => !r.official))
const balance = computed(() => stars.value?.balance ?? null)

async function loadAll() {
  loading.value = true
  try {
    const [starsRes, rewardsRes, redemptionsRes] = await Promise.all([
      http.get('/v3/stars'),
      http.get('/v3/rewards'),
      http.get('/v3/redemptions'),
    ])
    stars.value = starsRes
    rewards.value = rewardsRes
    redemptions.value = redemptionsRes
  } catch (e) {
    toast(e.message || '加载失败')
  } finally {
    loading.value = false
  }
}

onMounted(loadAll)

function sourceLabel(source) {
  return SOURCE_LABELS[source] || source
}

function startCreate() {
  editingId.value = null
  form.value = { title: '', cost: '' }
}

function startEdit(reward) {
  editingId.value = reward.id
  form.value = { title: reward.title, cost: reward.cost }
}

async function saveCustom() {
  const title = (form.value?.title || '').trim()
  const cost = Number(form.value?.cost)
  if (!title) return toast('请填写奖励名称')
  if (!Number.isInteger(cost) || cost < 1) return toast('所需星光须为大于 0 的整数')
  try {
    if (editingId.value) {
      await http.put(`/v3/rewards/${editingId.value}`, { title, cost })
      toast('已保存自定义奖励')
    } else {
      await http.post('/v3/rewards', { title, cost })
      toast('已添加自定义奖励')
    }
    form.value = null
    editingId.value = null
    rewards.value = await http.get('/v3/rewards')
  } catch (e) {
    toast(e.message || '保存失败')
  }
}

async function removeCustom(reward) {
  if (!(await askConfirm(`删除自定义奖励「${reward.title}」？`))) return
  try {
    await http.del(`/v3/rewards/${reward.id}`)
    rewards.value = rewards.value.filter((r) => r.id !== reward.id)
    toast('已删除')
  } catch (e) {
    toast(e.message || '删除失败')
  }
}

async function redeem(reward) {
  if (redeemingId.value) return
  redeemingId.value = reward.id
  try {
    const res = await http.post(`/v3/rewards/${reward.id}/redeem`, {})
    if (stars.value) stars.value.balance = res.balance
    redemptions.value.unshift({
      id: res.id,
      reward_id: res.reward_id,
      reward_title: res.reward_title,
      cost: res.cost,
      created_at: res.created_at,
    })
    toast(`已兑换「${reward.title}」，剩余 ${res.balance} 星光`)
  } catch (e) {
    // 余额不足时后端返回 400 且不扣款：只提示，不改余额、不记兑换。
    toast(e.message || '兑换失败')
  } finally {
    redeemingId.value = null
  }
}

function fmtDate(value) {
  if (!value) return ''
  return String(value).slice(0, 10)
}
function clearForm() {
  form.value = null
  editingId.value = null
}
</script>

<template>
  <div class="ub-page ub-page--narrow c-shell rw-shell">
    <div class="ub-page-head c-nav rw-nav">
      <button class="ub-icon-btn" @click="router.back()"><ArrowLeft :size="20" /></button>
      <div>
        <div class="c-nav-title">星光奖励商店</div>
        <div class="ub-subtitle c-nav-sub">星光只来自真实学习行为，兑换后从余额扣除</div>
      </div>
    </div>

    <div class="c-body ub-arrive rw-page">
      <section class="ub-card rw-balance-card">
        <div class="rw-balance-head">
          <span class="rw-star-ic"><Star :size="20" /></span>
          <div>
            <div class="rw-balance-label">当前可用星光</div>
            <div class="rw-balance-num ub-num">
              {{ loading ? '…' : (balance ?? '—') }}<small>星光</small>
            </div>
          </div>
        </div>
        <p class="rw-balance-note">余额与流水均来自接口返回的真实累计，不含任何演示数字。</p>
        <div v-if="stars?.rules" class="rw-rules">
          <span v-for="(amount, source) in stars.rules" :key="source" class="ub-tag rw-rule">
            {{ sourceLabel(source) }} +{{ amount }}
          </span>
        </div>
        <div v-if="stars?.events?.length" class="rw-events">
          <div class="rw-sec-title">最近流水</div>
          <div v-for="ev in stars.events" :key="ev.id" class="rw-event">
            <span>{{ sourceLabel(ev.source) }}</span>
            <strong>+{{ ev.amount }} 星光</strong>
            <em>{{ fmtDate(ev.created_at) }}</em>
          </div>
        </div>
        <div v-else-if="!loading" class="rw-empty-note">
          暂无星光流水，完成一次专注或任务后这里会记上一笔。
        </div>
      </section>

      <section class="ub-card">
        <div class="rw-sec-head">
          <div>
            <div class="rw-sec-title">官方奖励</div>
            <div class="rw-sec-sub">首次访问时由后端懒加载生成，共 5 项。</div>
          </div>
        </div>
        <div v-if="officialRewards.length" class="rw-grid">
          <div v-for="reward in officialRewards" :key="reward.id" class="rw-item">
            <span class="rw-item-ic"><Gift :size="17" /></span>
            <div class="rw-item-main">
              <strong>{{ reward.title }}</strong>
              <span>{{ reward.cost }} 星光</span>
            </div>
            <button
              class="ub-btn ub-btn--primary-grad ub-btn--sm rw-redeem"
              :disabled="redeemingId === reward.id"
              @click="redeem(reward)"
            >
              {{ redeemingId === reward.id ? '兑换中…' : '兑换' }}
            </button>
            <div v-if="balance !== null && balance < reward.cost" class="rw-short">
              还差 {{ reward.cost - balance }} 星光
            </div>
          </div>
        </div>
        <div v-else class="rw-empty-note">{{ loading ? '加载中…' : '暂无官方奖励' }}</div>
      </section>

      <section class="ub-card">
        <div class="rw-sec-head">
          <div>
            <div class="rw-sec-title">我的自定义奖励</div>
            <div class="rw-sec-sub">只改、只删自己的奖励，官方奖励不可改。</div>
          </div>
          <button v-if="!form" class="ub-btn ub-btn--secondary ub-btn--sm" @click="startCreate">
            <Plus :size="14" />新建奖励
          </button>
        </div>
        <form v-if="form" class="rw-custom-form" @submit.prevent="saveCustom">
          <label class="rw-field">
            <span>奖励标题</span>
            <input
              v-model="form.title"
              class="ub-input"
              maxlength="200"
              placeholder="如：奖励自己一杯奶茶"
            />
          </label>
          <label class="rw-field">
            <span>所需星光</span>
            <input
              v-model="form.cost"
              type="number"
              min="1"
              class="ub-input"
              placeholder="如：80"
            />
          </label>
          <div class="rw-form-actions">
            <button
              type="button"
              class="ub-btn ub-btn--primary-grad ub-btn--sm"
              @click="saveCustom"
            >
              {{ editingId ? '保存修改' : '添加奖励' }}
            </button>
            <button type="button" class="ub-btn ub-btn--ghost ub-btn--sm" @click="clearForm">
              <X :size="14" />取消
            </button>
          </div>
        </form>
        <div v-if="customRewards.length" class="rw-grid">
          <div v-for="reward in customRewards" :key="reward.id" class="rw-item">
            <span class="rw-item-ic"><Gift :size="17" /></span>
            <div class="rw-item-main">
              <strong>{{ reward.title }}</strong>
              <span>{{ reward.cost }} 星光</span>
            </div>
            <button
              class="ub-btn ub-btn--primary-grad ub-btn--sm rw-redeem"
              :disabled="redeemingId === reward.id"
              @click="redeem(reward)"
            >
              {{ redeemingId === reward.id ? '兑换中…' : '兑换' }}
            </button>
            <div class="rw-item-ops">
              <button class="rw-act" @click="startEdit(reward)"><Pencil :size="13" />改</button>
              <button class="rw-act danger" @click="removeCustom(reward)">
                <Trash2 :size="13" />删
              </button>
            </div>
            <div v-if="balance !== null && balance < reward.cost" class="rw-short">
              还差 {{ reward.cost - balance }} 星光
            </div>
          </div>
        </div>
        <div v-else-if="!form" class="rw-empty-note">
          还没有自定义奖励，定一个自己想要的小奖励吧。
        </div>
      </section>

      <section class="ub-card">
        <div class="rw-sec-title">兑换记录</div>
        <div v-if="redemptions.length" class="rw-events">
          <div v-for="rec in redemptions" :key="rec.id" class="rw-event">
            <span>{{ rec.reward_title }}</span>
            <strong>−{{ rec.cost }} 星光</strong>
            <em>{{ fmtDate(rec.created_at) }}</em>
          </div>
        </div>
        <div v-else class="rw-empty-note">还没有兑换记录。</div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.rw-shell {
  min-width: 0;
}
.rw-page {
  max-width: 960px;
  margin: 0 auto;
  display: grid;
  gap: 18px;
}
.rw-balance-card {
  padding: 24px;
  box-shadow: var(--ub-shadow-raised);
}
.rw-balance-head {
  display: flex;
  align-items: center;
  gap: 14px;
}
.rw-star-ic {
  width: 46px;
  height: 46px;
  border-radius: 14px;
  background: var(--ub-surface);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.rw-balance-label {
  font-size: 12px;
  opacity: 0.85;
}
.rw-balance-num {
  font-size: 34px;
  line-height: 40px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
}
.rw-balance-num small {
  font-size: 13px;
  font-weight: 600;
  margin-left: 6px;
  opacity: 0.85;
}
.rw-balance-note {
  margin: 12px 0 0;
  font-size: 12px;
  line-height: 1.6;
  opacity: 0.85;
}
.rw-rules {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 12px;
}
.rw-rule {
  font-size: 12px;
  background: var(--ub-surface);
  border-radius: 999px;
  padding: 4px 10px;
}
.rw-events {
  margin-top: 14px;
  border-top: 1px solid var(--ub-surface);
  padding-top: 10px;
  display: grid;
  gap: 2px;
}

.rw-event {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 7px 0;
  font-size: 13px;
}
.rw-event span {
  flex: 1;
  min-width: 0;
}
.rw-event strong {
  font-variant-numeric: tabular-nums;
}
.rw-event em {
  font-style: normal;
  font-size: 12px;
  opacity: 0.75;
}
.ub-card:not(.rw-balance-card) .rw-event {
  border-bottom: 1px solid var(--ub-hairline);
}
.ub-card:not(.rw-balance-card) .rw-event:last-child {
  border-bottom: none;
}
.ub-card:not(.rw-balance-card) .rw-event em {
  color: var(--ub-faint);
}
.rw-empty-note {
  margin-top: 10px;
  font-size: 12px;
  line-height: 1.7;
  color: var(--ub-faint);
}

.rw-sec-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 12px;
}
.rw-sec-title {
  font-size: 15px;
  font-weight: 800;
}
.rw-sec-sub {
  font-size: 12px;
  line-height: 1.6;
  color: var(--ub-faint);
  margin-top: 3px;
}
.rw-grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
  margin-top: 14px;
}
.rw-item {
  display: flex;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  border: 1px solid var(--ub-hairline);
  border-radius: 14px;
  padding: 12px;
}
.rw-item-ic {
  width: 34px;
  height: 34px;
  border-radius: 10px;
  background: var(--ub-blue-soft);
  color: var(--ub-blue);
  display: grid;
  place-items: center;
  flex-shrink: 0;
}
.rw-item-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}
.rw-item-main strong {
  font-size: 14px;
}
.rw-item-main span {
  font-size: 12px;
  color: var(--ub-faint);
  font-variant-numeric: tabular-nums;
}
.rw-redeem {
  flex-shrink: 0;
}
.rw-short {
  width: 100%;
  font-size: 11px;
  color: var(--ub-danger);
}
.rw-item-ops {
  display: flex;
  gap: 2px;
  flex-shrink: 0;
}
.rw-act {
  border: none;
  background: transparent;
  color: var(--ub-blue);
  font-size: 12px;
  padding: 5px 4px;
  display: inline-flex;
  align-items: center;
  gap: 2px;
  cursor: pointer;
}
.rw-act.danger {
  color: var(--ub-danger);
}
.rw-custom-form {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 140px auto;
  gap: 10px;
  align-items: end;
  margin-top: 14px;
  padding: 14px;
  border: 1px dashed var(--ub-hairline);
  border-radius: 14px;
}
.rw-field > span {
  display: block;
  margin-bottom: 6px;
  font-size: 13px;
  color: var(--ub-sub);
}
.rw-form-actions {
  display: flex;
  gap: 8px;
}
@media (max-width: 760px) {
  .rw-grid {
    grid-template-columns: 1fr;
  }
  .rw-custom-form {
    grid-template-columns: 1fr;
  }
  .rw-balance-num {
    font-size: 28px;
    line-height: 34px;
  }
}

/* Unbound C 组：页面骨架（规范 §7） */
.c-shell {
  padding-bottom: calc(var(--tabbar-h) + 42px + env(safe-area-inset-bottom));
}
.c-nav {
  justify-content: flex-start;
}
.c-nav-title {
  font-size: clamp(20px, 2.6vw, 26px);
  font-weight: 650;
  letter-spacing: -0.02em;
  line-height: 1.25;
  color: var(--ub-ink);
}
.c-nav .c-nav-sub {
  margin-top: 2px;
  font-size: var(--ub-text-sm);
}
.c-shell :is(button, a, input, select, textarea, [tabindex]):focus-visible {
  outline: 2px solid var(--ub-focus);
  outline-offset: 3px;
}
@media (prefers-reduced-motion: reduce) {
  .c-shell :where(*, *::before, *::after) {
    animation: none !important;
    transition: none !important;
  }
}

.c-shell .c-nav,
.c-shell .c-body {
  width: 100%;
  max-width: 960px;
  margin-inline: auto;
}
.rw-star-ic {
  background: var(--ub-blue-soft);
  color: var(--ub-link);
  border-radius: 14px;
}
.rw-balance-label {
  color: var(--ub-sub);
  font-size: 13px;
  font-weight: 600;
  opacity: 1;
}
.rw-balance-num {
  color: var(--ub-ink);
  font-size: 36px;
  font-weight: 650;
  letter-spacing: -0.03em;
}
.rw-balance-num small {
  color: var(--ub-sub);
  opacity: 1;
}
.rw-balance-note {
  color: var(--ub-sub);
  font-size: 13px;
  opacity: 1;
}
.rw-rule {
  background: var(--ub-surface-soft);
  color: var(--ub-sub);
}
.rw-events {
  border-top-color: var(--ub-hairline);
}
.rw-event {
  color: var(--ub-ink);
}
.rw-event em {
  color: var(--ub-faint);
  opacity: 1;
  font-variant-numeric: tabular-nums;
}
.ub-card:not(.rw-balance-card) .rw-event {
  border-bottom-color: var(--ub-hairline);
}
.rw-empty-note {
  color: var(--ub-faint);
  font-size: 13px;
}
.rw-sec-title {
  font-size: 16px;
  font-weight: 650;
  color: var(--ub-ink);
}
.rw-sec-sub {
  color: var(--ub-faint);
  font-size: 13px;
}
.rw-item {
  border-color: var(--ub-hairline);
  background: var(--ub-surface);
  border-radius: 16px;
  padding: 14px;
}
.rw-item-ic {
  background: var(--ub-blue-soft);
  color: var(--ub-link);
}
.rw-item-main strong {
  font-size: 15px;
  font-weight: 650;
  color: var(--ub-ink);
}
.rw-item-main span {
  color: var(--ub-faint);
}
.rw-short {
  color: var(--ub-danger);
  font-size: 12px;
}
.rw-act {
  min-height: 44px;
  padding-inline: 8px;
  color: var(--ub-link);
  font-size: 13px;
  font-weight: 600;
  border-radius: 8px;
}
.rw-act.danger {
  color: var(--ub-danger);
}
.rw-custom-form {
  border-color: var(--ub-hairline);
  background: var(--ub-canvas);
  border-radius: 16px;
}
.rw-field > span {
  color: var(--ub-sub);
  font-weight: 600;
}
</style>
