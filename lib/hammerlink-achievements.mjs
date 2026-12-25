// Achievement schema 1 is additive to HL1 format 3. Missing rows are unknown.
export function validateAchievements(section, snapshotCapturedAt) {
  if (section === undefined) return;
  const invalid = (path) => { throw new Error(`HammerLink achievements: invalid ${path}.`); };
  const obj = (value, path) => {
    if (!value || typeof value !== 'object' || Array.isArray(value)) invalid(path);
  };
  const num = (value, path, min = 0, max = Number.MAX_SAFE_INTEGER, integer = true) => {
    if (typeof value !== 'number' || !Number.isFinite(value) || value < min || value > max || (integer && !Number.isSafeInteger(value))) invalid(path);
  };
  const text = (value, path, max = 4096) => {
    if (value !== undefined && (typeof value !== 'string' || value.length > max)) invalid(path);
  };
  const bool = (value, path) => {
    if (value !== undefined && typeof value !== 'boolean') invalid(path);
  };
  const list = (value, path, max) => {
    if (!Array.isArray(value) || value.length > max) invalid(path);
    return value;
  };
  const state = (value, flag, path) => {
    if (!['complete', 'incomplete', 'unknown'].includes(value) || value !== (flag === true ? 'complete' : flag === false ? 'incomplete' : 'unknown')) invalid(path);
  };
  const ids = (value, path) => {
    const values = list(value, path, 1024);
    values.forEach((id) => num(id, path, 1));
    if (new Set(values).size !== values.length) invalid(`${path} duplicates`);
  };
  obj(section, 'section');
  if (section.schemaVersion !== 1) invalid('schemaVersion');
  num(section.capturedAt, 'capturedAt', 1, snapshotCapturedAt + 300);
  for (const field of ['available', 'truncated', 'changedDuringCollection']) bool(section[field], field);
  if (typeof section.available !== 'boolean' || typeof section.truncated !== 'boolean') invalid('availability/truncation');
  if (section.absenceMeans !== 'unknown_never_completed') invalid('absenceMeans');
  if (section.completionBasis !== 'client_account_completion' || section.criteriaCompletionBasis !== 'client_reported_scope_unknown') invalid('completion basis');
  for (const field of ['scope', 'coverage', 'hiddenCoverage', 'reason']) text(section[field], field, 512);
  for (const field of ['collectionStartedAt', 'collectionFinishedAt']) if (section[field] !== undefined) num(section[field], field, 1, snapshotCapturedAt + 300);
  if (section.collectionStartedAt !== undefined && section.collectionFinishedAt !== undefined && section.collectionStartedAt > section.collectionFinishedAt) invalid('collection interval');
  obj(section.filters, 'filters');
  if (!['all', 'dungeons', 'currentExpansion', 'incomplete', 'selected'].includes(section.filters.scope)) invalid('filter scope');
  for (const field of ['categoryIDs', 'expansionCategoryIDs']) ids(section.filters[field], `filters.${field}`);
  text(section.filters.expansionSelection, 'expansion selection', 128);
  if (section.filters.clientExpansionLevel !== undefined) num(section.filters.clientExpansionLevel, 'client expansion level');
  const category = (value, path) => {
    obj(value, path); num(value.id, `${path}.id`, 1);
    text(value.name, `${path}.name`, 512);
    if (value.parentID !== undefined) num(value.parentID, `${path}.parentID`, -1);
    if (value.flags !== undefined) num(value.flags, `${path}.flags`);
  };
  const categories = list(section.categories, 'categories', 1024);
  categories.forEach((value) => category(value, 'category'));
  if (new Set(categories.map((value) => value.id)).size !== categories.length) invalid('duplicate category IDs');
  list(section.failedCategories, 'failedCategories', 2048).forEach((value) => {
    obj(value, 'failed category'); num(value.categoryID, 'failed category ID', 1); text(value.reason, 'failed category reason', 512);
    if (value.index !== undefined) num(value.index, 'failed category index', 1);
  });
  list(section.failedAchievements, 'failedAchievements', 256).forEach((id) => num(id, 'failed achievement ID', 1));
  // Lua serialises an empty table as []; nonempty reason sets are objects.
  if (Array.isArray(section.truncationReasons)) {
    if (section.truncationReasons.length) invalid('truncationReasons');
  } else {
    obj(section.truncationReasons, 'truncationReasons');
    if (Object.keys(section.truncationReasons).length > 32) invalid('truncationReasons');
    for (const [key, value] of Object.entries(section.truncationReasons)) {
      text(key, 'truncation reason', 128); if (value !== true) invalid('truncation reason flag');
    }
  }
  obj(section.summary, 'summary');
  for (const [key, value] of Object.entries(section.summary)) num(value, `summary.${key}`);
  const entries = list(section.entries, 'entries', 8192);
  let criteriaCount = 0;
  const counts = { complete: 0, incomplete: 0, unknown: 0 };
  const seen = new Set();
  for (const entry of entries) {
    obj(entry, 'entry'); num(entry.achievementID, 'achievement ID', 1);
    if (seen.has(entry.achievementID)) invalid('duplicate achievement ID');
    seen.add(entry.achievementID);
    if (typeof entry.name !== 'string' || !entry.name) invalid('achievement name');
    text(entry.name, 'achievement name', 512); text(entry.description, 'achievement description');
    num(entry.categoryID, 'category ID', 1);
    text(entry.categoryName, 'category name', 512); text(entry.parentCategoryName, 'parent category name', 512);
    if (entry.parentCategoryID !== undefined) num(entry.parentCategoryID, 'parent category ID', -1);
    for (const field of ['completed', 'completedByCharacter', 'accountWide', 'hiddenWhenIncomplete', 'featOfStrength', 'legacy', 'criteriaAvailable', 'criteriaTruncated', 'categoryPathComplete']) bool(entry[field], field);
    state(entry.completionState, entry.completed, 'completionState');
    state(entry.characterCompletionState, entry.completedByCharacter, 'characterCompletionState');
    if (!['account_wide_warband', 'character_specific', 'unknown'].includes(entry.ownership) || entry.ownership !== (entry.accountWide === true ? 'account_wide_warband' : entry.accountWide === false ? 'character_specific' : 'unknown')) invalid('ownership');
    counts[entry.completionState] += 1;
    for (const field of ['rawFlags', 'criteriaTotal']) if (entry[field] !== undefined) num(entry[field], field);
    list(entry.categoryPath, 'categoryPath', 64).forEach((value) => category(value, 'category path'));
    if (entry.completionDate !== undefined) {
      obj(entry.completionDate, 'completionDate');
      num(entry.completionDate.month, 'completion month', 1, 12);
      num(entry.completionDate.day, 'completion day', 1, 31);
      num(entry.completionDate.year, 'completion year', 0, 9999);
      if (entry.completionDate.yearBasis !== 'client_year_since_2000') invalid('completion year basis');
    }
    const criteria = list(entry.criteria, 'criteria', 256);
    criteriaCount += criteria.length;
    if (criteriaCount > 32768) invalid('total criteria');
    const indices = new Set();
    for (const criterion of criteria) {
      obj(criterion, 'criterion'); num(criterion.index, 'criterion index', 1);
      if (indices.has(criterion.index)) invalid('duplicate criterion index');
      indices.add(criterion.index);
      for (const field of ['criteriaID', 'criteriaType', 'rawFlags', 'assetID']) if (criterion[field] !== undefined) num(criterion[field], field);
      for (const field of ['current', 'required']) if (criterion[field] !== undefined) num(criterion[field], field, 0, Number.MAX_SAFE_INTEGER, false);
      text(criterion.description, 'criterion description'); text(criterion.progressText, 'criterion progress text');
      bool(criterion.completed, 'criterion completed'); bool(criterion.available, 'criterion available');
      state(criterion.completionState, criterion.completed, 'criterion completionState');
    }
  }
  for (const [key, value] of Object.entries({ exported: entries.length, ...counts, criteriaExported: criteriaCount })) if (section.summary[key] !== value) invalid(`summary.${key}`);
}
