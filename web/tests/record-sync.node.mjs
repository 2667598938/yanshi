import test from 'node:test'
import assert from 'node:assert/strict'
import { recordSyncState } from '../src/components/unbound/recordSyncState.mjs'
test('cloud confirmation requires server revision and empty outbox', () => {
  assert.equal(recordSyncState({ record: { _rev: 2 } }), 'synced')
  assert.equal(recordSyncState({ record: { _rev: 2 }, queued: true }), 'pending')
  assert.equal(recordSyncState({ record: {} }), 'pending')
})
test('guest remains local, conflict wins, missing row is unknown', () => {
  assert.equal(recordSyncState({ record: {}, guest: true }), 'local')
  assert.equal(recordSyncState({ record: { _rev: 2 }, conflict: true }), 'conflict')
  assert.equal(recordSyncState({ record: { _rev: 2, conflict_flag: true } }), 'conflict')
  assert.equal(recordSyncState({}), 'unknown')
})
