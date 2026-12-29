import { onBeforeUnmount, ref, watch } from 'vue'
import { activeAccountId, uid } from '../db'
import { useAuthStore } from '../stores/auth'
import { askConfirm } from './useConfirm'
import { useToast } from './useToast'

const key = 'ai:draft'

export function draftTextPrefix() {
  return 'yanshi:ai-draft-text:' + activeAccountId()
}

function readText(name) {
  try {
    return sessionStorage.getItem(name)
  } catch {
    return null
  }
}

// New transfers and composer writes carry a version, including blob-only edits.
// Older drafts still have their original content and attachment descriptors.
function version(entry) {
  return entry?.version ?? JSON.stringify(entry?.value)
}

export function useAiDraftTransfer() {
  const auth = useAuthStore()
  const { toast } = useToast()
  const transferring = ref(false)
  let controller

  function cancel() {
    controller?.abort()
    controller = null
    transferring.value = false
  }
  watch([() => auth.user?.id, () => auth.sessionGeneration, () => auth.activatingAccount], cancel, {
    flush: 'sync',
  })
  onBeforeUnmount(cancel)

  async function transfer(scope, value) {
    if (transferring.value || auth.activatingAccount || !scope.isCurrent()) return false
    const request = new AbortController()
    controller = request
    transferring.value = true
    const valid = () => !request.signal.aborted && scope.isCurrent()
    const { db } = scope
    const textKey = draftTextPrefix()
    try {
      const before = await db.kv.get(key)
      if (!valid()) return false
      const text = readText(textKey)
      const draft = before?.value
      if (
        text?.trim() ||
        draft?.content?.trim() ||
        draft?.images?.length ||
        draft?.documents?.length
      ) {
        const replace = await askConfirm(
          'AI 新对话里有未发送的草稿。替换会移除原有文字、图片和文档，是否继续？',
          {
            confirmLabel: '替换草稿',
            cancelLabel: '保留原稿',
            danger: true,
            signal: request.signal,
          },
        )
        if (!replace || !valid()) return false
      }

      // No database lock is held while the user is deciding.
      const written = await db.transaction('rw', db.kv, async () => {
        const latest = await db.kv.get(key)
        if (!valid()) return false
        if (version(before) !== version(latest) || text !== readText(textKey))
          throw new Error('AI 草稿已变更，请核对后重试。')
        await db.kv.put({ key, value, version: uid('draft-') })
        return true
      })
      if (!written || !valid()) return false
      // This window's autosaved text would otherwise override the incoming prompt.
      if (text !== null) sessionStorage.removeItem(textKey)
      return true
    } catch (error) {
      if (valid()) toast(error.message || '未能保存 AI 草稿，请重试。')
      return false
    } finally {
      if (controller === request) cancel()
    }
  }

  return { transferring, transfer }
}
