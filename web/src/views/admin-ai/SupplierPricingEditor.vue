<script setup>
import { ref } from 'vue'
import AiDialog from './AiDialog.vue'
import {
  blankTier,
  fieldsForBasis,
  pricingBases,
  pricingForm,
  pricingPayload,
} from './supplierPricing'

const props = defineProps({ model: Object, busy: Boolean, error: String })
const emit = defineEmits(['dismiss', 'save'])
const draft = ref(pricingForm(props.model.supplier_pricing_draft))
const validation = ref('')
const confirmClear = ref(false)

function submit() {
  validation.value = ''
  let payload
  try {
    payload = pricingPayload(draft.value)
  } catch (cause) {
    validation.value = cause.message
    return
  }
  emit('save', payload)
}

function clearDraft() {
  validation.value = ''
  emit('save', null)
}
</script>

<template>
  <AiDialog
    title="供应商价目草稿"
    :busy="busy"
    :error="validation || error"
    @dismiss="emit('dismiss')"
  >
    <form class="ai-form" @submit.prevent="submit">
      <p class="ai-note">
        {{ model.name }}。用于记录候选价目，探测预算和正式结算继续使用各自的费率配置。
      </p>
      <div class="ai-rate-fields">
        <label
          >计价方式<select v-model="draft.basis" name="pricing_basis">
            <option v-for="(label, value) in pricingBases" :key="value" :value="value">
              {{ label }}
            </option>
          </select></label
        >
        <label
          >计价单位<select v-model="draft.priceUnit" name="pricing_unit">
            <option value="currency">货币</option>
            <option value="platform_credit">站内额度</option>
          </select></label
        >
        <label v-if="draft.priceUnit === 'currency'"
          >币种<input v-model.trim="draft.currency" maxlength="3" name="pricing_currency" required
        /></label>
      </div>
      <div v-if="draft.priceUnit === 'platform_credit'" class="ai-rate-fields">
        <label
          >换算币种<input
            v-model.trim="draft.conversionCurrency"
            maxlength="3"
            name="conversion_currency"
        /></label>
        <label
          >每额度换算金额<input
            v-model.trim="draft.currencyPerCredit"
            inputmode="decimal"
            name="currency_per_credit"
        /></label>
      </div>
      <fieldset v-for="(tier, i) in draft.tiers" :key="i" class="ai-fieldset ai-pricing-tier">
        <legend>第 {{ i + 1 }} 档</legend>
        <label
          >适用条件<input
            v-model.trim="tier.condition"
            name="condition"
            maxlength="200"
            :required="draft.tiers.length > 1"
        /></label>
        <div class="ai-rate-fields">
          <label v-for="[key, label] in fieldsForBasis(draft.basis)" :key="key">
            {{ label
            }}<input
              v-model.trim="tier[key]"
              :name="key"
              inputmode="decimal"
              :required="!key.startsWith('cache_')"
            />
          </label>
        </div>
        <button
          v-if="draft.tiers.length > 1"
          type="button"
          class="ai-link"
          :disabled="busy"
          @click="draft.tiers.splice(i, 1)"
        >
          删除此档
        </button>
      </fieldset>
      <button
        type="button"
        class="ub-btn ub-btn--secondary ub-btn--sm"
        :disabled="busy || draft.tiers.length >= 12"
        @click="draft.tiers.push(blankTier())"
      >
        添加档位
      </button>
      <div class="ai-rate-fields">
        <label>分组<input v-model.trim="draft.group" name="pricing_group" maxlength="100" /></label>
        <label
          >分组倍率<input
            v-model.trim="draft.groupMultiplier"
            name="group_multiplier"
            inputmode="decimal"
        /></label>
      </div>
      <label
        >报价来源<input v-model.trim="draft.source" name="pricing_source" maxlength="350"
      /></label>
      <div v-if="confirmClear" class="ai-notice">
        <span>清除保存的供应商价目草稿？</span>
        <button
          type="button"
          class="ub-btn ub-btn--secondary ub-btn--sm"
          :disabled="busy"
          @click="confirmClear = false"
        >
          取消清除
        </button>
        <button type="button" class="ub-btn ub-btn--danger ub-btn--sm" :disabled="busy" @click="clearDraft">
          确认清除
        </button>
      </div>
      <div class="ai-actions ai-dialog-actions">
        <button
          v-if="model.supplier_pricing_draft && !confirmClear"
          type="button"
          class="ai-link"
          :disabled="busy"
          @click="confirmClear = true"
        >
          清除草稿
        </button>
        <button
          type="button"
          class="ub-btn ub-btn--secondary ub-btn--sm"
          :disabled="busy"
          @click="emit('dismiss')"
        >
          取消
        </button>
        <button class="ub-btn ub-btn--primary ub-btn--sm" :disabled="busy || confirmClear">保存草稿</button>
      </div>
    </form>
  </AiDialog>
</template>
