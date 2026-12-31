<script setup>
import { computed, ref, onBeforeUnmount } from 'vue'
import { storeToRefs } from 'pinia'
import { useWalletGrantStore } from '../../stores/walletGrant'
import { fmtDateTime } from '../../utils/time'
import { bucketDeadline } from '../../utils/creditTerms'
import { aiAdminApi } from '../../api/aiAdmin'
import AiDialog from './AiDialog.vue'
import AiFeedback from './AiFeedback.vue'
import AiPager from './AiPager.vue'
import { errorMessage, labelFor, money, number, statementStatuses, useRequest } from './state'

const scopes = { general: '通用', local_only: '仅本地' }
const usageQuality = { exact: '已核验', unknown: '待核', not_dispatched: '未向供应商发送' }
const runStates = {
  reserved: '已预占',
  succeeded: '已结算',
  failed: '失败',
  canceled: '已取消',
  expired: '已过期',
}
const { pending: lockedGrant, sending } = storeToRefs(useWalletGrantStore())
const user = ref(lockedGrant.value ? String(lockedGrant.value.user_id) : '')
const selectedUser = ref(user.value || null)
let mounted = true
onBeforeUnmount(() => {
  mounted = false
})
const bucketPage = ref(null)
const cursors = ref([0])
const page = ref(1)
const runId = ref('')
const receipt = ref(null)
const grantOpen = ref(false)
const grantDraft = ref(null)
const refreshError = ref('')
const { busy, error, success, clear, run } = useRequest()

const localExpiry = computed(() => {
  const expiry = grantDraft.value?.expiresAt
  return expiry ? fmtDateTime(expiry + 'Z') : ''
})

async function fetchBuckets(userId, cursor = 0, destination = 1) {
  const result = await aiAdminApi.walletBuckets({ user_id: userId, after_id: cursor, limit: 25 })
  bucketPage.value = result
  selectedUser.value = userId
  page.value = destination
  cursors.value = cursors.value.slice(0, destination)
  if (result.next_after_id != null) cursors.value.push(result.next_after_id)
}

async function searchUser() {
  const id = user.value.trim()
  if (lockedGrant.value) {
    error.value = '请先重试上一笔状态未知的额度发放。'
    return
  }
  clear()
  refreshError.value = ''
  if (!/^[1-9]\d*$/.test(id) || !Number.isSafeInteger(Number(id))) {
    error.value = '请输入有效的数字用户 ID。'
    return
  }
  selectedUser.value = null
  bucketPage.value = null
  grantDraft.value = null
  cursors.value = [0]
  await run(() => fetchBuckets(id))
}

function move(step) {
  const destination = page.value + step
  return run(() => fetchBuckets(selectedUser.value, cursors.value[destination - 1], destination))
}

async function searchRun() {
  const id = runId.value.trim()
  clear()
  receipt.value = null
  if (!/^[a-f\d]{8}-[a-f\d]{4}-4[a-f\d]{3}-[89ab][a-f\d]{3}-[a-f\d]{12}$/i.test(id)) {
    error.value = '请输入有效的生成记录 ID。'
    return
  }
  await run(async () => {
    receipt.value = await aiAdminApi.walletRun(id)
  })
}

function openGrant() {
  clear()
  if (lockedGrant.value) {
    const payload = lockedGrant.value
    grantDraft.value = {
      key: payload.grant_key,
      units: payload.units,
      scope: payload.scope,
      expiresAt: payload.expires_at.replace(/(\.000)?Z$/, ''),
    }
  } else {
    grantDraft.value = { units: '', expiresAt: '', scope: 'general', key: crypto.randomUUID() }
  }
  grantOpen.value = true
}

function closeGrant() {
  grantOpen.value = false
  if (!lockedGrant.value) grantDraft.value = null
  clear()
}

