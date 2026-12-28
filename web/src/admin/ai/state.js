import { computed, ref } from 'vue'
import { askConfirm } from '../../shared/composables/useConfirm'

export const capabilityLabels = {
  text: '文本',
  vision: '图片',
  tools: '工具',
  reasoning: '推理',
  stream_text: '文本流式',
}
export const modelStatuses = {
  draft: '草稿',
  published: '已发布',
  unlisted: '已下架',
  disabled: '已停用',
}
export const observationStatuses = {
  dispatching: '进行中',
  succeeded: '成功',
  failed: '失败',
  truncated: '已截断',
  canceled: '已取消',
  unknown: '结果未知',
  superseded: '配置已变更',
}

export const statementStatuses = {
  matched: '已匹配',
  matched_no_estimate: '已匹配 · 无估算',
  amount_difference: '已匹配 · 金额有差异',
  ceiling_exceeded: '已匹配 · 超出单次成本上限',
  unmatched: '未匹配',
  ambiguous: '多个候选请求',
  currency_mismatch: '币种不符',
  currency_unverified: '缺少运行时币种，待核',
  already_reconciled: '请求已对账',
}

const probeErrors = {
  attempt_expired: '等待供应商响应超时，结果待核。',
  blocked_address: '供应商地址未通过公网地址校验。',
  capability_not_verified: '供应商响应未通过所选能力验证。',
  connect_failed: '无法连接供应商，请检查网关出站网络和代理配置。',
  dns_failed: '供应商域名解析失败。',
  invalid_egress_proxy: '网关出站代理配置无效。',
  invalid_model_id: '供应商模型 ID 不符合探测要求。',
  response_too_large: '供应商响应超过网关可读取的大小。',
  upstream_access_denied: '供应商拒绝访问，请核对渠道凭据和模型使用权限。',
  upstream_not_found: '供应商未找到接口或模型，请核对渠道地址和模型 ID。',
  upstream_rate_limited: '供应商已限流，请稍后再试。费用待核对。',
  upstream_unavailable: '供应商服务暂不可用，费用待核对。',
  upstream_input_limit: '输入超过供应商允许的长度。',
  upstream_output_limit: '输出已达上限，未得到有效正文。',
  upstream_http_error: '供应商拒绝请求，请检查密钥、模型权限和账户额度。',
  upstream_protocol_error: '供应商响应与配置的协议不符，或返回了无效数据。',
  upstream_incomplete: '供应商流式响应不完整，费用待核对。',
  upstream_interrupted: '供应商流式连接中断，费用待核对。',
  upstream_timeout: '供应商响应超时。',
}

export function probeIdentity({ requested_model, served_model, model_matches }) {
  const names = `请求模型 ${requested_model || '未记录'} · 返回模型 ${served_model || '未提供'}`
  if (model_matches === false) return names + '。标识不一致，请核对渠道映射。钱包将拒绝此类回复。'
  return model_matches === true ? names : names + '。无法确认模型身份。'
}

export function probeFailure({ status, error }) {
  if (Object.hasOwn(probeErrors, error)) return probeErrors[error]
  if (status === 'truncated') return '供应商响应已截断，当前能力验证未通过。'
  if (status === 'superseded') return '探测期间模型或渠道配置已变更，请重新探测。'
  return error ? '网关返回了未识别的错误类型。' : ''
}

export function labelFor(labels, value) {
  return Object.hasOwn(labels, value) ? labels[value] : value || '未提供'
}

export function number(value) {
  return value == null ? '未提供' : new Intl.NumberFormat('zh-CN').format(value)
}

export function money(amount, currency, missing = '未提供') {
  return amount == null || !currency ? missing : `${currency} ${number(amount)}（最小货币单位）`
}

export function costs(rows) {
  const known = new Map()
  let pending = 0
  for (const { cost_minor, currency } of rows) {
    if (cost_minor == null || !currency) {
      pending++
      continue
    }
    known.set(currency, (known.get(currency) ?? 0) + cost_minor)
  }
  return { known, pending }
}

export function errorMessage(error) {
  if (error.status === 404 || error.status === 501)
    return '接口暂不可用，请确认 AI Gateway 已部署。'
  if (error.status === 401 || error.status === 403) return '当前会话无权执行此操作。'
  return error.message || '请求失败，请重试。'
}

export function useRequest() {
  const busy = ref(false)
  const error = ref('')
  const success = ref('')
  const clear = () => {
    error.value = ''
    success.value = ''
  }

  async function run(request, { confirm, danger = false, message, secret = false } = {}) {
    if (busy.value) return
    busy.value = true
    clear()
    try {
      if (confirm && !(await askConfirm(confirm, { danger }))) return
      const result = await request()
      success.value = message || ''
      return result
    } catch (cause) {
      error.value =
        secret && ![401, 403, 404, 501].includes(cause.status)
          ? '保存凭据失败，请检查配置和凭据后重试。'
          : errorMessage(cause)
    } finally {
      busy.value = false
    }
  }

  return { busy, error, success, clear, run }
}

export function useLocalPage(filtered, size = 10) {
  const page = ref(1)
  const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / size)))
  const currentPage = computed(() => Math.min(page.value, totalPages.value))
  const rows = computed(() =>
    filtered.value.slice((currentPage.value - 1) * size, currentPage.value * size),
  )
  const move = (increment) => {
    page.value = currentPage.value + increment
  }
  const reset = () => {
    page.value = 1
  }
  return { currentPage, totalPages, rows, move, reset }
}

export function matches(query, fields) {
  const keyword = query.trim().toLocaleLowerCase()
  return (
    !keyword ||
    fields.some((value) =>
      String(value ?? '')
        .toLocaleLowerCase()
        .includes(keyword),
    )
  )
}
