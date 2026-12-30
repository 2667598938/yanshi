import { expect, it, vi } from 'vitest'
import { reactive } from 'vue'
import { useAuthStore } from '../src/stores/auth'
import { useDailyGoalMinutes } from '../src/composables/useStudyGoal'

vi.mock('../src/stores/auth', () => ({ useAuthStore: vi.fn() }))

it('同一视图切换账号时不沿用上一账号的专注目标', () => {
  const auth = reactive({ user: { id: 1, daily_goal_min: 95 } })
  useAuthStore.mockReturnValue(auth)
  const minutes = useDailyGoalMinutes()
  expect(minutes.value).toBe(95)
  auth.user = null
  expect(minutes.value).toBeNull()
  auth.user = { id: 2, daily_goal_min: 0 }
  expect(minutes.value).toBe(0)
  for (const invalid of [true, false, -1, 1441, 1.5, '', undefined]) {
    auth.user.daily_goal_min = invalid
    expect(minutes.value).toBeNull()
  }
  auth.user.daily_goal_min = '1440'
  expect(minutes.value).toBe(1440)
})
