<script setup>
import { computed, ref } from 'vue'
import { commerceApi as api } from '../api'
import { useToast } from '../composables/useToast'
const props = defineProps({ orderNo: { type: String, required: true } })
const emit = defineEmits(['submitted'])
const { toast } = useToast()
const quote = ref(null),
  amount = ref(''),
  units = ref(''),
  reason = ref(''),
  busy = ref(false),
  sent = ref(false),
  agreed = ref(false)
const cents = computed(() => {
  if (!/^\d{1,9}(?:\.\d{1,2})?$/.test(amount.value)) return null
  const [whole, fraction = ''] = amount.value.split('.')
  return Number(whole) * 100 + Number(fraction.padEnd(2, '0'))
})
const full = computed(() => cents.value === quote.value?.remaining_cents)
const quantity = computed(() =>
  full.value ? quote.value.remaining_units : /^\d+$/.test(units.value) ? Number(units.value) : null,
)
const valid = computed(
  () =>
    quote.value &&
    cents.value > 0 &&
    cents.value <= quote.value.remaining_cents &&
    Number.isSafeInteger(quantity.value) &&
    quantity.value >= 0 &&
    quantity.value <= quote.value.remaining_units &&
    reason.value.trim().length >= 2,
)
async function preview() {
  busy.value = true
  try {
    const result = await api.refundPreview(props.orderNo)
    quote.value = result
    amount.value = (result.remaining_cents / 100).toFixed(2)
    units.value = ''
    agreed.value = false
  } catch (e) {
    toast(e.message)
  } finally {
    busy.value = false
  }
}
async function send() {
  if (!valid.value || !agreed.value || busy.value || sent.value) return
  busy.value = true
  try {
    const result = await api.refund(props.orderNo, reason.value.trim(), cents.value, quantity.value)
    sent.value = true
    toast('申请已提交 ' + result.refund_no)
    emit('submitted')
  } catch (e) {
    toast(e.message)
    agreed.value = false
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <div class="refund-form">
    <p v-if="sent">申请已提交，等待审核。</p>
    <button v-else-if="!quote" type="button" :disabled="busy" @click="preview">
      查看本单退款额度与权益
    </button>
    <form v-else @submit.prevent="send">
      <fieldset :disabled="busy">
        <p>
          本单剩余实付 ¥{{ (quote.remaining_cents / 100).toFixed(2) }} · 未冲正权益
          {{ quote.remaining_units }} {{ quote.kind === 'token' ? 'Token' : '会员天数' }}
        </p>
        <p v-if="quote.kind === 'token'">
          原购买包当前可用
          {{
            quote.available_units ?? '待核'
          }}
          Token。审核通过后只冻结本包的约定数量，渠道确认成功后收回，确认失败后解冻。
        </p>
        <p>
          退款须经审核。部分退款请按与客服确认的方案填写金额和收回数量。已使用的权益可能需要人工处理。
        </p>
        <label
          >申请退款金额（元）<input
            v-model.trim="amount"
            inputmode="decimal"
            @input="agreed = false"
            required
        /></label>
        <label v-if="!full"
          >约定收回{{ quote.kind === 'token' ? ' Token' : '会员天数'
          }}<input v-model.trim="units" inputmode="numeric" @input="agreed = false" required
        /></label>
        <label>申请原因<textarea v-model="reason" minlength="2" maxlength="300" required /></label>
        <p v-if="!valid">请在本单余额范围内填写金额、权益数量及至少两个字的原因。</p>
        <label v-else
          ><input type="checkbox" v-model="agreed" />我确认申请退回 ¥{{
            (cents / 100).toFixed(2)
          }}，收回 {{ quantity }} {{ quote.kind === 'token' ? 'Token' : '天会员' }}</label
        >
        <button :disabled="!valid || !agreed" type="submit">提交退款申请</button>
      </fieldset>
    </form>
  </div>
</template>
<style scoped>
fieldset {
  border: 0;
  padding: 0;
  margin: 0;
  min-width: 0;
}
input:not([type='checkbox']),
textarea {
  display: block;
  width: 100%;
  max-width: 100%;
  padding: 0.55rem;
  box-sizing: border-box;
  border-radius: 0.55rem;
  border: 1px solid var(--line, #ddd);
  background: transparent;
  color: inherit;
}
label,
p {
  display: block;
  font-size: 0.87rem;
  line-height: 1.6;
  margin: 0.6rem 0;
}
button {
  border: 1px solid var(--line, #ccc);
  border-radius: 0.6rem;
  background: transparent;
  color: inherit;
  padding: 0.65rem 1rem;
  cursor: pointer;
}
button:disabled {
  opacity: 0.55;
}
</style>
