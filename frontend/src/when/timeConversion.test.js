import test from 'node:test';
import assert from 'node:assert/strict';
import { shiftIsoDate, zonedDateTimeToInstant } from './timeConversion.js';

test('a September Pacific Time comparison resolves through PDT', () => {
  assert.equal(zonedDateTimeToInstant('2026-09-11T09:00', 'America/Los_Angeles').toISOString(), '2026-09-11T16:00:00.000Z');
});

test('a January Pacific Time comparison resolves through PST', () => {
  assert.equal(zonedDateTimeToInstant('2026-01-11T09:00', 'America/Los_Angeles').toISOString(), '2026-01-11T17:00:00.000Z');
});

test('half-hour source zones preserve their exact instant and UTC date', () => {
  assert.equal(zonedDateTimeToInstant('2026-09-11T09:00', 'Australia/Adelaide').toISOString(), '2026-09-10T23:30:00.000Z');
});

test('calendar navigation remains at the same local time across DST', () => {
  const nextDate = shiftIsoDate('2026-03-07', 1);
  assert.equal(nextDate, '2026-03-08');
  assert.equal(zonedDateTimeToInstant(`${nextDate}T09:00`, 'America/Los_Angeles').toISOString(), '2026-03-08T16:00:00.000Z');
});