async function submitGrant() {
  if (busy.value || sending.value) return
  refreshError.value = ''
  if (!lockedGrant.value) {
    const draft = grantDraft.value
    if (!/^[A-Za-z0-9._:-]{1,80}$/.test(draft.key)) {
      error.value = '发放键须为 1 至 80 位字母、数字、点号、下划线、冒号或连字符。'
      return
    }
    const expiry = draft.expiresAt ? new Date(`${draft.expiresAt}Z`) : null
    if (!Number.isInteger(draft.units) || draft.units < 1 || draft.units > 1_000_000) {
      error.value = '请填写 1 至 1,000,000 之间的整数额度。'
      return
    }
    if (!expiry || !Number.isFinite(expiry.getTime()) || expiry.getTime() <= Date.now()) {
      error.value = '请选择未来的 UTC 到期时间。'
      return
    }
    lockedGrant.value = Object.freeze({
      user_id: Number(selectedUser.value),
      grant_key: draft.key,
      units: draft.units,
      scope: draft.scope,
      expires_at: expiry.toISOString(),
    })
  }
  const payload = lockedGrant.value
  sending.value = true
  await run(
    async () => {
      try {
        await aiAdminApi.grantWallet(payload)
      } catch (cause) {
        if (lockedGrant.value !== payload) return
        sending.value = false
        // Deterministic rejections permit corrections. A lost response retries the same immutable payload.
        if (cause.status >= 400 && cause.status < 500 && ![408, 429].includes(cause.status)) {
          lockedGrant.value = null
        }
        throw cause
      }
      if (lockedGrant.value !== payload) return
      sending.value = false
      lockedGrant.value = null
      if (!mounted) return
      closeGrant()
      bucketPage.value = null
      cursors.value = [0]
      try {
        await fetchBuckets(String(payload.user_id))
      } catch (cause) {
        refreshError.value = `发放已确认，额度桶刷新失败。 ${errorMessage(cause)}`
      }
    },
    { message: '隔离额度已发放。' },
  )
}
</script>

