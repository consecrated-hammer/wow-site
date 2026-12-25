import test from 'node:test';
import assert from 'node:assert/strict';
import { solarBackground, solarState, workdayState } from './timeBands.js';

const adelaide = { latitude: -34.92866, longitude: 138.59863 };

test('WTB-style workday bands use fixed local clock boundaries', () => {
  assert.equal(workdayState(5), 'night');
  assert.equal(workdayState(6), 'transition');
  assert.equal(workdayState(8), 'day');
  assert.equal(workdayState(18), 'transition');
  assert.equal(workdayState(22), 'night');
});

test('solar state follows the physical location rather than its timezone label', () => {
  assert.equal(solarState(new Date('2026-01-15T02:30:00Z'), adelaide), 'daylight');
  assert.equal(solarState(new Date('2026-01-15T14:30:00Z'), adelaide), 'night');
});

test('solar backgrounds preserve within-cell transitions', () => {
  const background = solarBackground(new Date('2026-01-15T10:00:00Z'), 60, adelaide);
  assert.match(background, /^linear-gradient\(to right,/);
  assert.match(background, /--solar-/);
});
