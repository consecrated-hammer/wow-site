"""Private, timestamped bank observations. Missing records remain unknown."""
from __future__ import annotations

import time

STORAGE_SCOPES = {'bank': 'character_bank', 'warbandBank': 'account_bank', 'guildBank': 'guild_bank', 'voidStorage': 'character_void_storage'}


def validate_storage(snapshot: dict) -> None:
    def check(ok, field):
        if not ok:
            raise ValueError(f'HammerLink storage: invalid {field}.')

    def number(value, field, minimum=0, maximum=2**53-1):
        check(type(value) is int and minimum <= value <= maximum, field)

    def text(value, field, maximum=512):
        check(isinstance(value, str) and len(value) <= maximum, field)

    for key, scope in STORAGE_SCOPES.items():
        options = snapshot.get('exportOptions') or {}
        if key in options:
            check(type(options[key]) is bool, f'{key} option')
        if key not in snapshot:
            continue
        value = snapshot[key]
        check(isinstance(value, dict), key)
        check(type(value.get('schemaVersion')) is int and value['schemaVersion'] == 1 and value.get('scope') == scope and value.get('absenceMeans') == 'unknown', f'{key} schema/scope')
        for flag in ('available', 'partial'):
            check(type(value.get(flag)) is bool, f'{key}.{flag}')
        if 'cached' in value:
            check(value['cached'] is True, f'{key}.cached')
        for field in ('reason', 'observedBy', 'guildKey', 'guildName'):
            if field in value:
                text(value[field], f'{key}.{field}')
        if value['available']:
            check(value.get('cached') is True and value.get('coverage') == 'client_observed_slots', f'{key} provenance')
            number(value.get('capturedAt'), f'{key}.capturedAt', 1, snapshot['capturedAt'] + 300)
        tabs, entries = value.get('tabs'), value.get('entries')
        check(isinstance(tabs, list) and len(tabs) <= 20, f'{key}.tabs')
        check(isinstance(entries, list) and len(entries) <= 4096, f'{key}.entries')
        check(value['available'] or not entries, f'{key} unavailable items')
        by_id = {}
        for tab in tabs:
            check(isinstance(tab, dict), f'{key} tab')
            number(tab.get('id'), f'{key} tab ID', -10, 1000)
            check(tab['id'] not in by_id, f'{key} duplicate tab')
            check(tab.get('status') in ('observed', 'cached', 'partial', 'unavailable', 'unobserved', 'not_viewable'), f'{key} tab status')
            if 'name' in tab:
                text(tab['name'], f'{key} tab name', 256)
            if 'capturedAt' in tab:
                number(tab['capturedAt'], f'{key} tab time', 1, value.get('capturedAt', snapshot['capturedAt'] + 300))
            if tab['status'] in ('observed', 'cached', 'partial'):
                number(tab.get('capturedAt'), f'{key} observed tab time', 1, value.get('capturedAt', 0))
            if 'slots' in tab:
                number(tab['slots'], f'{key} tab slots', 1, 200)
            check(value['partial'] or tab['status'] == 'observed', f'{key} incomplete tab coverage')
            by_id[tab['id']] = tab
        positions = set()
        for item in entries:
            check(isinstance(item, dict), f'{key} item')
            check('itemID' in item or 'battlePetSpeciesID' in item, f'{key} item identity')
            if 'itemID' in item:
                number(item['itemID'], f'{key} item ID', 1)
            if 'battlePetSpeciesID' in item:
                number(item['battlePetSpeciesID'], f'{key} pet species ID', 1)
            number(item.get('stackCount'), f'{key} quantity', 1, 1_000_000_000)
            location = item.get('bag' if key in ('bank', 'warbandBank') else 'tab')
            number(location, f'{key} location', -10, 1000)
            tab = by_id.get(location)
            check(tab is not None and tab['status'] in ('observed', 'cached', 'partial'), f'{key} item tab')
            number(item.get('slot'), f'{key} slot', 1, tab.get('slots', 80 if key == 'voidStorage' else 98 if key == 'guildBank' else 200))
            position = (location, item['slot'])
            check(position not in positions, f'{key} duplicate slot')
            positions.add(position)
            if 'name' in item:
                text(item['name'], f'{key} item name')
            if 'link' in item:
                text(item['link'], f'{key} item link', 2048)
            if 'quality' in item:
                number(item['quality'], f'{key} quality', 0, 8)
            if 'isBound' in item:
                check(type(item['isBound']) is bool, f'{key} binding')


