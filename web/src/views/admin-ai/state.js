import { computed, ref } from 'vue'
import { askConfirm } from '../../composables/useConfirm'

export const capabilityLabels = { text: '文本', vision: '图片', tools: '工具', reasoning: '推理' }
export const modelStatuses = { draft: '草稿', published: '已发布', unlisted: '已下架', disabled: '已停用' }
export const observationStatuses = {
  dispatching: '进行中', succeeded: '成功', failed: '失败', truncated: '已截断',
  canceled: '已取消', unknown: '结果未知', superseded: '配置已变更',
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
  if (error.status === 404 || error.status === 501) return '接口暂不可用，请确认 AI Gateway 已部署。'
  if (error.status === 401 || error.status === 403) return '当前会话无权执行此操作。'
  return error.message || '请求失败，请重试。'
}

export function useRequest() {
  const busy = ref(false)
  const error = ref('')
  const success = ref('')
  const clear = () => { error.value = ''; success.value = '' }

  async function run(request, { confirm, danger = false, message, secret = false } = {}) {
    if (busy.value) return
    busy.value = true
    clear()
    try {
      if (confirm && !await askConfirm(confirm, { danger })) return
      const result = await request()
      success.value = message || ''
      return result
    } catch (cause) {
      error.value = secret && ![401, 403, 404, 501].includes(cause.status)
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
  const rows = computed(() => filtered.value.slice((currentPage.value - 1) * size, currentPage.value * size))
  const move = (increment) => { page.value = currentPage.value + increment }
  const reset = () => { page.value = 1 }
  return { currentPage, totalPages, rows, move, reset }
}

export function matches(query, fields) {
  const keyword = query.trim().toLocaleLowerCase()
  return !keyword || fields.some((value) => String(value ?? '').toLocaleLowerCase().includes(keyword))
}
