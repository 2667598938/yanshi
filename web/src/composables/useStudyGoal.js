import { computed } from 'vue'
import { useAuthStore } from '../stores/auth'

export function parseGoalMinutes(value) {
  if (typeof value !== 'number' && !(typeof value === 'string' && /^\d+$/.test(value))) return null
  const minutes = Number(value)
  return Number.isInteger(minutes) && minutes >= 0 && minutes <= 1440 ? minutes : null
}

export function useDailyGoalMinutes() {
  const auth = useAuthStore()
  return computed(() => parseGoalMinutes(auth.user?.daily_goal_min))
}

export function goalCompletionPercent(minutes, goalMinutes) {
  return goalMinutes > 0 ? Math.round((Math.max(0, minutes) / goalMinutes) * 100) : null
}
