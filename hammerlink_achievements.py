"""Private client achievement snapshots, separate from Blizzard character facts."""
from __future__ import annotations

import math
from typing import Any


def validate_achievements(section: Any, snapshot_captured_at: int) -> None:
    if section is None:
        return

    def check(condition: bool, path: str) -> None:
        if not condition:
            raise ValueError(f'HammerLink achievements: invalid {path}.')

    def obj(value: Any, path: str) -> dict:
        check(isinstance(value, dict), path)
        return value

    def num(value: Any, path: str, minimum: int = 0, maximum: int = 2**53 - 1, integer: bool = True) -> None:
        check(type(value) in (int, float) and math.isfinite(value) and minimum <= value <= maximum and (not integer or int(value) == value), path)

    def text(value: Any, path: str, maximum: int = 4096) -> None:
        check(isinstance(value, str) and len(value) <= maximum, path)

    def fields(value: dict, names: tuple, kind, path: str) -> None:
        for name in names:
            if name in value:
                kind(value[name], f'{path}.{name}')

    def boolean(value: Any, path: str) -> None:
        check(type(value) is bool, path)

    def sequence(value: Any, path: str, maximum: int) -> list:
        check(isinstance(value, list) and len(value) <= maximum, path)
        return value

    def state(value: dict, field: str, flag: str) -> None:
        expected = 'complete' if value.get(flag) is True else 'incomplete' if value.get(flag) is False else 'unknown'
        check(value.get(field) == expected, field)

    def category(value: Any) -> None:
        value = obj(value, 'category')
        num(value.get('id'), 'category ID', 1)
        if 'name' in value:
            text(value['name'], 'category name', 512)
        if 'parentID' in value:
            num(value['parentID'], 'category parent ID', -1)
        fields(value, ('flags',), num, 'category')

    section = obj(section, 'section')
    check(type(section.get('schemaVersion')) is int and section['schemaVersion'] == 1, 'schemaVersion')
    num(section.get('capturedAt'), 'capturedAt', 1, snapshot_captured_at + 300)
    boolean(section.get('available'), 'available')
    boolean(section.get('truncated'), 'truncated')
    fields(section, ('changedDuringCollection',), boolean, 'section')
    check(section.get('absenceMeans') == 'unknown_never_completed', 'absenceMeans')
    check(section.get('completionBasis') == 'client_account_completion', 'completionBasis')
    check(section.get('criteriaCompletionBasis') == 'client_reported_scope_unknown', 'criteriaCompletionBasis')
    for name in ('scope', 'coverage', 'hiddenCoverage', 'reason'):
        if name in section:
            text(section[name], name, 512)
    for name in ('collectionStartedAt', 'collectionFinishedAt'):
        if name in section:
            num(section[name], name, 1, snapshot_captured_at + 300)
    if 'collectionStartedAt' in section and 'collectionFinishedAt' in section:
        check(section['collectionStartedAt'] <= section['collectionFinishedAt'], 'collection interval')
    filters = obj(section.get('filters'), 'filters')
    check(filters.get('scope') in ('all', 'dungeons', 'currentExpansion', 'incomplete', 'selected'), 'filter scope')
    for name in ('categoryIDs', 'expansionCategoryIDs'):
        values = sequence(filters.get(name), name, 1024)
        for value in values:
            num(value, name, 1)
        check(len(set(values)) == len(values), f'{name} duplicates')
    fields(filters, ('clientExpansionLevel',), num, 'filters')
    if 'expansionSelection' in filters:
        text(filters['expansionSelection'], 'expansion selection', 128)
    categories = sequence(section.get('categories'), 'categories', 1024)
    for value in categories:
        category(value)
    check(len({value['id'] for value in categories}) == len(categories), 'duplicate category IDs')
    for value in sequence(section.get('failedCategories'), 'failedCategories', 2048):
        obj(value, 'failed category')
        num(value.get('categoryID'), 'failed category ID', 1)
        if 'reason' in value:
            text(value['reason'], 'failed category reason', 512)
        if 'index' in value:
            num(value['index'], 'failed category index', 1)
    for value in sequence(section.get('failedAchievements'), 'failedAchievements', 256):
        num(value, 'failed achievement ID', 1)
    reasons = section.get('truncationReasons')
    check(reasons == [] or isinstance(reasons, dict), 'truncationReasons')
    if isinstance(reasons, dict):
        check(len(reasons) <= 32, 'truncationReasons')
        for key, value in reasons.items():
            text(key, 'truncation reason', 128)
            check(value is True, 'truncation reason flag')
    summary = obj(section.get('summary'), 'summary')
    for key, value in summary.items():
        num(value, f'summary.{key}')
    entries = sequence(section.get('entries'), 'entries', 8192)
    seen = set()
    counts = dict(complete=0, incomplete=0, unknown=0, criteriaExported=0, exported=len(entries))
    for value in entries:
        obj(value, 'entry')
        num(value.get('achievementID'), 'achievement ID', 1)
        check(value['achievementID'] not in seen, 'duplicate achievement ID')
        seen.add(value['achievementID'])
        text(value.get('name'), 'achievement name', 512)
        check(bool(value['name']), 'achievement name')
        fields(value, ('description',), text, 'achievement')
        num(value.get('categoryID'), 'category ID', 1)
        for name in ('categoryName', 'parentCategoryName'):
            if name in value:
                text(value[name], name, 512)
        if 'parentCategoryID' in value:
            num(value['parentCategoryID'], 'parent category ID', -1)
        fields(value, ('completed', 'completedByCharacter', 'accountWide', 'hiddenWhenIncomplete', 'featOfStrength', 'legacy', 'criteriaAvailable', 'criteriaTruncated', 'categoryPathComplete'), boolean, 'achievement')
        state(value, 'completionState', 'completed')
        state(value, 'characterCompletionState', 'completedByCharacter')
        expected = 'account_wide_warband' if value.get('accountWide') is True else 'character_specific' if value.get('accountWide') is False else 'unknown'
        check(value.get('ownership') == expected, 'ownership')
        counts[value['completionState']] += 1
        fields(value, ('rawFlags', 'criteriaTotal'), num, 'achievement')
        for item in sequence(value.get('categoryPath'), 'categoryPath', 64):
            category(item)
        if 'completionDate' in value:
            date = obj(value['completionDate'], 'completionDate')
            num(date.get('month'), 'completion month', 1, 12)
            num(date.get('day'), 'completion day', 1, 31)
            num(date.get('year'), 'completion year', 0, 9999)
            check(date.get('yearBasis') == 'client_year_since_2000', 'completion year basis')
        criteria = sequence(value.get('criteria'), 'criteria', 256)
        counts['criteriaExported'] += len(criteria)
        check(counts['criteriaExported'] <= 32768, 'total criteria')
        indices = set()
        for item in criteria:
            obj(item, 'criterion')
            num(item.get('index'), 'criterion index', 1)
            check(item['index'] not in indices, 'duplicate criterion index')
            indices.add(item['index'])
            fields(item, ('criteriaID', 'criteriaType', 'rawFlags', 'assetID'), num, 'criterion')
            for name in ('current', 'required'):
                if name in item:
                    num(item[name], name, integer=False)
            fields(item, ('description', 'progressText'), text, 'criterion')
            fields(item, ('completed', 'available'), boolean, 'criterion')
            state(item, 'completionState', 'completed')
    for key, value in counts.items():
        check(summary.get(key) == value, f'summary.{key}')


