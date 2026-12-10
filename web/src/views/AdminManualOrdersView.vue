<script setup>
import './admin-unbound.css'
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ArrowLeft, Gift, RefreshCw, UserPlus } from 'lucide-vue-next'
import { adminApi, adminCommerceApi } from '../api'
import BlobImage from '../components/BlobImage.vue'
import { useToast } from '../composables/useToast'

const router = useRouter()
const { toast } = useToast()
const loading = ref(true)
const orders = ref([])
const members = ref([])
const products = ref([])
const status = ref('')
const selected = ref(null)
const note = ref('')
const busy = ref(false)
const gift = ref({ user_id: '', sku: '', note: '管理员赠送' })

const STATUS = {
  awaiting_contact: '待联系',
  awaiting_payment: '待付款',
  awaiting_review: '待审核',
  confirmed: '已确认收款',
  fulfilled: '已履约',
  rejected: '审核驳回',
  cancelled: '已取消',
  closed: '已关闭',
  refunding: '退款处理中',
  refunded: '已退款',
}
const statusOptions = Object.entries(STATUS)
const membershipProducts = computed(() => products.value.filter((p) => p.active))

function fmt(cents) {
  return `¥${(Number(cents || 0) / 100).toFixed(2)}`
}

async function load() {
  loading.value = true
  try {
    const [list, memberList, productList] = await Promise.all([
      adminCommerceApi.manualOrders(status.value),
      adminApi.members(),
      adminCommerceApi.products(),
    ])
    orders.value = list
    members.value = memberList
    products.value = productList
  } catch (e) {
    toast(e.message)
  } finally {
    loading.value = false
  }
}

async function select(item) {
  try {
    selected.value = await adminCommerceApi.manualOrder(item.order_no)
    note.value = ''
  } catch (e) {
    toast(e.message)
  }
}

