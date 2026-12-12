import test from 'node:test'
import assert from 'node:assert/strict'
import { FINISH_MS, finishState } from '../src/components/unbound/finishMotion.mjs'
import { settlementCopy } from '../src/components/unbound/focusSettlement.mjs'
test('harvest stages in strict order', () => {
  const a = finishState('pomodoro', FINISH_MS * 0.21),
    b = finishState('pomodoro', FINISH_MS * 0.51),
    c = finishState('pomodoro', FINISH_MS * 0.77)
  assert(a.detach > 0 && a.fall === 0)
  assert(b.detach === 1 && b.fall > 0 && b.land === 0)
  assert(c.fall === 1 && c.land > 0)
})
test('completion reaches stable end', () => {
  for (const m of ['pomodoro', 'countdown', 'stopwatch', 'micro', 'mock', 'rest'])
    assert.equal(finishState(m, FINISH_MS * 2).final, 1)
})
test('custom micro completion title makes no duration claim', () =>
  assert.equal(
    settlementCopy({ mode: 'micro', outcome: 'completed', actualSec: 420 }).title,
    '微起步完成',
  ))
