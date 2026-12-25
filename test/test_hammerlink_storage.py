import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from achievement_tracker import AchievementTracker
from hammerlink_storage import validate_storage, storage_summary


def snapshot(count=120):
    return {'format': 3, 'capturedAt': 1793500000, 'character': {'name': 'Testhoof'}, 'exportOptions': {'bank': True}, 'bank': {
        'schemaVersion': 1, 'scope': 'character_bank', 'available': True, 'partial': False, 'cached': True,
        'coverage': 'client_observed_slots', 'absenceMeans': 'unknown', 'capturedAt': 1793400000, 'observedBy': 'forever:Player-Test',
        'tabs': [{'id': 20, 'status': 'observed', 'capturedAt': 1793400000, 'slots': 200}],
        'entries': [{'bag': 20, 'slot': i+1, 'itemID': 100+i, 'name': f'Cloth {i}', 'stackCount': i+1} for i in range(count)],
    }}


class StorageTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.tracker = AchievementTracker(Path(self.directory.name)/'tracker.sqlite3')
        self.tracker.initialise()
        self.character = self.tracker.add_character({'region':'us','realm':'TestRealm','name':'Testhoof'}, 'alice')['id']
        self.tracker.select_character(self.character, 'bob')
        self.snapshot = snapshot()

    def save(self):
        return self.tracker.save_hammerlink_import('alice', self.character, self.snapshot)

    def read(self, **filters):
        return self.tracker.hammerlink_storage('alice', self.character, 'bank', **filters)

    def test_save_summary_paging_search_and_pin(self):
        self.save()
        listed = self.tracker.list_hammerlink_imports('alice')['imports'][0]
        self.assertEqual(listed['storage']['bank']['itemCount'], 120)
        first = self.read(limit=100)
        self.assertTrue(first['hasMore'])
        self.assertEqual(first['capturedAt'], 1793400000)
        second = self.read(offset=first['nextOffset'], limit=100, snapshot_id=first['snapshotId'])
        self.assertEqual(len(second['entries']), 20)
        self.assertFalse(second['hasMore'])
        self.assertEqual(self.read(item_ids=[100,999])['unobservedItemIds'],[999])
        self.assertEqual(self.read(query='Cloth 119')['entries'][0]['itemID'], 219)
        self.snapshot['bank']['entries'][0]['stackCount'] = 999
        self.save()
        with self.assertRaisesRegex(ValueError, 'snapshot changed'):
            self.read(offset=100, snapshot_id=first['snapshotId'])

    def test_large_bank_is_paged_without_dropping_stacks(self):
        section = self.snapshot['bank']
        section['tabs'] = [{'id':20+i,'status':'observed','slots':200,'capturedAt':section['capturedAt']} for i in range(20)]
        section['entries'] = [{'bag':20+i//200,'slot':i%200+1,'itemID':100+i,'stackCount':i+1} for i in range(4000)]
        self.save()
        seen, offset, pin = [], 0, None
        while True:
            page = self.read(limit=100,offset=offset,snapshot_id=pin)
            seen.extend(page['entries']); pin = page['snapshotId']
            if not page['hasMore']: break
            offset = page['nextOffset']
        self.assertEqual(len(seen),4000)
        self.assertEqual(seen[-1]['stackCount'],4000)

    def test_private_and_bounded(self):
        self.save()
        for user in ['', 'bob']:
            with self.subTest(user=user), self.assertRaises(ValueError):
                self.tracker.hammerlink_storage(user,self.character,'bank')
        for options in [{'offset':1}, {'offset':True}, {'limit':101}, {'item_ids':[True]}, {'query':'x'*201}]:
            with self.subTest(options=options), self.assertRaises(ValueError): self.read(**options)

    def test_mixed_age_tabs_keep_old_items_and_stale_metadata(self):
        section = self.snapshot['bank']
        section['partial'] = True
        section['tabs'][0]['status'] = 'cached'
        section['capturedAt'] = self.snapshot['capturedAt']
        self.save()
        with patch('hammerlink_storage.time.time',return_value=self.snapshot['capturedAt']):
            result = self.read()
        self.assertTrue(result['stale'])
        self.assertEqual(result['oldestTabCapturedAt'],1793400000)
        self.assertEqual(result['ageSeconds'],100000)
        self.assertEqual(result['latestObservationAgeSeconds'],0)
        self.assertEqual(len(result['entries']),50)

    def test_link_names_and_old_malformed_sections(self):
        self.snapshot['bank']['entries'][0].pop('name')
        self.snapshot['bank']['entries'][0]['link'] = '|Hitem:100|h[Special cloth]|h'
        self.save()
        self.assertEqual(self.read(query='special cloth')['entries'][0]['itemID'],100)
        for section in [[], {}, 'old malformed storage', {'entries': [], 'tabs': [], 'available':True, 'capturedAt':'yesterday'}, {'entries': [], 'tabs':None, 'capturedAt':123}, {'entries':[], 'tabs':[{'capturedAt':'bad'}], 'capturedAt':123}]:
            self.assertFalse(storage_summary(section)['available'])
        value = copy.deepcopy(self.snapshot)
        value['bank']['available'] = False
        value['bank']['entries'] = []
        value['bank'].pop('capturedAt')
        with self.assertRaises(ValueError): validate_storage(value)

    def test_omitted_storage_does_not_merge_old_items(self):
        self.save()
        self.snapshot.pop('bank')
        self.save()
        result = self.read()
        self.assertFalse(result['available'])
        self.assertEqual(result['entries'], [])
        self.assertEqual(result['absenceMeans'], 'unknown')

    def test_shared_scope_quantities_and_partial_tabs_preserved(self):
        section = self.snapshot.pop('bank')
        section['scope'], section['partial'] = 'guild_bank', True
        section['guildName'], section['guildKey'] = 'Test Guild', 'Test Guild@Realm'
        for entry in section['entries']:
            entry['tab'] = entry.pop('bag')
        section['tabs'][0]['slots'] = 98
        section['entries'] = section['entries'][:98]
        section['tabs'].append({'id':21, 'status':'not_viewable'})
        self.snapshot['guildBank'] = section
        self.save()
        result = self.tracker.hammerlink_storage('alice', self.character, 'guildBank')
        self.assertEqual(result['scope'], 'guild_bank')
        self.assertTrue(result['partial'])
        self.assertEqual(result['tabs'][1]['status'], 'not_viewable')
        self.assertEqual(result['entries'][0]['stackCount'], 1)

    def test_validation_and_stale_clock(self):
        validate_storage(self.snapshot)
        with patch('hammerlink_storage.time.time', return_value=1793500000):
            summary = storage_summary(self.snapshot['bank'])
        self.assertTrue(summary['stale'])
        self.assertEqual(summary['ageSeconds'],100000)
        changes = [lambda s:s['bank'].update(scope='account_bank'), lambda s:s.update(bank=None),
                   lambda s:s['bank']['entries'][0].update(stackCount=0),
                   lambda s:s['bank']['entries'].append(copy.deepcopy(s['bank']['entries'][0])),
                   lambda s:s['bank'].update(capturedAt=s['capturedAt']+301),
                   lambda s:s['bank']['tabs'][0].update(status='not_viewable'),
                   lambda s:s['exportOptions'].update(bank='yes')]
        for change in changes:
            value = copy.deepcopy(self.snapshot); change(value)
            with self.assertRaises(ValueError): validate_storage(value)

    def test_mcp_storage_reader_and_inventory_metadata(self):
        import mcp_server as server
        self.save()
        with patch.object(server, 'TRACKER', self.tracker), patch.object(server, 'AUDIT_LOG_PATH', Path(self.directory.name)/'requests.log'):
            result, error = server._invoke_tool('get_character_storage_snapshot', {'characterId':self.character,'storage':'bank','limit':100}, {'actor':'alice'})
            self.assertFalse(error)
            self.assertEqual(len(result['entries']),100)
            inventory, error = server._invoke_tool('get_character_inventory', {'characterId':self.character}, {'actor':'alice'})
            self.assertFalse(error)
            self.assertNotIn('entries',inventory['snapshot']['bank'])
            self.assertEqual(inventory['snapshot']['bank']['readerTool'],'get_character_storage_snapshot')
            _, denied = server._invoke_tool('get_character_storage_snapshot', {'characterId':self.character,'storage':'bank'}, {'actor':'bob'})
            self.assertTrue(denied)
            _, denied = server._invoke_tool('get_character_storage_snapshot', {'characterId':self.character,'storage':'bank'}, {})
            self.assertTrue(denied)
        self.assertIn('get_character_storage_snapshot',server.TOOLS)
        self.assertIn('unknown',server.TOOLS['get_character_storage_snapshot'].description)


if __name__ == '__main__': unittest.main()
