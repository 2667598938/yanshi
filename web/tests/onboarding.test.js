// P1 新手引导：每个账号自动弹出只有一次；跳过与学完都不再自动弹，入口保留。
import { describe, expect, it } from 'vitest'
import {
  shouldAutoShowOnboarding,
  shouldShowOnboardingEntry,
  onboardingEntryHint,
} from '../src/features/account/utils/onboarding'

describe('shouldAutoShowOnboarding', () => {
  it('没选过梦校、没考试日期、没记录的新用户要自动走引导', () => {
    expect(
      shouldAutoShowOnboarding({ id: 1, target_school: '', exam_date: '', onboarding_state: '' }),
    ).toBe(true)
    expect(shouldAutoShowOnboarding({ id: 1, target_school: '', exam_date: '' })).toBe(true)
  })
  it('已有梦校或考试日期的老用户不强制走引导', () => {
    expect(
      shouldAutoShowOnboarding({
        id: 1,
        target_school: 'fudan',
        exam_date: '',
        onboarding_state: '',
      }),
    ).toBe(false)
    expect(
      shouldAutoShowOnboarding({
        id: 1,
        target_school: '',
        exam_date: '2027-12-25',
        onboarding_state: '',
      }),
    ).toBe(false)
  })
  it('新用户 exam_date 为 null（注册不再写全局默认值）时要自动走引导', () => {
    expect(
      shouldAutoShowOnboarding({ id: 1, target_school: '', exam_date: null, onboarding_state: '' }),
    ).toBe(true)
    expect(
      shouldAutoShowOnboarding({
        id: 1,
        target_school: null,
        exam_date: null,
        onboarding_state: '',
      }),
    ).toBe(true)
  })
  it('跳过或学完后不再自动弹出', () => {
    expect(
      shouldAutoShowOnboarding({
        id: 1,
        target_school: '',
        exam_date: '',
        onboarding_state: 'skipped',
      }),
    ).toBe(false)
    expect(
      shouldAutoShowOnboarding({
        id: 1,
        target_school: '',
        exam_date: '',
        onboarding_state: 'done',
      }),
    ).toBe(false)
  })
  it('没登录时不弹', () => {
    expect(shouldAutoShowOnboarding(null)).toBe(false)
    expect(shouldAutoShowOnboarding(undefined)).toBe(false)
  })
})

describe('shouldShowOnboardingEntry', () => {
  it('所有已登录账号保留入口', () => {
    expect(shouldShowOnboardingEntry({ onboarding_state: '' })).toBe(true)
    expect(shouldShowOnboardingEntry({ onboarding_state: 'skipped' })).toBe(true)
    expect(shouldShowOnboardingEntry({ onboarding_state: 'done' })).toBe(true)
    expect(shouldShowOnboardingEntry(null)).toBe(false)
  })
})

describe('onboardingEntryHint', () => {
  it('按完成状态给设置入口不同的文案', () => {
    expect(onboardingEntryHint({ onboarding_state: 'skipped' })).toContain('继续')
    expect(onboardingEntryHint({ onboarding_state: 'done' })).toBe('查看使用指引')
    expect(onboardingEntryHint({ onboarding_state: '' })).toContain('第一次')
    expect(onboardingEntryHint(null)).toContain('第一次')
  })
})
