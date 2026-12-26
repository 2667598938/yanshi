import { computed } from 'vue'
import { useAuthStore } from '../../account/stores/auth'

export function useDailyGoalMinutes() {
  const auth = useAuthStore()
  return computed(() => {
    const value = auth.user?.daily_goal_min
    if (typeof value !== 'number' && !(typeof value === 'string' && /^\d+$/.test(value)))
      return null
    const minutes = Number(value)
    return Number.isInteger(minutes) && minutes >= 0 && minutes <= 1440 ? minutes : null
  })
}

export function goalCompletionPercent(minutes, goalMinutes) {
  return goalMinutes > 0 ? Math.round((Math.max(0, minutes) / goalMinutes) * 100) : null
}
