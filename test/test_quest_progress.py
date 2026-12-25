import copy
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from test_hammerlink_quests import fixture
from achievement_tracker import AchievementTracker
import mcp_server as server
from jsonschema import Draft202012Validator


class QuestProgressTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.tracker = AchievementTracker(Path(self.directory.name) / 'tracker.sqlite3')
        self.tracker.initialise()
        self.character = self.tracker.add_character({'region': 'us', 'realm': 'TestRealm', 'name': 'Testhoof'}, 'alice')['id']
        self.tracker.select_character(self.character, 'bob')
        self.history = fixture(174)
        self.history['entries'][-1] = {'questID': 6121, 'title': 'Completed quest', 'completed': True}
        self.history['summary'].update(titlesExported=1, titlesUnavailable=173)
        self.log = {'available': True, 'truncated': False, 'capturedAt': self.history['capturedAt'] - 12,
                    'totalQuests': 17, 'entries': [{'questID': 6122, 'title': 'Active quest', 'level': 14,
                    'isComplete': False, 'objectives': [{'text': 'Targets: 1/5', 'numFulfilled': 1, 'numRequired': 5, 'finished': False}]}]
                    + [{'questID': 7000 + i, 'title': f'Quest {i}', 'level': 12, 'isComplete': True, 'objectives': []} for i in range(16)]}
        self.save()

    def save(self, *, user='alice', history=True, log=True, stamp=None):
        snapshot = {'format': 3, 'capturedAt': stamp or self.history['capturedAt'], 'character': {'name': 'Testhoof'}, 'addonVersion': '0.12.1'}
        if history: snapshot['questHistory'] = copy.deepcopy(self.history)
        if log: snapshot['questLog'] = copy.deepcopy(self.log)
        return self.tracker.save_hammerlink_import(user, self.character, snapshot)

    def progress(self, ids=None, user='alice'):
        return self.tracker.hammerlink_quest_progress(user, self.character, quest_ids=ids or [6121, 6122, 6123, 6124, 6125])

    def test_full_history_and_targeted_states(self):
        first = self.tracker.hammerlink_quest_history('alice', self.character, limit=100)
        second = self.tracker.hammerlink_quest_history('alice', self.character, limit=100, offset=100, snapshot_id=first['snapshotId'])
        self.assertEqual(len(first['entries']) + len(second['entries']), 174)
        result = self.progress()
        self.assertEqual([e['status'] for e in result['entries']], ['completed', 'active', 'unknown', 'unknown', 'unknown'])
        self.assertIs(result['entries'][0]['completed'], True)
        self.assertIsNone(result['entries'][1]['completed'])
        self.assertEqual(result['entries'][1]['activeQuest']['objectives'][0]['numFulfilled'], 1)
        self.assertNotEqual(result['sources']['questHistory']['capturedAt'], result['sources']['questLog']['capturedAt'])
        self.assertEqual(result['absenceMeans'], 'unknown')
        self.assertEqual(result['provenance'], 'in_game_export')
        filtered = self.tracker.hammerlink_quest_history('alice', self.character, quest_ids=[6121, 6125], query='no match')
        self.assertEqual(filtered['entries'], [])
        self.assertEqual([e['status'] for e in filtered['requestedQuests']], ['completed', 'unknown'])

    def test_dedicated_log_retains_progress_and_ready_is_not_history(self):
        result = self.tracker.hammerlink_quest_log('alice', self.character)
        self.assertEqual(len(result['entries']), 17)
        self.assertNotIn('snapshot', result)
        self.assertNotIn('equipment', result)
        filtered = self.tracker.hammerlink_quest_log('alice', self.character, quest_ids=[6122, 7000])
        self.assertEqual([e['status'] for e in filtered['entries']], ['active', 'completed_in_log'])
        progress = self.progress([7000])['entries'][0]
        self.assertEqual(progress['status'], 'active')
        self.assertEqual(progress['questLogStatus'], 'completed_in_log')
        self.assertIsNone(progress['completed'])

    def test_repeatable_preserves_both_positive_sources(self):
        self.log['entries'][0]['questID'] = 6121
        self.save(stamp=self.history['capturedAt'] + 1)
        entry = self.progress([6121])['entries'][0]
        self.assertEqual(entry['status'], 'completed')
        self.assertEqual(entry['activeQuest']['status'], 'active')

    def test_missing_truncated_and_unavailable_never_prove_noncompletion(self):
        self.history['truncated'] = True
        self.history['capturedAt'] += 1
        self.save(stamp=self.history['capturedAt'])
        result = self.progress([6125])
        self.assertEqual(result['entries'][0]['status'], 'unknown')
        self.assertTrue(result['sources']['questHistory']['questHistory']['truncated'])
        self.history = fixture(0, self.history['capturedAt'] + 1)
        self.history.update(available=False, reason='client API unavailable')
        self.log.update(available=False, entries=[], reason='quest log unavailable')
        self.save(stamp=self.history['capturedAt'])
        self.assertEqual(self.progress([6125])['entries'][0]['status'], 'unavailable')
        self.assertIsNone(self.progress([6125])['entries'][0]['completed'])

    def test_omitted_sections_and_retained_history_are_labelled_separately(self):
        self.save(history=False, log=False, stamp=self.history['capturedAt'] + 1)
        result = self.progress([6121, 6125])
        self.assertEqual([e['status'] for e in result['entries']], ['completed', 'unknown'])
        self.assertFalse(result['sources']['questLog']['questLog']['available'])
        self.save(user='bob', history=False, log=False)
        result = self.progress([6121], user='bob')
        self.assertEqual(result['entries'][0]['status'], 'unavailable')
        self.assertIsNone(result['sources']['questHistory']['snapshotId'])

    def test_authentication_and_account_isolation(self):
        for name, arguments in [('get_character_quest_history_snapshot', {'characterId': self.character}),
                                ('get_character_quest_log_snapshot', {'characterId': self.character}),
                                ('get_character_quest_progress', {'characterId': self.character, 'questIds': [6121]})]:
            with patch.object(server, 'TRACKER', self.tracker):
                for metadata in [{}, {'actor': 'bob'}]:
                    result, error = server._invoke_tool(name, arguments, metadata)
                    self.assertTrue(error)
                    self.assertNotIn('entries', result)
                result, error = server._invoke_tool(name, arguments, {'actor': 'alice'})
                self.assertFalse(error, result)
        self.save(user='bob', history=False, log=False)
        self.assertEqual(self.progress([6121], user='bob')['entries'][0]['status'], 'unavailable')

    def test_input_bounds_and_tool_contracts(self):
        for ids in [None, [], [True], [0], [1, 1], list(range(1, 66)), [2**53], ['6121']]:
            with self.assertRaises(ValueError):
                self.tracker.hammerlink_quest_progress('alice', self.character, quest_ids=ids)
        for name in ['get_character_quest_log_snapshot', 'get_character_quest_progress']:
            tool = server.TOOLS[name]
            Draft202012Validator.check_schema(tool.input_schema)
            Draft202012Validator.check_schema(tool.output_schema)
            self.assertTrue(tool.annotations.read_only_hint)
            self.assertFalse(tool.annotations.destructive_hint)
            self.assertTrue(tool.annotations.idempotent_hint)
            self.assertFalse(tool.annotations.open_world_hint)

    def test_forgotten_character_preserves_private_exports_consistently(self):
        self.tracker.forget_character(self.character, 'alice')
        self.assertEqual(self.progress([6121])['entries'][0]['status'], 'completed')
        self.assertEqual(len(self.tracker.hammerlink_quest_log('alice', self.character)['entries']), 17)
        self.assertEqual(self.tracker.hammerlink_quest_history('alice', self.character)['total'], 174)
        with self.assertRaises(ValueError): self.progress([6121], user='bob')

    def test_malformed_log_rows_are_partial_without_echoing_unknown_fields(self):
        self.log['entries'] += [None, {}, {'questID': [], 'title': 'bad'},
                               {**self.log['entries'][0], 'questID': 8888, 'title': {'bad': True}},
                               copy.deepcopy(self.log['entries'][0])]
        self.log['entries'][0]['privateExtra'] = 'do not echo'
        self.log['largeExtra'] = 'do not echo'
        self.save(stamp=self.history['capturedAt'] + 1)
        result = self.tracker.hammerlink_quest_log('alice', self.character)
        self.assertEqual(result['total'], 17)
        self.assertTrue(result['questLog']['partial'])
        self.assertEqual(result['questLog']['invalidEntries'], 5)
        self.assertNotIn('largeExtra', result['questLog'])
        self.assertNotIn('privateExtra', result['entries'][0])

    def test_log_capture_time_fallback_is_explicit_and_bounded(self):
        for timestamp in [True, 'bad', 999999999999999, self.history['capturedAt'] + 301]:
            self.log['capturedAt'] = timestamp
            self.save(stamp=self.history['capturedAt'])
            result = self.tracker.hammerlink_quest_log('alice', self.character)
            self.assertEqual(result['questLog']['captureTimeSource'], 'export_snapshot')
            self.assertTrue(result['questLog']['invalidCapturedAt'])
            self.assertEqual(result['questLog']['capturedAt'], self.history['capturedAt'])
        del self.log['capturedAt']
        self.save()
        result = self.tracker.hammerlink_quest_log('alice', self.character)
        self.assertEqual(result['questLog']['captureTimeSource'], 'export_snapshot')
        self.assertNotIn('invalidCapturedAt', result['questLog'])

    def test_partial_log_and_failed_quest_keep_positive_but_limited_evidence(self):
        self.log['entries'][0]['isFailed'] = True
        self.log['truncated'] = True
        self.log['totalQuests'] = 25
        del self.log['available']
        self.save(stamp=self.history['capturedAt'] + 1)
        result = self.progress([6122, 9999])
        self.assertTrue(result['sources']['questLog']['questLog']['availabilityInferred'])
        self.assertTrue(result['sources']['questLog']['questLog']['partial'])
        self.assertEqual(result['entries'][0]['activeQuest']['status'], 'failed_in_log')
        self.assertEqual(result['entries'][1]['status'], 'unknown')
        self.assertIsNone(result['entries'][1]['completed'])
        self.assertEqual(result['readConsistency'], 'single_database_snapshot')

    def test_shared_character_with_only_other_account_history_is_not_shared(self):
        self.save(user='bob', history=False, log=True)
        result = self.progress([6121, 6122], user='bob')
        self.assertEqual([e['status'] for e in result['entries']], ['unknown', 'active'])
        self.assertEqual(result['sources']['questHistory']['questHistory']['reasonCode'], 'no_retained_history_capture')

    def test_optional_nulls_match_importer_without_dropping_active_quests(self):
        self.log['capturedAt'] = None
        for key in ['level', 'logIndex', 'difficultyLevel', 'suggestedGroup', 'frequency', 'campaignID', 'questClassification', 'watchType']:
            self.log['entries'][0][key] = None
        self.log['entries'][0]['objectives'][0].update(type=None, numFulfilled=None, numRequired=None, objectiveType=None)
        self.save(stamp=self.history['capturedAt'] + 1)
        result = self.tracker.hammerlink_quest_log('alice', self.character)
        self.assertEqual(result['total'], 17)
        self.assertFalse(result['questLog']['partial'])
        self.assertEqual(result['questLog']['invalidEntries'], 0)
        self.assertNotIn('invalidCapturedAt', result['questLog'])
        self.assertEqual(result['questLog']['captureTimeSource'], 'export_snapshot')
        self.assertNotIn('level', result['entries'][0])
        self.assertEqual(self.progress([6122])['entries'][0]['status'], 'active')

    def test_combined_read_uses_one_closed_connection(self):
        opened = []
        original = self.tracker._connect
        def connect():
            db = original()
            opened.append(db)
            return db
        with patch.object(self.tracker, '_connect', side_effect=connect):
            self.progress([6121])
        self.assertEqual(len(opened), 1)
        import sqlite3
        with self.assertRaises(sqlite3.ProgrammingError): opened[0].execute('SELECT 1')
