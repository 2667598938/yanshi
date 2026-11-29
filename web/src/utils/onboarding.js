// 新手引导：每个账号只有一次学习机会。
// onboarding_state：'' 从未见过 | 'skipped' 跳过（没学完）| 'done' 已完成。
// 没学完保留入口，可随时回来继续；学完后引导彻底消失，入口也不再保留，没有重看。
export function shouldAutoShowOnboarding(user) {
  if (!user) return false
  if (user.onboarding_state) return false
  if (user.target_school) return false
  if (user.exam_date) return false
  return true
}

// 设置里的新手引导入口：只在没学完时保留；学完就不再出现。
export function shouldShowOnboardingEntry(user) {
  return user?.onboarding_state !== 'done'
}

export function onboardingEntryHint(user) {
  if (user?.onboarding_state === 'skipped') return '上次没学完，点此继续'
  return '第一次用研时？花 2 分钟认识它'
}
