export const STORAGE_SCOPES = Object.freeze({ bank: 'character_bank', warbandBank: 'account_bank', guildBank: 'guild_bank', voidStorage: 'character_void_storage' });

export function validateStorage(snapshot) {
  const check = (ok, field) => { if (!ok) throw new Error(`HammerLink storage: invalid ${field}.`); };
  const number = (value, field, min = 0, max = Number.MAX_SAFE_INTEGER) => check(Number.isSafeInteger(value) && value >= min && value <= max, field);
  const text = (value, field, max = 512) => check(typeof value === 'string' && value.length <= max, field);
  for (const [key, scope] of Object.entries(STORAGE_SCOPES)) {
    if (snapshot.exportOptions?.[key] !== undefined) check(typeof snapshot.exportOptions[key] === 'boolean', `${key} option`);
    if (snapshot[key] === undefined) continue;
    const value = snapshot[key];
    check(value && typeof value === 'object' && !Array.isArray(value), key);
    check(value.schemaVersion === 1 && value.scope === scope && value.absenceMeans === 'unknown', `${key} schema/scope`);
    for (const flag of ['available', 'partial']) check(typeof value[flag] === 'boolean', `${key}.${flag}`);
    if (value.cached !== undefined) check(value.cached === true, `${key}.cached`);
    for (const field of ['reason', 'observedBy', 'guildKey', 'guildName']) if (value[field] !== undefined) text(value[field], `${key}.${field}`);
    if (value.available) {
      check(value.cached === true && value.coverage === 'client_observed_slots', `${key} provenance`);
      number(value.capturedAt, `${key}.capturedAt`, 1, snapshot.capturedAt + 300);
    }
    check(Array.isArray(value.tabs) && value.tabs.length <= 20, `${key}.tabs`);
    check(Array.isArray(value.entries) && value.entries.length <= 4096, `${key}.entries`);
    check(value.available || value.entries.length === 0, `${key} unavailable items`);
    const tabs = new Map();
    for (const tab of value.tabs) {
      check(tab && typeof tab === 'object' && !Array.isArray(tab), `${key} tab`);
      number(tab.id, `${key} tab ID`, -10, 1000);
      check(!tabs.has(tab.id), `${key} duplicate tab`);
      check(['observed', 'cached', 'partial', 'unavailable', 'unobserved', 'not_viewable'].includes(tab.status), `${key} tab status`);
      if (tab.name !== undefined) text(tab.name, `${key} tab name`, 256);
      if (tab.capturedAt !== undefined) number(tab.capturedAt, `${key} tab time`, 1, value.capturedAt ?? snapshot.capturedAt + 300);
      if (['observed', 'cached', 'partial'].includes(tab.status)) number(tab.capturedAt, `${key} observed tab time`, 1, value.capturedAt ?? 0);
      if (tab.slots !== undefined) number(tab.slots, `${key} tab slots`, 1, 200);
      check(value.partial || tab.status === 'observed', `${key} incomplete tab coverage`);
      tabs.set(tab.id, tab);
    }
    const positions = new Set();
    for (const item of value.entries) {
      check(item && typeof item === 'object' && !Array.isArray(item), `${key} item`);
      check(item.itemID !== undefined || item.battlePetSpeciesID !== undefined, `${key} item identity`);
      if (item.itemID !== undefined) number(item.itemID, `${key} item ID`, 1);
      if (item.battlePetSpeciesID !== undefined) number(item.battlePetSpeciesID, `${key} pet species ID`, 1);
      number(item.stackCount, `${key} quantity`, 1, 1_000_000_000);
      const location = key === 'bank' || key === 'warbandBank' ? item.bag : item.tab;
      number(location, `${key} location`, -10, 1000);
      const tab = tabs.get(location);
      check(tab && ['observed', 'cached', 'partial'].includes(tab.status), `${key} item tab`);
      number(item.slot, `${key} slot`, 1, tab.slots ?? (key === 'voidStorage' ? 80 : key === 'guildBank' ? 98 : 200));
      const position = `${location}:${item.slot}`;
      check(!positions.has(position), `${key} duplicate slot`); positions.add(position);
      if (item.name !== undefined) text(item.name, `${key} item name`, 512);
      if (item.link !== undefined) text(item.link, `${key} item link`, 2048);
      if (item.quality !== undefined) number(item.quality, `${key} quality`, 0, 8);
      if (item.isBound !== undefined) check(typeof item.isBound === 'boolean', `${key} binding`);
    }
  }
}
