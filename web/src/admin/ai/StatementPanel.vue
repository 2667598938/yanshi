<script setup>
import { computed, onMounted, ref } from 'vue'
import { Plus, RefreshCw } from 'lucide-vue-next'
import { aiAdminApi } from '../../features/ai/api/aiAdmin'
import AiDialog from './AiDialog.vue'
import AiFeedback from './AiFeedback.vue'
import AiPager from './AiPager.vue'
import { errorMessage, labelFor, matches, money, statementStatuses, useRequest } from './state'

const props = defineProps({ initialConnectionId: String })
const channels = ref(null)
const connectionId = ref(props.initialConnectionId ?? '')
const selected = computed(() => channels.value?.find(({ id }) => id === connectionId.value))
const page = ref(1)
const cursors = ref([undefined])
const records = ref(null)
const query = ref('')
const status = ref('')
const form = ref(null)
const submitted = ref(null)
const listWarning = ref('')
const { busy, error, success, clear, run } = useRequest()
const references = [
  ['statement_ref', '账单编号'],
  ['line_ref', '账单行编号'],
  ['provider_request_id', '供应商请求 ID'],
]
const rows = computed(() =>
  (records.value?.items ?? []).filter(
    (entry) =>
      (!status.value || entry.status === status.value) &&
      matches(query.value, [
        entry.id,
        entry.statement_ref,
        entry.line_ref,
        entry.provider_request_id,
        entry.attempt_id,
        entry.free_run_id,
        entry.wallet_run_id,
      ]),
  ),
)

async function readPage(destination) {
  const result = await aiAdminApi.statementEntries(connectionId.value, {
    limit: 25,
    before_id: cursors.value[destination - 1],
  })
  records.value = result
  page.value = destination
  cursors.value = cursors.value.slice(0, destination)
  if (result.next_before_id != null) cursors.value.push(result.next_before_id)
}

function resetPage() {
  records.value = null
  cursors.value = [undefined]
  page.value = 1
}

function changeConnection() {
  clear()
  submitted.value = null
  listWarning.value = ''
  query.value = ''
  status.value = ''
  resetPage()
  if (selected.value) run(() => readPage(1))
}

function refresh(destination = page.value) {
  listWarning.value = ''
  return run(async () => {
    if (!channels.value) {
      channels.value = (await aiAdminApi.connections()).items
      if (!selected.value) connectionId.value = ''
    }
    if (selected.value) await readPage(destination)
  })
}
onMounted(() => refresh())

function open() {
  clear()
  form.value = {
    statement_ref: '',
    line_ref: '',
    provider_request_id: '',
    currency: '',
    amount_minor: '',
  }
}

function close() {
  form.value = null
  error.value = ''
}

async function save() {
  if (!selected.value || !form.value) return
  const body = { ...form.value, currency: form.value.currency.trim().toUpperCase() }
  for (const [key, label] of references) {
    body[key] = body[key].trim()
    if (!/^[A-Za-z0-9_.:-]{1,128}$/.test(body[key])) {
      error.value = `${label}须填写 1 至 128 位英文字母、数字、点、下划线、冒号或连字符。`
      return
    }
  }
  if (!/^[A-Z]{3}$/.test(body.currency)) {
    error.value = '币种须为三个英文字母。'
    return
  }
  if (
    !Number.isSafeInteger(body.amount_minor) ||
    body.amount_minor < 0 ||
    body.amount_minor > 1_000_000_000_000
  ) {
    error.value = '账单金额须为 0 至 1,000,000,000,000 之间的整数（最小货币单位）。'
    return
  }
  listWarning.value = ''
  await run(async () => {
    submitted.value = await aiAdminApi.recordStatementEntry(connectionId.value, body)
    close()
    resetPage()
    try {
      await readPage(1)
    } catch (cause) {
      listWarning.value = `账单行已保存，列表刷新失败。 ${errorMessage(cause)}`
    }
  })
}
</script>

