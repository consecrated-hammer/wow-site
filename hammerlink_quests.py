"""Private positive client quest flags. Missing IDs always remain unknown."""
from __future__ import annotations
from typing import Any
import math
from datetime import UTC, datetime

MAX_QUESTS = 131072


class QuestHistoryUnavailable(ValueError):
    """No retained history for this authenticated account and character."""


def requested_quest_ids(value, *, required=False):
    ids = [] if value is None and not required else value
    if not isinstance(ids, list) or (required and not ids) or len(ids) > 64 or any(
        type(x) is not int or not 1 <= x <= 2**53-1 for x in ids
    ) or len(set(ids)) != len(ids):
        raise ValueError('questIds must be at most 64 unique positive integer IDs' + (' and cannot be empty' if required else ''))
    return ids


def validate_quest_history(section: Any, snapshot_captured_at: int) -> None:
    def check(ok, field):
        if not ok:
            raise ValueError(f'HammerLink quest history: invalid {field}.')

    def number(value, field, minimum=0, maximum=2**53-1):
        check(type(value) in (int, float) and math.isfinite(value) and minimum <= value <= maximum and int(value) == value, field)

    check(isinstance(section, dict), 'section')
    check(type(section.get('schemaVersion')) is int and section['schemaVersion'] == 1, 'schemaVersion')
    for field in ('available', 'truncated'):
        check(type(section.get(field)) is bool, field)
    for field in ('changedDuringCollection', 'enumerationRetried'):
        if field in section:
            check(type(section[field]) is bool, field)
    for field, expected in {'absenceMeans': 'unknown', 'scope': 'client_reported_completed_quest_flags', 'coverage': 'client_completion_flags_not_lifetime_history', 'completionBasis': 'client_reported'}.items():
        check(section.get(field) == expected, field)
    for field in ('completionDatesAvailable', 'repeatCountsAvailable'):
        check(section.get(field) is False, field)
    number(section.get('capturedAt'), 'capturedAt', 1, snapshot_captured_at + 300)
    for field in ('collectionStartedAt', 'collectionFinishedAt'):
        if field in section:
            number(section[field], field, 1, snapshot_captured_at + 3600)
    if 'collectionStartedAt' in section and 'collectionFinishedAt' in section:
        check(section['collectionStartedAt'] <= section['collectionFinishedAt'], 'collection interval')
    if 'collectionAttempts' in section:
        number(section['collectionAttempts'], 'collectionAttempts', 1, 2)
    for field in ('source', 'reason', 'titlePolicy'):
        if field in section:
            check(isinstance(section[field], str) and len(section[field]) <= 512, field)
    reasons = section.get('truncationReasons')
    check(reasons == [] or isinstance(reasons, dict) and len(reasons) <= 32 and all(isinstance(k, str) and len(k) <= 128 and v is True for k, v in reasons.items()), 'truncationReasons')
    limits = section.get('limits')
    if limits is not None:
        check(isinstance(limits, dict), 'limits')
        for key, value in limits.items():
            number(value, f'limits.{key}')
    entries = section.get('entries')
    check(isinstance(entries, list) and len(entries) <= MAX_QUESTS, 'entries')
    seen, titles = set(), 0
    for entry in entries:
        check(isinstance(entry, dict), 'entry')
        number(entry.get('questID'), 'questID', 1)
        check(entry['questID'] not in seen, 'duplicate questID')
        seen.add(entry['questID'])
        check(entry.get('completed') is True, 'completed')
        if 'title' in entry:
            check(isinstance(entry['title'], str) and 0 < len(entry['title']) <= 1024, 'title')
            titles += 1
    summary = section.get('summary')
    check(isinstance(summary, dict), 'summary')
    for key, value in summary.items():
        number(value, f'summary.{key}')
    check(summary.get('exported') == len(entries), 'summary.exported')
    check(summary.get('titlesExported', 0) == titles, 'summary.titlesExported')
    check(summary.get('titlesUnavailable', 0) + titles + summary.get('titlesOmittedForSize', 0) == len(entries), 'title counts')
    check(section['available'] or not entries, 'unavailable entries')


def quest_summary(section: dict | None) -> dict:
    if section is None:
        return {'available': False, 'absenceMeans': 'unknown', 'reason': 'Quest history was not included in this export.'}
    return {key: value for key, value in section.items() if key != 'entries'}


