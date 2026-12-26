import { computed } from 'vue'
import { useAuthStore } from '../../account/stores/auth'
import { useClockStore } from '../../../shared/stores/clock'
import { diffDayKeys } from '../../../shared/utils/date'

export function useExamCountdown() {
  const auth = useAuthStore()
  const clock = useClockStore()
  const examDate = computed(() => {
    const value = auth.user?.exam_date
    if (!value || !/^\d{4}-\d{2}-\d{2}$/.test(value)) return ''
    const date = new Date(`${value}T00:00:00Z`)
    return Number.isFinite(date.getTime()) && date.toISOString().slice(0, 10) === value ? value : ''
  })
  const days = computed(() => (examDate.value ? diffDayKeys(clock.today, examDate.value) : null))
  return { examDate, days }
}
