import { onBeforeUnmount } from 'vue'
import { useAuthStore } from '../stores/auth'
import { askConfirm } from './useConfirm'
import { useToast } from './useToast'

// WorkspaceSection remounts room views on login. Also check the session at
// async boundaries: a promise can settle before Vue unmounts the old view.
export function useRoomSession() {
  const auth = useAuthStore()
  const owner = auth.user?.id
  const generation = auth.sessionGeneration
  const scope = new AbortController()
  const { toast } = useToast()
  const sameSession = () => auth.user?.id === owner && auth.sessionGeneration === generation
  const isCurrent = () => !scope.signal.aborted && sameSession()
  onBeforeUnmount(() => scope.abort())
  return {
    auth,
    sameSession,
    isCurrent,
    askConfirm: (message) => isCurrent() && askConfirm(message, { signal: scope.signal }),
    toast: (...args) => isCurrent() && toast(...args),
  }
}
