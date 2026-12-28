import test from 'node:test'
import assert from 'node:assert/strict'
import { ordinal } from './ordinal.js'

test('english ordinals', () => {
  const want = { 0: '0th', 1: '1st', 2: '2nd', 3: '3rd', 4: '4th', 11: '11th', 12: '12th', 13: '13th', 21: '21st', 22: '22nd', 93: '93rd', 100: '100th' }
  for (const [n, s] of Object.entries(want)) assert.equal(ordinal(Number(n), 'en-US'), s)
})

test('french and spanish ordinals', () => {
  assert.equal(ordinal(1, 'fr'), '1er')
  assert.equal(ordinal(22, 'fr'), '22e')
  assert.equal(ordinal(22, 'es'), '22º')
})

test('unknown language falls back to english', () => assert.equal(ordinal(22, 'de'), '22nd'))
