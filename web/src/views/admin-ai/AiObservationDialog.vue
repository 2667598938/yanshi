<script setup>
import { computed } from 'vue'
import AiDialog from './AiDialog.vue'
import { labelFor, money, number, observationStatuses, probeFailure, probeIdentity } from './state'

const props = defineProps({ observation: { type: Object, required: true } })
const emit = defineEmits(['dismiss'])
const failure = computed(() => probeFailure(props.observation))
const usageDetailFields = [
  ['cached_input_tokens', '缓存输入 Token'],
  ['cache_read_input_tokens', '读取缓存 Token'],
  ['cache_creation_input_tokens', '创建缓存 Token'],
  ['reasoning_tokens', '推理 Token'],
]
const detailCounts = computed(() =>
  usageDetailFields
    .map(([key, label]) => ({ key, label, value: props.observation.usage_details?.[key] }))
    .filter(({ value }) => Number.isInteger(value) && value >= 0),
)
</script>

<template>
  <AiDialog title="请求详情" @dismiss="emit('dismiss')">
    <dl class="ai-details">
      <dt>观测 ID</dt>
      <dd>{{ observation.id }}</dd>
      <dt>模型 ID</dt>
      <dd>{{ observation.model_id }}</dd>
      <dt>模型核对</dt>
      <dd class="ai-break">{{ probeIdentity(observation) }}</dd>
      <dt>供应商请求 ID</dt>
      <dd>{{ observation.provider_request_id ?? '未提供' }}</dd>
      <dt>请求状态</dt>
      <dd>{{ labelFor(observationStatuses, observation.status) }}</dd>
      <template v-if="failure"
        ><dt>故障原因</dt>
        <dd>{{ failure }}</dd></template
      >
      <dt>供应商成本</dt>
      <dd>{{ money(observation.cost_minor, observation.currency, '待核') }}</dd>
      <template v-if="observation.statement_entry_id != null">
        <dt>账单明细 ID</dt>
        <dd>{{ observation.statement_entry_id }}</dd>
      </template>
      <dt>估算成本</dt>
      <dd>{{ money(observation.estimated_cost_minor, observation.currency) }}</dd>
      <dt>预算预留</dt>
      <dd>{{ money(observation.reserved_cost_minor, observation.reserved_currency) }}</dd>
      <dt>用量质量</dt>
      <dd>{{ observation.usage_quality ?? '未提供' }}</dd>
      <template v-for="{ key, label, value } in detailCounts" :key="key">
        <dt>{{ label }}</dt>
        <dd>{{ number(value) }}</dd>
      </template>
      <dt>发生时间（UTC）</dt>
      <dd>{{ observation.created_at }}</dd>
    </dl>
    <p v-if="detailCounts.length" class="ai-note">缓存和推理计数是输入、输出用量的细分。</p>
  </AiDialog>
</template>
