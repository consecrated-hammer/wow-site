import copy
import tempfile
import unittest
from pathlib import Path
from unittest import mock
from achievement_tracker import AchievementTracker
from hammerlink_quests import validate_quest_history


def fixture(count=120, stamp=1792185394):
    return {'schemaVersion': 1, 'available': True, 'truncated': False, 'absenceMeans': 'unknown',
            'scope': 'client_reported_completed_quest_flags', 'coverage': 'client_completion_flags_not_lifetime_history',
            'completionBasis': 'client_reported', 'completionDatesAvailable': False, 'repeatCountsAvailable': False,
            'capturedAt': stamp, 'truncationReasons': [], 'entries': [{'questID': i+1, 'completed': True} for i in range(count)],
            'summary': {'exported': count, 'titlesExported': 0, 'titlesUnavailable': count}}


class QuestHistoryTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.tracker = AchievementTracker(Path(self.directory.name)/'tracker.sqlite3')
        self.tracker.initialise()
        self.character = self.tracker.add_character({'region':'us','realm':'TestRealm','name':'Testhoof'}, 'alice')['id']
        self.tracker.select_character(self.character, 'bob')
        self.section = fixture()

    def save(self, section=True, stamp=None):
        snapshot = {'format': 3, 'capturedAt': stamp or self.section['capturedAt'], 'character': {'name':'Testhoof'}}
        if section:
            snapshot['questHistory'] = self.section
        return self.tracker.save_hammerlink_import('alice', self.character, snapshot)

    def read(self, **kwargs):
        return self.tracker.hammerlink_quest_history('alice', self.character, **kwargs)

    def test_paging_search_unknown_and_ownership(self):
        self.save()
        first = self.read(limit=100)
        self.assertEqual(first['total'], 120)
        self.assertTrue(first['hasMore'])
        second = self.read(limit=100, offset=first['nextOffset'], snapshot_id=first['snapshotId'])
        self.assertEqual(len(second['entries']),20)
        self.assertFalse(second['hasMore'])
        self.assertEqual(self.read(quest_ids=[1,999])['unobservedQuestIds'],[999])
        self.assertEqual(self.read(query='120')['entries'][0]['questID'],120)
        self.assertEqual(first['absenceMeans'],'unknown')
        for user in ['', 'bob']:
            with self.assertRaises(ValueError):
                self.tracker.hammerlink_quest_history(user,self.character)
        for options in [{'offset':1}, {'limit':101}, {'offset':True}, {'quest_ids':[True]}, {'query':'x'*201}]:
            with self.assertRaises(ValueError): self.read(**options)

    def test_retention_capture_order_and_pinned_pages(self):
        self.save()
        first = self.read()
        self.enterContext(mock.patch('achievement_tracker.HAMMERLINK_HISTORY_PER_CHARACTER', 10))
        for i in range(12): self.save(False, self.section['capturedAt']+i+1)
        self.assertEqual(self.read()['snapshotId'],first['snapshotId'])
        self.section = fixture(1, self.section['capturedAt']-1)
        self.save()
        self.assertEqual(self.read()['total'],120)
        self.section = fixture(0, self.section['capturedAt']+100)
        self.save()
        with self.assertRaisesRegex(ValueError,'snapshot changed'):
            self.read(offset=50,snapshot_id=first['snapshotId'])
        self.assertEqual(self.read()['total'],0)
        self.assertTrue(self.read()['questHistory']['available'])

    def test_invalid_addon_version_without_achievements(self):
        snapshot = {'format':3, 'capturedAt':self.section['capturedAt'], 'character':{'name':'Testhoof'}, 'questHistory':self.section, 'addonVersion':{}}
        with self.assertRaisesRegex(ValueError, 'addon version'):
            self.tracker.save_hammerlink_import('alice',self.character,snapshot)

    def test_invalid_and_size_fallback(self):
        invalid = [lambda s:s.update(schemaVersion=2),lambda s:s.update(absenceMeans='incomplete'),
                   lambda s:s['entries'][0].update(completed=False),lambda s:s['entries'][0].update(questID=True),
                   lambda s:s['entries'][0].update(questID=2**53),lambda s:s['entries'][0].update(title='x'*1025),
                   lambda s:s['entries'].append(s['entries'][0]),lambda s:s['summary'].update(exported=0)]
        for mutate in invalid:
            s=copy.deepcopy(self.section);mutate(s)
            with self.assertRaises(ValueError): validate_quest_history(s,s['capturedAt'])
        s=fixture(2);s['summary'].update(titlesUnavailable=0,titlesOmittedForSize=2)
        s['titlePolicy']='ids_and_status_only_for_size'
        validate_quest_history(s,s['capturedAt'])
        self.section=fixture(0);self.section.update(available=False,reason='unavailable')
        self.save();self.assertFalse(self.read()['questHistory']['available'])

    def test_large_capture_and_capture_listing(self):
        self.section=fixture(50000)
        self.save()
        self.assertEqual(self.read(limit=1)['total'],50000)
        summary=self.tracker.list_hammerlink_imports('alice')['imports'][0]
        self.assertEqual(summary['latestQuestHistoryCapture']['summary']['exported'],50000)
        self.assertNotIn('entries',summary['latestQuestHistoryCapture'])

    def test_browser_route_and_mcp_contract(self):
        from unittest.mock import patch
        import mcp_server as server
        self.save()
        with patch.object(server, 'TRACKER', self.tracker):
            result, error = server._invoke_tool('get_character_quest_history_snapshot', {'characterId':self.character,'limit':1}, {'actor':'alice'})
            self.assertFalse(error)
            self.assertEqual(len(result['entries']),1)
            inventory, error = server._invoke_tool('get_character_inventory', {'characterId':self.character}, {'actor':'alice'})
            self.assertFalse(error)
            self.assertNotIn('entries',inventory['snapshot']['questHistory'])
            self.assertEqual(inventory['snapshot']['questHistory']['readerTool'],'get_character_quest_history_snapshot')
            _, error = server._invoke_tool('get_character_quest_history_snapshot', {'characterId':self.character}, {'actor':'bob'})
            self.assertTrue(error)