<template>
  <div>
    <div class="ai-section-head">
      <h3>供应商账单</h3>
      <div class="ai-actions">
        <button class="btn btn-outline btn-sm" :disabled="busy" @click="refresh()">
          <RefreshCw :size="16" /> 刷新
        </button>
        <button class="btn btn-primary btn-sm" :disabled="busy || !selected" @click="open">
          <Plus :size="16" /> 录入账单明细
        </button>
      </div>
    </div>
    <AiFeedback :busy="busy" :error="form ? '' : error || listWarning" />
    <p v-if="submitted" class="ai-notice" role="status">
      账单明细 {{ submitted.id }} 已记录 · {{ labelFor(statementStatuses, submitted.status) }}
      <template v-if="submitted.attempt_id != null"> · 观测 ID {{ submitted.attempt_id }}</template>
      <template v-if="submitted.free_run_id != null">
        · 免费运行 ID {{ submitted.free_run_id }}</template
      >
      <template v-if="submitted.wallet_run_id != null">
        · 钱包运行 ID {{ submitted.wallet_run_id }}</template
      >
    </p>
    <div class="ai-filters">
      <label
        >账单渠道<select
          v-model="connectionId"
          :disabled="busy || !channels"
          @change="changeConnection"
        >
          <option value="">选择渠道</option>
          <option v-for="channel in channels" :key="channel.id" :value="channel.id">
            {{ channel.name }}{{ channel.enabled ? '' : '（停用）' }}
          </option>
        </select></label
      >
      <template v-if="records">
        <label
          >搜索当前页<input v-model="query" type="search" placeholder="账单、行编号或供应商请求 ID"
        /></label>
        <label
          >对账状态<select v-model="status">
            <option value="">全部状态</option>
            <option v-for="(label, value) in statementStatuses" :key="value" :value="value">
              {{ label }}
            </option>
          </select></label
        >
      </template>
    </div>
    <p v-if="channels && !selected" class="ai-note">
      {{ channels.length ? '请选择要查看账单的渠道。' : '尚无供应商渠道。' }}
    </p>
    <template v-if="records">
      <div
        v-if="rows.length"
        class="ai-table-wrap"
        tabindex="0"
        aria-label="供应商账单表格，可横向滚动"
      >
        <table class="ai-table">
          <thead>
            <tr>
              <th scope="col">录入时间（UTC）</th>
              <th scope="col">账单 / 行编号</th>
              <th scope="col">供应商请求 ID</th>
              <th scope="col">账单金额</th>
              <th scope="col">对账结果</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="entry in rows" :key="entry.id">
              <td>
                <time :datetime="entry.created_at">{{ entry.created_at }}</time>
              </td>
              <td class="ai-break">
                {{ entry.statement_ref }} / {{ entry.line_ref
                }}<small>明细 ID {{ entry.id }}</small>
              </td>
              <td class="ai-break">{{ entry.provider_request_id }}</td>
              <td>{{ money(entry.amount_minor, entry.currency) }}</td>
              <td>
                <span
                  class="ai-chip"
                  :data-active="
                    entry.status === 'matched' || entry.status === 'matched_no_estimate'
                  "
                  >{{ labelFor(statementStatuses, entry.status) }}</span
                >
                <small v-if="entry.attempt_id != null">观测 ID {{ entry.attempt_id }}</small>
                <small v-if="entry.free_run_id != null" class="ai-break"
                  >免费运行 ID {{ entry.free_run_id }}</small
                >
                <small v-if="entry.wallet_run_id != null" class="ai-break"
                  >钱包运行 ID {{ entry.wallet_run_id }}</small
                >
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="ai-empty">
        {{ records.items.length ? '当前页没有符合条件的记录。' : '该渠道暂无账单明细。' }}
      </p>
      <AiPager
        v-if="page > 1 || records.next_before_id != null"
        :page="page"
        :previous="page > 1"
        :next="records.next_before_id != null"
        :busy="busy"
        @move="(step) => refresh(page + step)"
      />
    </template>
    <p class="ai-note ai-footnote">
      每个请求合并录入一条供应商扣费明细。重试时请保持编号和内容一致。对账不会修改用户额度。
    </p>

    <AiDialog v-if="form" title="录入供应商账单" :busy="busy" :error="error" @dismiss="close">
      <form class="ai-form" @submit.prevent="save">
        <p class="ai-note">
          {{ selected.name }} ·
          匹配后更新探测或免费运行的实际成本。超过预留或单次成本上限时，暂停当日后续对应调用。
        </p>
        <label v-for="[name, label] in references" :key="name">
          {{ label
          }}<input
            v-model.trim="form[name]"
            :name="name"
            maxlength="128"
            required
            :readonly="busy"
          />
        </label>
        <label
          >币种<input
            v-model.trim="form.currency"
            name="statement_currency"
            maxlength="3"
            placeholder="CNY"
            required
            :readonly="busy"
        /></label>
        <label
          >金额（最小货币单位）<input
            v-model.number="form.amount_minor"
            name="amount_minor"
            type="number"
            min="0"
            max="1000000000000"
            step="1"
            inputmode="numeric"
            required
            :readonly="busy"
        /></label>
        <div class="ai-actions ai-dialog-actions">
          <button type="button" class="btn btn-outline btn-sm" :disabled="busy" @click="close">
            取消
          </button>
          <button class="btn btn-primary btn-sm" :disabled="busy">确认录入</button>
        </div>
      </form>
    </AiDialog>
  </div>
</template>
