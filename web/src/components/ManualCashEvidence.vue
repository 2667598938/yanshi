<script setup>
import { computed, ref, watch, onBeforeUnmount } from 'vue'
import { adminCommerceApi } from '../api'
import { askConfirm } from '../composables/useConfirm'

const props = defineProps({ order: { type: Object, required: true }, busy: Boolean })
const emit = defineEmits(['submit', 'verified'])
const channels = { wechat: '微信', alipay: '支付宝', bank: '银行转账', cash: '现金' }
const receipt = ref(null)
const checking = ref(false)
const blocked = ref(true)
const refund = ref(false)
const error = ref('')
const draft = ref({})
const confirmed = computed(() => props.order.status === 'confirmed')
const awaiting = computed(
  () =>
    !props.order.confirmed_at &&
    ['awaiting_contact', 'awaiting_review', 'awaiting_payment'].includes(props.order.status),
)
const action = computed(() =>
  refund.value ? 'recordRefund' : confirmed.value ? 'reconcile' : 'confirm',
)
const locked = computed(() => props.busy || checking.value || blocked.value)
function reset() {
  draft.value = { amount: '', currency: '', channel: '', reference: '', checked: false, note: '' }
  error.value = ''
}
watch(refund, () => {
  reset()
  emit('verified', refund.value ? null : receipt.value?.order_no)
})
let request = 0
onBeforeUnmount(() => {
  request++
})
async function read() {
  const token = ++request
  const order = props.order
  receipt.value = null
  refund.value = false
  checking.value = true
  blocked.value = true
  emit('verified', null)
  reset()
  try {
    const row = await adminCommerceApi.cashReceipt(order.order_no)
    if (token !== request) return
    if (
      row?.order_no !== order.order_no ||
      row.status !== order.status ||
      row.amount_cents !== order.amount_cents ||
      row.currency !== order.currency ||
      !row.payment_reference ||
      !Object.hasOwn(channels, row.payment_channel) ||
      !row.confirmed_by ||
      !row.confirmed_at ||
      awaiting.value ||
      (confirmed.value && (row.unfulfilled_refund_reference || order.fulfilled_at))
    )
      throw new Error()
    receipt.value = row
    blocked.value = false
    if (confirmed.value) emit('verified', order.order_no)
  } catch (e) {
    if (token !== request) return
    // 只有回执路由自身的待核结果才允许录入。通用 404、无权限和失联一律停止。
    if (
      e.status === 409 &&
      e.code === 40901 &&
      e.message === '人工收款凭证或权益状态异常，请人工核对' &&
      (awaiting.value || (confirmed.value && order.confirmed_at && !order.fulfilled_at))
    ) {
      blocked.value = false
    } else error.value = '无法核对实收凭证，请刷新页面或联系管理员，暂停操作。'
  } finally {
    if (token === request) checking.value = false
  }
}
watch(() => props.order, read, { immediate: true })
async function submit() {
  if (locked.value || (!awaiting.value && !confirmed.value) || (receipt.value && !refund.value))
    return
  const f = draft.value
  error.value = ''
  if (
    !/^[1-9][0-9]{0,9}$/.test(f.amount) ||
    Number(f.amount) !== props.order.amount_cents ||
    !/^[A-Z]{3}$/.test(f.currency) ||
    f.currency !== props.order.currency
  ) {
    error.value = '金额或币种不符，请暂停操作并人工核对。'
    return
  }
  if (
    !/^[a-zA-Z0-9._:-]{1,80}$/.test(f.reference) ||
    !f.checked ||
    (refund.value ? !f.note.trim() : !Object.hasOwn(channels, f.channel))
  ) {
    error.value = '请核对渠道、流水号和确认项。退款须填写说明。'
    return
  }
  const fields = { amount_cents: Number(f.amount), currency: f.currency }
  if (refund.value) {
    const token = request
    checking.value = true
    const ok = await askConfirm(
      '仅登记已完成的线下全额退款。登记后该订单将停止履约，确认已核实退款？',
      { danger: true, confirmLabel: '登记已退款' },
    )
    if (token !== request) return
    checking.value = false
    if (!ok || locked.value) return
    Object.assign(fields, {
      refund_reference: f.reference,
      note: f.note.trim(),
      refund_completed: true,
    })
  } else Object.assign(fields, { channel: f.channel, reference: f.reference, received: true })
  emit('submit', action.value, fields, props.order.order_no)
}
</script>
<template>
  <section class="cash" aria-label="人工实收核对">
    <p v-if="checking" role="status">正在核对实收凭证…</p>
    <p v-if="receipt">
      实收已登记 · {{ channels[receipt.payment_channel] }} · 流水 {{ receipt.payment_reference }} ·
      经办人 {{ receipt.confirmed_by }}
      <span v-if="receipt.unfulfilled_refund_reference">
        · 已登记线下退款 {{ receipt.unfulfilled_refund_reference }}</span
      >
    </p>
    <p v-if="error" role="alert">{{ error }}</p>
    <button v-if="blocked && !checking" :disabled="busy" @click="read">重新核对实收</button>
    <button v-if="receipt && confirmed" :disabled="locked" @click="refund = !refund">
      {{ refund ? '返回实收凭证' : '登记已完成的线下退款' }}
    </button>
    <form v-if="!blocked && (refund || !receipt)" autocomplete="off" @submit.prevent="submit">
      <fieldset :disabled="locked">
        <legend>
          {{ refund ? '登记线下全额退款' : confirmed ? '补录历史实收凭证' : '登记实收凭证' }}
        </legend>
        <p>
          {{
            refund
              ? '只登记已完成的线下退款，本操作不会转账。'
              : '请从独立的到账记录抄录。未核实到账请勿提交，历史凭证不能覆盖。'
          }}
        </p>
        <label
          >金额（分）<input
            v-model.trim="draft.amount"
            name="amount"
            inputmode="numeric"
            maxlength="10"
            required
        /></label>
        <label
          >币种（三位大写字母）<input
            v-model.trim="draft.currency"
            name="currency"
            maxlength="3"
            autocapitalize="characters"
            required
        /></label>
        <label v-if="!refund"
          >到账渠道<select v-model="draft.channel" name="channel" required>
            <option value="">请选择</option>
            <option v-for="(label, key) in channels" :value="key" :key="key">{{ label }}</option>
          </select></label
        >
        <label
          >{{ refund ? '退款流水号' : '收款流水号'
          }}<input v-model.trim="draft.reference" name="reference" maxlength="80" required
        /></label>
        <label v-if="refund"
          >退款说明<input v-model="draft.note" name="reason" maxlength="500" required
        /></label>
        <label class="check"
          ><input v-model="draft.checked" type="checkbox" required />{{
            refund ? '已独立核实线下全额退款完成' : '已独立核实款项到账'
          }}</label
        >
        <button type="submit">
          {{ refund ? '确认登记退款' : confirmed ? '确认补录实收' : '确认已收款' }}
        </button>
      </fieldset>
    </form>
  </section>
</template>
<style scoped>
.cash {
  display: grid;
  gap: 10px;
  min-width: 0;
  padding-block: 12px;
  overflow-wrap: anywhere;
  font-size: 14px;
}
.cash p {
  margin: 0;
  line-height: 1.6;
}
.cash fieldset {
  display: grid;
  gap: 12px;
  margin: 0;
  padding: 12px;
  min-width: 0;
  border: 1px solid var(--line, #ddd);
  border-radius: 12px;
}
.cash label {
  display: grid;
  gap: 6px;
  min-width: 0;
}
.cash .check {
  display: flex;
  align-items: center;
}
.cash input:not([type='checkbox']),
.cash select,
.cash button {
  min-width: 0;
  width: 100%;
  padding: 9px;
  min-height: 44px;
  border: 1px solid var(--line, #ddd);
  border-radius: 10px;
  background: var(--bg, #fff);
  color: inherit;
  font-size: 16px;
}
.cash button[type='submit'] {
  background: var(--primary, #306455);
  color: white;
}
.cash [role='alert'] {
  color: var(--danger, #b63d37);
}
</style>
