// 账号记录自动引导的状态，设置中的指引仍可手动打开。
export function shouldAutoShowOnboarding(user) {
  if (!user) return false
  if (user.onboarding_state) return false
  if (user.target_school) return false
  if (user.exam_date) return false
  return true
}

export function shouldShowOnboardingEntry(user) {
  return Boolean(user)
}

export function onboardingEntryHint(user) {
  if (user?.onboarding_state === 'done') return '查看使用指引'
  if (user?.onboarding_state === 'skipped') return '上次没学完，点此继续'
  return '第一次用研时？花 2 分钟认识它'
}