<template>
  <div>
    <h3>隔离测试钱包</h3>
    <p v-if="lockedGrant" class="ai-note" role="status">
      用户 ID {{ lockedGrant.user_id }} 的 {{ lockedGrant.units }} 点测试额度{{
        sending ? '正在提交' : '尚未确认，请核对原发放操作'
      }}。请勿刷新页面或另行发放。
    </p>
    <div class="ai-wallet-lookups">
      <div class="ai-wallet-card">
        <form class="ai-filters" @submit.prevent="searchUser">
          <label
            >用户 ID<input
              v-model.trim="user"
              :readonly="Boolean(lockedGrant)"
              inputmode="numeric"
              pattern="[1-9][0-9]*"
              required
              placeholder="输入数字 ID"
          /></label>
          <button
            type="submit"
            class="btn btn-outline btn-sm"
            :disabled="busy || Boolean(lockedGrant)"
          >
            查询额度桶
          </button>
          <button
            v-if="selectedUser"
            type="button"
            class="btn btn-primary btn-sm"
            :disabled="busy || sending || (!bucketPage && !lockedGrant)"
            @click="openGrant"
          >
            {{ lockedGrant ? '继续发放确认' : '发放测试额度' }}
          </button>
        </form>
      </div>
      <div class="ai-wallet-card">
        <form class="ai-filters" @submit.prevent="searchRun">
          <label
            >生成记录 ID<input v-model.trim="runId" required placeholder="输入 UUID 对账单次请求"
          /></label>
          <button type="submit" class="btn btn-outline btn-sm" :disabled="busy">
            查询请求账本
          </button>
        </form>
      </div>
    </div>
    <AiFeedback :busy="busy" :error="grantOpen ? '' : error || refreshError" :success="success" />
    <template v-if="bucketPage">
      <p class="ai-note">
        当前用户 ID {{ selectedUser }} ·
        到期时间按本地时区显示。已过期批次不计入可用额度，原预占的未用部分到期作废。
      </p>
      <div
        v-if="bucketPage.items.length"
        class="ai-table-wrap"
        tabindex="0"
        aria-label="钱包额度桶对账表格，可横向滚动"
      >
        <table class="ai-table">
          <thead>
            <tr>
              <th scope="col">额度桶</th>
              <th scope="col">用途</th>
              <th scope="col">有效期</th>
              <th scope="col">余额快照（可用 / 预占）</th>
              <th scope="col">账本重建（可用 / 预占）</th>
              <th scope="col">核对结果</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="bucket in bucketPage.items" :key="bucket.bucket_id">
              <td>{{ bucket.bucket_id }}</td>
              <td>{{ labelFor(scopes, bucket.scope) }}</td>
              <td>{{ bucketDeadline(bucket) }}</td>
              <td>{{ number(bucket.available) }} / {{ number(bucket.reserved) }}</td>
              <td>{{ number(bucket.ledger_available) }} / {{ number(bucket.ledger_reserved) }}</td>
              <td>{{ bucket.consistent ? '一致' : '有差异' }}</td>
            </tr>
          </tbody>
        </table>
      </div>
      <p v-else class="ai-empty">该用户暂无隔离测试额度桶。</p>
      <AiPager
        v-if="page > 1 || bucketPage.next_after_id != null"
        :page="page"
        :previous="page > 1"
        :next="bucketPage.next_after_id != null"
        :busy="busy"
        @move="move"
      />
    </template>

    <dl v-if="receipt" class="ai-details">
      <dt>生成记录 ID</dt>
      <dd>{{ receipt.run_id }}</dd>
      <dt>用户 ID</dt>
      <dd>{{ receipt.user_id }}</dd>
      <dt>模型 ID</dt>
      <dd>{{ receipt.model_id }}</dd>
      <dt>请求模型</dt>
      <dd class="ai-break">{{ receipt.requested_model || '未记录' }}</dd>
      <dt>返回模型</dt>
      <dd class="ai-break">{{ receipt.served_model || '未提供' }}</dd>
      <dt>模型标识</dt>
      <dd v-if="receipt.model_matches === false" class="ai-error">标识不一致，请核对渠道映射</dd>
      <dd v-else>{{ receipt.model_matches === true ? '匹配' : '待核' }}</dd>
      <dt>状态</dt>
      <dd>{{ labelFor(runStates, receipt.state) }}</dd>
      <dt>收据预占 / 扣减</dt>
      <dd>{{ number(receipt.quote_units) }} / {{ number(receipt.debited_units) }}</dd>
      <dt>账本预占 / 扣减 / 未释放</dt>
      <dd>
        {{ number(receipt.ledger_held_units) }} / {{ number(receipt.ledger_debited_units) }} /
        {{ number(receipt.ledger_outstanding_units) }}
      </dd>
      <template
        v-if="receipt.ledger_released_units != null && receipt.ledger_expired_units != null"
      >
        <dt>退回可用 / 到期作废</dt>
        <dd>
          {{ number(receipt.ledger_released_units) }} / {{ number(receipt.ledger_expired_units) }}
        </dd>
      </template>
      <dt>输入 / 输出 Token</dt>
      <dd>{{ number(receipt.input_tokens) }} / {{ number(receipt.output_tokens) }}</dd>
      <dt>供应商用量质量</dt>
      <dd>{{ labelFor(usageQuality, receipt.provider_usage_quality) }}</dd>
      <dt>供应商请求 ID</dt>
      <dd class="ai-break">{{ receipt.provider_request_id ?? '未提供' }}</dd>
      <dt>账单明细 ID</dt>
      <dd>{{ receipt.supplier_statement_id ?? '待核' }}</dd>
      <dt>账单状态</dt>
      <dd>
        {{
          receipt.supplier_statement_status
            ? labelFor(statementStatuses, receipt.supplier_statement_status)
            : '待核'
        }}
      </dd>
      <dt>供应商估算</dt>
      <dd>
        {{
          money(receipt.estimated_supplier_cost_minor, receipt.estimated_supplier_currency, '待核')
        }}
      </dd>
      <dt>供应商实付</dt>
      <dd>{{ money(receipt.supplier_cost_minor, receipt.supplier_currency, '待核') }}</dd>
      <dt>额度账本核对</dt>
      <dd>{{ receipt.consistent ? '一致' : '有差异' }}</dd>
    </dl>
    <p class="ai-note ai-footnote">
      按账本核对研时额度。供应商实付来自已匹配的账单，估算仅供参考。
    </p>

    <AiDialog
      v-if="grantOpen"
      title="发放隔离测试额度"
      :busy="busy"
      :error="error"
      @dismiss="closeGrant"
    >
      <form class="ai-form" @submit.prevent="submitGrant">
        <p class="ai-note">将向用户 ID {{ selectedUser }} 发放合成测试额度。</p>
        <label
          >额度单位<input
            v-model.number="grantDraft.units"
            name="units"
            type="number"
            min="1"
            max="1000000"
            step="1"
            :readonly="Boolean(lockedGrant)"
            required
        /></label>
        <label
          >用途<select v-model="grantDraft.scope" :disabled="Boolean(lockedGrant)">
            <option v-for="(label, value) in scopes" :key="value" :value="value">
              {{ label }}
            </option>
          </select></label
        >
        <label
          >到期时间（UTC）<input
            v-model="grantDraft.expiresAt"
            type="datetime-local"
            :readonly="Boolean(lockedGrant)"
            required
        /></label>
        <p v-if="localExpiry" class="ai-note" role="status">
          本地时间 {{ localExpiry }} 到期。到期后未使用的额度作废，已预占的剩余点数不再退回。
        </p>
        <label
          >发放键<input
            v-model.trim="grantDraft.key"
            maxlength="80"
            :readonly="Boolean(lockedGrant)"
            required
        /></label>
        <p v-if="!lockedGrant" class="ai-note">再次确认同一笔发放时，请复用原发放键和参数。</p>
        <p v-if="lockedGrant && !busy" class="ai-note">
          网络返回结果不确定。重试会沿用同一个发放键和参数。
        </p>
        <div class="ai-actions ai-dialog-actions">
          <button type="button" class="btn btn-outline btn-sm" :disabled="busy" @click="closeGrant">
            关闭
          </button>
          <button class="btn btn-primary btn-sm" :disabled="busy">
            {{ lockedGrant ? '重试确认' : '确认发放' }}
          </button>
        </div>
      </form>
    </AiDialog>
  </div>
</template>
