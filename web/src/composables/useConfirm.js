// 应用内确认框：替代原生 window.confirm() / window.prompt()。
//
// 线上实测根因：自习室创建、凭房间码加入、时间节点删除三处失败都卡在
// 原生 confirm() 上——`if (!confirm(...)) return`，confirm 返回 false 时
// 静默 return，没有任何提示。在原生弹窗被抑制的环境（云端浏览器 /
// WebView / 自动化）里 confirm 不出现、直接返回 false，于是操作“点了
// 没反应”；而不带 confirm 的操作（任务新建/完成/删除、专注、错题等）
// 线上全部正常。本地 TestClient 完全绕过浏览器 confirm，所以 89/89
// 通过与线上失败并不矛盾。
// 本模块用 Vue 渲染的弹窗（ConfirmDialog.vue，全局挂在 App.vue）
// 实现同样的“确认/取消/输入”语义，返回 Promise，不依赖原生弹窗。
import { reactive } from 'vue'

const initialState = {
  visible: false,
  // 'confirm' | 'input'
  kind: 'confirm',
  message: '',
  inputValue: '',
  inputPlaceholder: '',
  minLength: 0,
  error: '',
  confirmLabel: '确认',
  cancelLabel: '取消',
  danger: false,
}
export const confirmState = reactive({ ...initialState })

let current = null
const queue = []

// 全局弹窗比页面活得更久。切换会话时同时取消正在显示和排队的操作，
// 避免把旧消息、输入内容或删除确认带给下一个账号。
export function cancelSessionDialogs() {
  const pending = queue.splice(0)
  if (current) pending.unshift(current)
  current = null
  Object.assign(confirmState, initialState)
  for (const item of pending) item.resolve(item.kind === 'input' ? null : false)
}

function pump() {
  if (current || !queue.length) return
  current = queue.shift()
  confirmState.kind = current.kind
  confirmState.message = current.message
  confirmState.inputValue = current.initialValue ?? ''
  confirmState.inputPlaceholder = current.placeholder ?? ''
  confirmState.minLength = current.minLength ?? 0
  confirmState.error = ''
  confirmState.confirmLabel = current.confirmLabel ?? '确认'
  confirmState.cancelLabel = current.cancelLabel ?? '取消'
  confirmState.danger = current.danger ?? false
  confirmState.visible = true
}

function finish(value) {
  if (!current) return
  const resolve = current.resolve
  current = null
  confirmState.visible = false
  confirmState.error = ''
  resolve(value)
  pump()
}

/** 替代 window.confirm(msg)：返回 Promise<boolean> */
export function askConfirm(message, opts = {}) {
  return new Promise((resolve) => {
    const { signal } = opts
    if (signal?.aborted) return resolve(false)
    const item = { kind: 'confirm', message, ...opts, resolve }
    if (signal) {
      const cancel = () => {
        if (current === item) {
          confirmState.message = ''
          finish(false)
        } else {
          const index = queue.indexOf(item)
          if (index >= 0) queue.splice(index, 1)
          resolve(false)
        }
      }
      signal.addEventListener('abort', cancel, { once: true })
      item.resolve = (value) => {
        signal.removeEventListener('abort', cancel)
        resolve(value)
      }
    }
    queue.push(item)
    pump()
  })
}

/**
 * 替代 window.prompt(msg)：返回 Promise<string|null>。
 * 点确认返回输入内容（已 trim）；点取消 / 遮罩 / Esc 返回 null。
 * minLength > 0 时输入不足不关闭，并显示“至少 N 字”。
 */
export function askInput(message, opts = {}) {
  return new Promise((resolve) => {
    queue.push({ kind: 'input', message, resolve, ...opts })
    pump()
  })
}

export function confirmOk() {
  if (!current) return
  if (current.kind === 'input') {
    const value = (confirmState.inputValue || '').trim()
    if (current.minLength && value.length < current.minLength) {
      confirmState.error = `至少${current.minLength}字`
      return
    }
    finish(value)
    return
  }
  finish(true)
}

export function confirmCancel() {
  if (!current) return
  finish(current.kind === 'input' ? null : false)
}