async function act(action) {
  if (busy.value || !selected.value) return
  busy.value = true
  try {
    selected.value = await adminCommerceApi.transitionManual(
      selected.value.order_no,
      action,
      note.value.trim(),
    )
    toast('操作成功')
    note.value = ''
    await load()
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}

async function sendGift() {
  if (busy.value) return
  if (!gift.value.user_id || !gift.value.sku) {
    toast('请选择用户和商品')
    return
  }
  busy.value = true
  try {
    await adminCommerceApi.giftManual({
      user_id: Number(gift.value.user_id),
      sku: gift.value.sku,
      note: gift.value.note || '管理员赠送',
    })
    toast('已赠送并履约，金额为 0，不计入营业收入')
    gift.value = { user_id: '', sku: '', note: '管理员赠送' }
    await load()
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}

onMounted(load)
</script>

<template>
  <div class="ub-studio ub-page ub-admin">
    <div class="nav">
      <button class="back ub-icon-btn" @click="router.push('/admin/commerce')"><ArrowLeft :size="20" /></button>
      <div class="nav-title">人工订单</div>
      <button class="back ub-icon-btn" @click="load"><RefreshCw :size="18" /></button>
    </div>

    <div class="page">
      <div class="toolbar">
        <select v-model="status" @change="load">
          <option value="">全部状态</option>
          <option v-for="[value, label] in statusOptions" :key="value" :value="value">
            {{ label }}
          </option>
        </select>
        <span class="count">共 {{ orders.length }} 笔</span>
      </div>

      <div v-if="loading" class="ub-empty">读取中…</div>
      <div v-else-if="!orders.length" class="ub-empty">没有符合条件的人工订单</div>
      <div v-else class="table">
        <button
          v-for="item in orders"
          :key="item.order_no"
          class="row"
          :class="{ active: selected?.order_no === item.order_no }"
          @click="select(item)"
        >
          <div class="r1">
            <span class="mono">{{ item.order_no }}</span>
            <em :class="item.status">{{ STATUS[item.status] }}</em>
          </div>
          <div class="r2">
            <span>{{ item.user?.nickname || item.user?.email || '用户' }}</span>
            <span>{{ item.product.title }}</span>
            <strong>{{ fmt(item.amount_cents) }}</strong>
            <span class="muted">{{ item.source === 'gift' ? '赠送' : '人工' }}</span>
          </div>
        </button>
      </div>

      <div v-if="selected" class="ub-card detail">
        <div class="detail-head">
          <strong>{{ selected.order_no }}</strong>
          <em :class="selected.status">{{ STATUS[selected.status] }}</em>
        </div>
        <div class="kv">
          <span>用户</span><b>{{ selected.user?.nickname }}（{{ selected.user?.email }}）</b>
        </div>
        <div class="kv">
          <span>商品</span><b>{{ selected.product.title }}</b>
        </div>
        <div class="kv">
          <span>金额</span><b>{{ fmt(selected.amount_cents) }}</b>
        </div>
        <div class="kv">
          <span>下单说明</span><b>{{ selected.buyer_note || '—' }}</b>
        </div>
        <div v-if="selected.proof_note" class="kv">
          <span>凭证说明</span><b>{{ selected.proof_note }}</b>
        </div>
        <div v-if="selected.proof_keys?.length" class="proof-label">已提交付款凭证</div>
        <div v-if="selected.proof_keys?.length" class="proofs">
          <BlobImage
            v-for="key in selected.proof_keys"
            :key="key"
            :src="key"
            alt="付款凭证"
            class="proof"
          />
        </div>
        <textarea
          v-model="note"
          rows="2"
          maxlength="500"
          placeholder="审核备注（驳回/关闭时建议填写原因）"
        />
        <div class="actions">
          <button
            v-if="
              ['awaiting_contact', 'awaiting_payment', 'awaiting_review'].includes(selected.status)
            "
            class="primary ub-btn ub-btn--primary"
            :disabled="busy"
            @click="act('confirm')"
          >
            确认已收款
          </button>
          <button
            v-if="selected.status === 'confirmed'"
            class="primary ub-btn ub-btn--primary"
            :disabled="busy"
            @click="act('fulfill')"
          >
            开通/发放
          </button>
          <button
            v-if="['awaiting_review', 'confirmed'].includes(selected.status)"
            class="ghost ub-btn ub-btn--ghost"
            :disabled="busy"
            @click="act('reject')"
          >
            驳回
          </button>
          <button
            v-if="!['fulfilled', 'refunded', 'closed'].includes(selected.status)"
            class="ghost ub-btn ub-btn--ghost"
            :disabled="busy"
            @click="act('close')"
          >
            关闭
          </button>
          <button
            v-if="selected.status === 'fulfilled'"
            class="danger"
            :disabled="busy"
            @click="act('refund')"
          >
            退款并收回
          </button>
        </div>
        <p class="hint">确认收款是财务事实，不是凭截图自动判定；赠送订单金额为 0，不计收入。</p>
      </div>

      <div class="ub-card gift-card">
        <div class="ub-section-title"><Gift :size="18" />赠送会员 / Token</div>
        <p class="hint">
          赠送会生成 source=gift 的人工订单并直接履约，金额固定为 0；不写入现金流水。
        </p>
        <div class="gift-form">
          <select v-model="gift.user_id">
            <option value="">选择用户</option>
            <option v-for="m in members" :key="m.id" :value="m.id">
              {{ m.nickname }}（{{ m.email }}）
            </option>
          </select>
          <select v-model="gift.sku">
            <option value="">选择商品</option>
            <option v-for="p in membershipProducts" :key="p.sku" :value="p.sku">
              {{ p.title }} · {{ fmt(p.price_cents) }}
            </option>
          </select>
          <input v-model="gift.note" maxlength="500" placeholder="赠送原因" />
          <button class="primary ub-btn ub-btn--primary" :disabled="busy" @click="sendGift">
            <UserPlus :size="15" />赠送并履约
          </button>
        </div>
      </div>
    </div>
  </div>
</template>

<style scoped>
.page {
  max-width: 980px;
  margin: 0 auto;
  padding: 0 16px 30px;
}
.nav {
  position: sticky;
  top: 0;
  z-index: 5;
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: 10px 12px;
  background: var(--ub-canvas);
  border-bottom: 1px solid var(--ub-border);
}
.back {
  border: none;
  background: transparent;
  width: 36px;
  height: 36px;
  display: grid;
  place-items: center;
  cursor: pointer;
}
.nav-title {
  font-weight: 600;
}
.toolbar {
  display: flex;
  align-items: center;
  gap: 10px;
  padding-top: 14px;
}
.toolbar select,
input,
textarea,
select {
  border: 1px solid var(--ub-border);
  border-radius: 8px;
  padding: 8px;
  font: inherit;
  background: var(--ub-canvas);
}
.count {
  font-size: 12px;
  color: var(--ub-sub);
}
.table {
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin-top: 12px;
}
.row {
  text-align: left;
  border: 1px solid var(--ub-border);
  background: var(--ub-surface);
  border-radius: 12px;
  padding: 10px 12px;
  cursor: pointer;
}
.row.active {
  border-color: var(--ub-blue);
}
.r1 {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.mono {
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
  font-size: 12px;
  color: var(--ub-sub);
}
.r1 em,
.detail-head em {
  font-style: normal;
  font-size: 11px;
  padding: 2px 8px;
  border-radius: 999px;
  background: var(--ub-field-soft);
}
.r1 em.fulfilled,
.detail-head em.fulfilled {
  background: var(--ub-success-soft);
  color: var(--ub-success);
}
.r1 em.awaiting_review,
.r1 em.confirmed,
.detail-head em.awaiting_review,
.detail-head em.confirmed {
  background: var(--ub-warning-soft);
  color: var(--ub-warning);
}
.r2 {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  align-items: center;
  font-size: 13px;
  margin-top: 6px;
}
.muted {
  color: var(--ub-sub);
  font-size: 11px;
}
.ub-card {
  border: 1px solid var(--ub-border);
  background: var(--ub-surface);
  border-radius: 14px;
  padding: 14px;
  margin-top: 14px;
}
.detail-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.kv {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  font-size: 13px;
  padding: 5px 0;
}
.kv span {
  color: var(--ub-sub);
}
.proofs {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin: 8px 0;
}
.proof {
  width: 90px;
  height: 90px;
  object-fit: cover;
  border-radius: 8px;
  border: 1px solid var(--ub-border);
}
textarea {
  width: 100%;
  box-sizing: border-box;
  margin-top: 8px;
  resize: vertical;
}
.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-top: 10px;
}
.primary,
.ghost,
.danger {
  border-radius: 9px;
  padding: 8px 14px;
  cursor: pointer;
  display: inline-flex;
  align-items: center;
  gap: 4px;
  border: 1px solid transparent;
}
.primary {
  background: var(--ub-blue);
  color: #fff;
}
.ghost {
  background: transparent;
  border-color: var(--ub-border);
}
.danger {
  background: var(--ub-danger-soft);
  color: var(--ub-danger);
  border-color: var(--ub-danger-soft);
}
.hint {
  font-size: 12px;
  color: var(--ub-sub);
  margin: 8px 0 0;
  line-height: 1.6;
}
.gift-form {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
  gap: 8px;
  margin-top: 10px;
}
.ub-empty {
  padding: 45px 0;
  text-align: center;
  color: var(--ub-sub);
}
</style>

<style scoped>
.ub-studio{min-width:0;}.ub-studio .ub-card{border:1px solid var(--ub-border);border-radius:15px;}.ub-studio :is(button,input,select,textarea,a):focus-visible{outline:2px solid var(--ub-blue);outline-offset:3px;}.ub-studio :is(.primary,.ghost,.danger,.ub-btn--primary,.ub-btn--secondary){min-height:38px;transition:background-color .18s,border-color .18s;}.ub-studio :is(.actions,.end,.row-actions){gap:8px;flex-wrap:wrap;}.ub-studio :is(.form,.form-grid,.grid,.grid2)>*{min-width:0;}@media(max-width:520px){.ub-studio :is(input:not([type=checkbox]):not([type=radio]):not([type=color]):not([type=range]),select,textarea){font-size:16px;max-width:100%;}.ub-studio .ub-card{padding-inline:12px;}}@media(prefers-reduced-motion:reduce){.ub-studio :where(*,*::before,*::after){animation:none!important;transition:none!important;}}
.ub-studio .toolbar{gap:8px;flex-wrap:wrap;}.ub-studio .row{padding-block:12px;}.ub-studio .r1,.ub-studio .r2,.ub-studio .detail-head{gap:8px;flex-wrap:wrap;}.ub-studio .mono{font-variant-numeric:tabular-nums;overflow-wrap:anywhere;}.ub-studio .kv{gap:8px;}.ub-studio .proof{border-radius:10px;max-width:100%;}.ub-studio .gift-form{min-width:0;}.ub-studio .actions .danger{border-color:var(--ub-danger);}
</style>
