// Optional positive completion evidence, never a catalogue of uncompleted quests.
export function validateQuestHistory(section, capturedAt) {
  if (section === undefined) return;
  const check = (ok, path) => { if (!ok) throw new Error(`HammerLink quest history: invalid ${path}.`); };
  const obj = value => value !== null && !Array.isArray(value) && typeof value === 'object';
  const num = (value, min = 0, max = Number.MAX_SAFE_INTEGER) => Number.isSafeInteger(value) && value >= min && value <= max;
  check(obj(section), 'section');
  check(section.schemaVersion === 1, 'schemaVersion');
  for (const field of ['available', 'truncated']) check(typeof section[field] === 'boolean', field);
  for (const field of ['changedDuringCollection', 'enumerationRetried']) if (field in section) check(typeof section[field] === 'boolean', field);
  for (const [field, expected] of Object.entries({absenceMeans:'unknown', scope:'client_reported_completed_quest_flags', coverage:'client_completion_flags_not_lifetime_history', completionBasis:'client_reported'})) check(section[field] === expected, field);
  for (const field of ['completionDatesAvailable', 'repeatCountsAvailable']) check(section[field] === false, field);
  check(num(section.capturedAt, 1, capturedAt + 300), 'capturedAt');
  for (const field of ['collectionStartedAt','collectionFinishedAt']) if (field in section) check(num(section[field], 1, capturedAt + 3600), field);
  if ('collectionStartedAt' in section && 'collectionFinishedAt' in section) check(section.collectionStartedAt <= section.collectionFinishedAt, 'collection interval');
  if ('collectionAttempts' in section) check(num(section.collectionAttempts,1,2), 'collectionAttempts');
  for (const field of ['source','reason','titlePolicy']) if (field in section) check(typeof section[field] === 'string' && section[field].length <= 512, field);
  const reasons = section.truncationReasons;
  check(Array.isArray(reasons) && reasons.length === 0 || obj(reasons) && Object.keys(reasons).length <= 32 && Object.entries(reasons).every(([k,v]) => k.length <= 128 && v === true), 'truncationReasons');
  if ('limits' in section) check(obj(section.limits) && Object.values(section.limits).every(v => num(v)), 'limits');
  check(Array.isArray(section.entries) && section.entries.length <= 131072, 'entries');
  const seen = new Set(); let titles = 0;
  for (const entry of section.entries) {
    check(obj(entry), 'entry'); check(num(entry.questID, 1), 'questID'); check(!seen.has(entry.questID), 'duplicate questID'); seen.add(entry.questID);
    check(entry.completed === true, 'completed');
    if ('title' in entry) { check(typeof entry.title === 'string' && entry.title.length > 0 && entry.title.length <= 1024, 'title'); titles++; }
  }
  const s = section.summary;
  check(obj(s) && Object.values(s).every(v => num(v)), 'summary');
  check(s.exported === section.entries.length, 'summary.exported');
  check((s.titlesExported ?? 0) === titles, 'summary.titlesExported');
  check((s.titlesUnavailable ?? 0) + titles + (s.titlesOmittedForSize ?? 0) === section.entries.length, 'title counts');
  check(section.available || section.entries.length === 0, 'unavailable entries');
}