def quest_page(section: dict, *, query='', quest_ids=None, offset=0, limit=50) -> dict:
    if not isinstance(query, str) or len(query) > 200:
        raise ValueError('query must be at most 200 characters')
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('offset and limit are invalid')
    ids = requested_quest_ids(quest_ids)
    wanted, term = set(ids), query.strip().casefold()
    rows = sorted((e for e in section['entries'] if (not wanted or e['questID'] in wanted) and (not term or term in f"{e['questID']} {e.get('title', '')}".casefold())), key=lambda e: e['questID'])
    page = rows[offset:offset+limit]
    more = offset + len(page) < len(rows)
    observed = {e['questID']: e for e in section['entries']}
    return {'questHistory': quest_summary(section), 'entries': page, 'total': len(rows), 'offset': offset, 'limit': limit,
            'hasMore': more, 'nextOffset': offset + len(page) if more else None, 'absenceMeans': 'unknown',
            'unobservedQuestIds': sorted(wanted - {e['questID'] for e in section['entries']}),
            'requestedQuests': [{'questID': quest_id, 'status': 'completed' if quest_id in observed else 'unknown' if section.get('available') else 'unavailable',
                                 'completed': True if quest_id in observed else None,
                                 **({'title': observed[quest_id]['title']} if quest_id in observed and 'title' in observed[quest_id] else {})}
                                for quest_id in ids],
            'activeFilters': {'query': query, 'questIds': ids}}


def quest_log_snapshot(record: dict, *, quest_ids=None) -> dict:
    """Project only the existing account-scoped export's current quest log."""
    ids = requested_quest_ids(quest_ids)
    snapshot = record['snapshot']
    section = snapshot.get('questLog')
    section = section if isinstance(section, dict) else {}
    available = isinstance(section.get('entries'), list) and (section.get('available') is True or 'available' not in section)
    metadata = {'available': available, 'absenceMeans': 'unknown', 'coverage': 'captured_active_quest_log_not_quest_history',
                'truncated': section.get('truncated') is True, 'availabilityInferred': 'available' not in section}
    if isinstance(section.get('reason'), str):
        metadata['reason'] = section['reason'][:512]
    total = section.get('totalQuests')
    if type(total) is int and 0 <= total <= 2**53-1:
        metadata['totalQuests'] = total
    if not available:
        metadata.setdefault('reason', 'Quest log was omitted or unavailable in this export.')
    captured = section.get('capturedAt')
    snapshot_time = datetime.fromisoformat(record['capturedAt']).timestamp()
    if type(captured) not in (int, float) or not math.isfinite(captured) or not 0 < captured <= min(snapshot_time + 300, 253402300799) or int(captured) != captured:
        captured = None
    captured_at = datetime.fromtimestamp(captured, UTC).isoformat() if captured is not None else record['capturedAt']
    metadata['capturedAt'] = int(captured if captured is not None else snapshot_time)
    metadata['captureTimeSource'] = 'quest_log_section' if captured is not None else 'export_snapshot'
    if captured is None and section.get('capturedAt') is not None:
        metadata['invalidCapturedAt'] = True
    age = max(0, int((datetime.now(UTC) - datetime.fromisoformat(captured_at)).total_seconds()))
    wanted = set(ids)
    raw_rows = section['entries'] if available else []
    rows, seen, invalid = [], set(), 0
    number_fields = ('logIndex', 'level', 'difficultyLevel', 'suggestedGroup', 'frequency', 'campaignID', 'questClassification', 'watchType')
    bool_fields = ('isTask', 'isBounty', 'isStory', 'isHidden', 'isAutoComplete', 'isComplete', 'isFailed')
    def integer(value, minimum=0):
        return type(value) is int and minimum <= value <= 2**53-1
    for row in raw_rows[:256]:
        if not isinstance(row, dict) or not integer(row.get('questID'), 1) or row['questID'] in seen or not isinstance(row.get('title'), str) or not 0 < len(row['title']) <= 512:
            invalid += 1
            continue
        if any(row.get(k) is not None and not integer(row[k]) for k in number_fields) or any(k in row and type(row[k]) is not bool for k in bool_fields):
            invalid += 1
            continue
        objectives = row.get('objectives')
        if not isinstance(objectives, list) or len(objectives) > 64:
            invalid += 1
            continue
        clean_objectives = []
        for objective in objectives:
            if not isinstance(objective, dict) or not isinstance(objective.get('text'), str) or len(objective['text']) > 1024 or any(objective.get(k) is not None and not integer(objective[k]) for k in ('numFulfilled', 'numRequired', 'objectiveType')) or ('finished' in objective and type(objective['finished']) is not bool) or (objective.get('type') is not None and (not isinstance(objective['type'], str) or len(objective['type']) > 64)):
                break
            clean_objectives.append({k: objective[k] for k in ('text', 'type', 'finished', 'numFulfilled', 'numRequired', 'objectiveType') if k in objective and objective[k] is not None})
        if len(clean_objectives) != len(objectives):
            invalid += 1
            continue
        seen.add(row['questID'])
        clean = {k: row[k] for k in ('questID', 'title', *number_fields, *bool_fields) if k in row and row[k] is not None}
        clean['objectives'] = clean_objectives
        clean['status'] = 'failed_in_log' if row.get('isFailed') is True else 'completed_in_log' if row.get('isComplete') is True else 'active'
        if not wanted or clean['questID'] in wanted:
            rows.append(clean)
    metadata['invalidEntries'] = invalid
    metadata['partial'] = bool(invalid or len(raw_rows) > 256 or metadata['truncated'] or metadata.get('invalidCapturedAt') or (type(total) is int and total > len(seen)))
    return {
        **{key: record[key] for key in ('characterId', 'character', 'importId', 'importedAt', 'format', 'provenance')},
        'snapshotId': record['payloadSha256'], 'addonVersion': snapshot.get('addonVersion'),
        'capturedAt': captured_at, 'ageSeconds': age, 'stale': age > 31 * 86400,
        'questLog': metadata, 'entries': rows, 'total': len(rows), 'absenceMeans': 'unknown',
        'activeFilters': {'questIds': ids},
        'selectionPolicy': 'latest_import_same_as_inventory; omitted_log_is_unavailable_without_older_fallback',
        'planningNote': 'Exported active log, not live state. completed_in_log means ready to turn in, not a historical completion. Missing quests remain unknown.',
    }