def storage_summary(section: dict | None) -> dict:
    if section is None:
        return {'available': False, 'absenceMeans': 'unknown', 'reason': 'Storage was not included in this export.', 'itemCount': 0}
    invalid = {'available': False, 'absenceMeans': 'unknown', 'reason': 'This older storage section is invalid; import a fresh export.', 'itemCount': 0}
    if not isinstance(section, dict) or not isinstance(section.get('entries'), list) or not isinstance(section.get('tabs'), list):
        return invalid
    stamp = section.get('capturedAt')
    if stamp is not None and (type(stamp) is not int or not 1 <= stamp <= 2**53-1):
        return invalid
    if section.get('available') is True and stamp is None:
        return invalid
    tab_stamps = []
    for tab in section['tabs']:
        if not isinstance(tab, dict):
            return invalid
        tab_stamp = tab.get('capturedAt')
        if tab_stamp is not None:
            if type(tab_stamp) is not int or not 1 <= tab_stamp <= 2**53-1:
                return invalid
            tab_stamps.append(tab_stamp)
    result = {key: value for key, value in section.items() if key != 'entries'}
    result['itemCount'] = len(section['entries'])
    result['oldestTabCapturedAt'] = min([stamp, *tab_stamps]) if stamp else min(tab_stamps, default=None)
    oldest = result['oldestTabCapturedAt']
    current = time.time()
    result['latestObservationAgeSeconds'] = max(0, int(current - stamp)) if stamp else None
    result['ageSeconds'] = max(0, int(current - oldest)) if oldest else None
    result['stale'] = result['ageSeconds'] > 86400 if oldest else None
    return result


def storage_page(detail: dict, storage: str, *, query='', item_ids=None, offset=0, limit=50, snapshot_id=None) -> dict:
    if storage not in STORAGE_SCOPES:
        raise ValueError('Choose bank, warbandBank, guildBank or voidStorage.')
    if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 100:
        raise ValueError('Invalid storage pagination.')
    if not isinstance(query, str) or len(query) > 200:
        raise ValueError('Invalid storage query.')
    if item_ids is not None and (not isinstance(item_ids, list) or len(item_ids) > 64 or any(type(i) is not int or not 1 <= i <= 2**53-1 for i in item_ids)):
        raise ValueError('Invalid storage item IDs.')
    current_id = detail['payloadSha256']
    if offset and snapshot_id is None:
        raise ValueError('Pass snapshotId for subsequent storage pages.')
    if snapshot_id is not None and snapshot_id != current_id:
        raise ValueError('Storage snapshot changed; restart from offset 0.')
    section = detail['snapshot'].get(storage)
    invalid = False
    if section is not None:
        try:
            validate_storage({'capturedAt': detail['snapshot']['capturedAt'], storage: section})
        except (ValueError, TypeError, KeyError):
            section, invalid = None, True
    rows = (section or {}).get('entries', [])
    wanted = set(item_ids) if item_ids is not None else None
    needle = query.strip().casefold()
    filtered = [row for row in rows if (wanted is None or row.get('itemID') in wanted)
                and (not needle or needle in str(row.get('itemID', row.get('battlePetSpeciesID', ''))) or needle in row.get('name', '').casefold() or needle in row.get('link', '').casefold())]
    page = filtered[offset:offset+limit]
    summary = storage_summary(section)
    if invalid: summary['reason'] = 'This older storage section is invalid; import a fresh export.'
    return {**summary, 'storage': storage, 'characterId': detail['characterId'],
            'snapshotId': current_id, 'exportCapturedAt': detail['capturedAt'], 'entries': page,
            'total': len(filtered), 'offset': offset, 'limit': limit,
            'hasMore': offset + len(page) < len(filtered),
            'nextOffset': offset + len(page) if offset + len(page) < len(filtered) else None,
            'unobservedItemIds': sorted(wanted - {row.get('itemID') for row in rows}) if wanted is not None else [],
            'provenance': 'in_game_export'}
