import assert from 'node:assert/strict';
import test from 'node:test';
import { validateStorage } from '../lib/hammerlink-storage.mjs';

function fixture() {
  return { capturedAt: 1793500000, exportOptions: { bank: true }, bank: {
    schemaVersion: 1, scope: 'character_bank', available: true, partial: false, cached: true,
    coverage: 'client_observed_slots', absenceMeans: 'unknown', capturedAt: 1793400000, observedBy: 'forever:Player-Test',
    tabs: [{ id: 20, status: 'observed', capturedAt: 1793400000, slots: 30 }],
    entries: [{ bag: 20, slot: 30, itemID: 100, stackCount: 7 }],
  } };
}

test('storage accepts old observations, IDs without cached names, pets and missing categories', () => {
  const value = fixture(); validateStorage(value); validateStorage({ capturedAt: value.capturedAt });
  value.bank.entries[0] = { bag: 20, slot: 30, battlePetSpeciesID: 123, stackCount: 1, link: '|Hbattlepet:123|h[Pet]|h' };
  validateStorage(value);
  assert.equal(value.bank.capturedAt, 1793400000);
});

test('unopened and partial bank observations preserve unknown versus empty', () => {
  validateStorage({ capturedAt: 1793500000, bank: { schemaVersion: 1, scope: 'character_bank', available: false,
    partial: true, absenceMeans: 'unknown', tabs: [], entries: [], reason: 'Open the bank.' } });
  const value = fixture(); value.bank.partial = true; value.bank.tabs.push({ id: 21, status: 'unobserved' }); validateStorage(value);
});

for (const [name, change] of Object.entries({
  'unavailable with observed tab but no section time': s => { s.bank.available = false; s.bank.entries = []; delete s.bank.capturedAt; },
  'wrong shared scope': s => { s.bank.scope = 'account_bank'; },
  'null section': s => { s.bank = null; },
  'false empty coverage': s => { s.bank.tabs[0].status = 'unavailable'; },
  'unavailable with items': s => { s.bank.available = false; },
  'future cache': s => { s.bank.capturedAt = s.capturedAt + 301; },
  'future tab': s => { s.bank.tabs[0].capturedAt = s.capturedAt + 301; },
  'duplicate location': s => { s.bank.entries.push({ ...s.bank.entries[0] }); },
  'inaccessible item': s => { s.bank.partial = true; s.bank.tabs[0].status = 'not_viewable'; },
  'zero quantity': s => { s.bank.entries[0].stackCount = 0; },
  'invalid option': s => { s.exportOptions.bank = 'yes'; },
  'out of capacity slot': s => { s.bank.entries[0].slot = 31; },
  'too many tabs': s => { s.bank.tabs = Array(21).fill(s.bank.tabs[0]); },
})) test(`storage rejects ${name}`, () => { const value = fixture(); change(value); assert.throws(() => validateStorage(value), /HammerLink storage/); });