def achievement_summary(section: dict | None, *, include_categories: bool = False) -> dict:
    if not section:
        return {'available': False, 'reason': 'Achievements were not included in this export.', 'absenceMeans': 'unknown_never_completed'}
    excluded = {'entries'} if include_categories else {'entries', 'categories'}
    return {**{key: value for key, value in section.items() if key not in excluded}, 'categoryCount': len(section.get('categories', []))}


def achievement_page(section: dict, *, completion: str = 'all', category_ids: list[int] | None = None,
                     query: str = '', offset: int = 0, limit: int = 50, include_criteria: bool = True) -> dict:
    if completion not in ('all', 'complete', 'incomplete', 'unknown'):
        raise ValueError('completion must be all, complete, incomplete or unknown')
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('achievement page requires offset >= 0 and limit between 1 and 100')
    if not isinstance(query, str) or len(query) > 200 or type(include_criteria) is not bool:
        raise ValueError('invalid achievement search options')
    roots = category_ids or []
    if not isinstance(roots, list) or len(roots) > 64 or any(type(value) is not int or value < 1 for value in roots):
        raise ValueError('categoryIds must be a bounded list of positive IDs')
    terms = query.casefold().strip()
    rows = []
    for entry in section.get('entries', []):
        if completion != 'all' and entry['completionState'] != completion:
            continue
        if roots and not set(roots).intersection([entry['categoryID'], *[item['id'] for item in entry['categoryPath']]]):
            continue
        searchable = ' '.join(str(entry.get(key, '')) for key in ('achievementID', 'name', 'description', 'categoryName', 'parentCategoryName'))
        searchable += ' ' + ' '.join(str(item.get('description', '')) for item in entry['criteria'])
        if terms and terms not in searchable.casefold():
            continue
        rows.append(entry)
    rows.sort(key=lambda entry: (entry['categoryID'], entry['achievementID']))
    page = rows[offset:offset + limit]
    if not include_criteria:
        page = [{key: value for key, value in entry.items() if key != 'criteria'} for entry in page]
    return {
        'achievements': achievement_summary(section, include_categories=True), 'entries': page, 'total': len(rows),
        'offset': offset, 'limit': limit, 'hasMore': offset + len(page) < len(rows),
        'nextOffset': offset + len(page) if offset + len(page) < len(rows) else None,
        'activeFilters': {'completion': completion, 'categoryIds': roots, 'query': query, 'includeCriteria': include_criteria},
        'absenceMeans': 'unknown_never_completed', 'completionBasis': 'client_account_completion',
        'characterCompletionBasis': 'completedByCharacter_only',
    }
