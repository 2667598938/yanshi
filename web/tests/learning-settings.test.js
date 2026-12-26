// @vitest-environment happy-dom
import { expect, it, vi } from 'vitest'

vi.mock('../src/platform/db', () => ({ localAccountScope: vi.fn() }))
vi.mock('../src/platform/sync/engine', () => ({ writeRecord: vi.fn() }))

import { DEFAULT_LEARNING_SETTINGS, validateLearningSettings } from '../src/features/study/stores/learningSettings'

it('个人梦校寄语最多 80 字，空白内容恢复公共寄语', () => {
  expect(
    validateLearningSettings({ ...DEFAULT_LEARNING_SETTINGS, bulletText: '每天进步一点点' })
      .bulletText,
  ).toBe('每天进步一点点')
  expect(
    validateLearningSettings({ ...DEFAULT_LEARNING_SETTINGS, bulletText: '   ' }).bulletText,
  ).toBe('')
  expect(
    validateLearningSettings({ ...DEFAULT_LEARNING_SETTINGS, bulletText: '字'.repeat(80) })
      .bulletText,
  ).toHaveLength(80)
  expect(() =>
    validateLearningSettings({ ...DEFAULT_LEARNING_SETTINGS, bulletText: '字'.repeat(81) }),
  ).toThrow('寄语最多 80 个字')
})

it('时间预算由用户设置，旧偏好中未设置的预算为零', () => {
  const { planningBudgetMin, ...legacy } = DEFAULT_LEARNING_SETTINGS
  expect(planningBudgetMin).toBe(0)
  expect(validateLearningSettings(legacy).planningBudgetMin).toBe(0)
  expect(validateLearningSettings({ ...legacy, planningBudgetMin: 150 }).planningBudgetMin).toBe(
    150,
  )
  for (const value of [-1, 1441, 15.5, '150', true]) {
    expect(() => validateLearningSettings({ ...legacy, planningBudgetMin: value })).toThrow(
      '学习时间预算须在 0 到 1440 分钟之间',
    )
  }
})