def quest_progress(log: dict, history: dict | None, *, quest_ids) -> dict:
    ids = requested_quest_ids(quest_ids, required=True)
    history_available = bool(history and history['questHistory'].get('available'))
    log_available = log['questLog']['available']
    completed = {e['questID']: e for e in history['entries']} if history_available else {}
    active = {e['questID']: e for e in log['entries']} if log_available else {}
    entries = []
    for quest_id in ids:
        done, current = completed.get(quest_id), active.get(quest_id)
        status = 'completed' if done else 'active' if current else 'unknown' if history_available or log_available else 'unavailable'
        entry = {'questID': quest_id, 'status': status, 'completed': True if done else None,
                 'historyStatus': 'completed' if done else 'unknown' if history_available else 'unavailable',
                 'questLogStatus': current['status'] if current else 'unknown' if log_available else 'unavailable'}
        title = (current or {}).get('title') or (done or {}).get('title')
        if title:
            entry['title'] = title
        if current:
            entry['activeQuest'] = current
        entries.append(entry)
    history_source = {key: value for key, value in (history or {}).items()
                      if key in ('snapshotId', 'capturedAt', 'importedAt', 'format', 'addonVersion', 'provenance', 'ageSeconds', 'stale', 'questHistory')}
    if history is None:
        history_source = {'provenance': 'in_game_export', 'capturedAt': None, 'snapshotId': None,
                          'questHistory': {'available': False, 'absenceMeans': 'unknown', 'reasonCode': 'no_retained_history_capture',
                                           'reason': 'No retained quest-history capture for this account and character.'}}
    return {
        'characterId': log['characterId'], 'character': log['character'], 'entries': entries,
        'sources': {'questHistory': history_source, 'questLog': {k: v for k, v in log.items() if k not in ('entries', 'total', 'activeFilters', 'planningNote')}},
        'provenance': 'in_game_export', 'absenceMeans': 'unknown',
        'planningNote': 'Positive evidence only. Sources are separately captured exports and may have different timestamps; neither is live. A completed flag does not exclude an active repeatable quest. Missing records never prove non-completion. Quest-chain ordering and next-step advice require separate verified quest definitions.',
    }
