import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from achievement_tracker import AchievementTracker, HAMMERLINK_MAX_SNAPSHOT_BYTES
from hammerlink_achievements import validate_achievements


FIXTURE = Path(__file__).parent / 'fixtures/hammerlink-achievements.json'


class AchievementImportTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.tracker = AchievementTracker(Path(self.directory.name) / 'tracker.sqlite3')
        self.tracker.initialise()
        self.character = self.tracker.add_character({'region': 'us', 'realm': 'TestRealm', 'name': 'Testhoof'}, 'bianca')['id']
        self.tracker.select_character(self.character, 'kevin')
        self.section = json.loads(FIXTURE.read_text())
        self.snapshot = {'format': 3, 'addonVersion': '0.9.0-dev1', 'capturedAt': self.section['capturedAt'],
                         'character': {'name': 'Testhoof', 'realm': 'TestRealm', 'class': 'PALADIN', 'level': 80},
                         'achievements': self.section}

    def save(self, user='bianca'):
        return self.tracker.save_hammerlink_import(user, self.character, self.snapshot)

    def read(self, user='bianca', **options):
        return self.tracker.hammerlink_achievements(user, self.character, **options)

    def test_private_client_evidence_keeps_false_zero_and_does_not_write_shared_facts(self):
        imported = self.save()
        self.assertEqual(imported['achievements']['summary']['incomplete'], 1)
        result = self.read(completion='incomplete', category_ids=[168])
        self.assertEqual(result['entries'][0]['criteria'][0]['current'], 0)
        self.assertIs(result['entries'][0]['completed'], False)
        self.assertEqual(result['absenceMeans'], 'unknown_never_completed')
        self.assertEqual(self.read(category_ids=[1])['total'], 0)
        self.assertEqual(self.read(query='Missing boss')['total'], 1)
        self.assertNotIn('criteria', self.read(include_criteria=False)['entries'][0])
        with self.assertRaisesRegex(ValueError, 'not found'):
            self.read('kevin')
        with self.assertRaisesRegex(ValueError, 'authentication'):
            self.read('')
        with self.tracker._connect() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM achievements').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM character_achievements').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM user_achievement_overlays').fetchone()[0], 0)

    def test_account_completion_does_not_assert_character_completion(self):
        entry = self.section['entries'][0]
        entry.update(completed=True, completionState='complete')
        self.section['summary'].update(complete=1, incomplete=0)
        self.save()
        result = self.read(completion='complete')['entries'][0]
        self.assertIs(result['completedByCharacter'], False)
        self.assertEqual(result['characterCompletionState'], 'incomplete')
        self.assertEqual(self.read(completion='incomplete')['total'], 0)
        second = self.tracker.add_character({'region': 'us', 'realm': 'TestRealm', 'name': 'Secondhoof'}, 'bianca')['id']
        with self.assertRaisesRegex(ValueError, 'not found'):
            self.tracker.hammerlink_achievements('bianca', second)

    def test_large_capture_is_stored_and_read_without_truncation(self):
        template = self.section['entries'][0]
        self.section['entries'] = [
            {**copy.deepcopy(template), 'achievementID': index + 1, 'description': 'x' * 1024}
            for index in range(8192)
        ]
        self.section['summary'].update(exported=8192, incomplete=8192, criteriaExported=8192)
        self.assertGreater(len(json.dumps(self.snapshot).encode()), 2 * 1024 * 1024)
        self.save()
        result = self.read(offset=8191, limit=1)
        self.assertEqual(result['total'], 8192)
        self.assertEqual(result['entries'][0]['achievementID'], 8192)
        self.assertFalse(result['achievements']['truncated'])

    def test_storage_remains_bounded_after_the_limit_increase(self):
        self.snapshot['padding'] = 'x' * HAMMERLINK_MAX_SNAPSHOT_BYTES
        with self.assertRaisesRegex(ValueError, 'snapshot is too large'):
            self.save()
        self.assertEqual(self.tracker.list_hammerlink_import_history('bianca')['imports'], [])

    def test_inventory_retention_older_upload_and_duplicate_do_not_change_capture(self):
        self.save()
        earlier = copy.deepcopy(self.snapshot)
        earlier['capturedAt'] -= 10
        earlier['achievements']['capturedAt'] -= 10
        earlier['achievements']['collectionStartedAt'] -= 10
        earlier['achievements']['collectionFinishedAt'] -= 10
        earlier['achievements']['entries'][0]['name'] = 'Older capture'
        self.tracker.save_hammerlink_import('bianca', self.character, earlier)
        self.save()
        # The limit the automatic Forever importer sets.
        self.enterContext(mock.patch('achievement_tracker.HAMMERLINK_HISTORY_PER_CHARACTER', 10))
        for index in range(12):
            inventory = {key: value for key, value in self.snapshot.items() if key != 'achievements'}
            inventory['capturedAt'] += index + 1
            self.tracker.save_hammerlink_import('bianca', self.character, inventory)
        self.assertEqual(len(self.tracker.list_hammerlink_import_history('bianca')['imports']), 10)
        result = self.read()
        self.assertEqual(result['entries'][0]['name'], 'Unfinished test raid')
        self.assertEqual(result['achievements']['capturedAt'], self.section['capturedAt'])
        self.assertEqual(self.tracker.list_hammerlink_imports('bianca')['imports'][0]['latestAchievementCapture']['summary']['incomplete'], 1)

    def test_new_partial_capture_does_not_infer_missing_completion(self):
        self.save()
        self.snapshot['capturedAt'] += 1
        self.section['capturedAt'] += 1
        self.section['collectionFinishedAt'] += 1
        self.section['entries'] = []
        self.section['truncated'] = True
        self.section['truncationReasons'] = {'payload_size_limit': True}
        self.section['failedCategories'] = [{'categoryID': 900, 'reason': 'enumeration_failed'}]
        self.section['summary'].update(exported=0, incomplete=0, criteriaExported=0, omittedForPayloadSize=1)
        self.save()
        result = self.read()
        self.assertEqual(result['total'], 0)
        self.assertEqual(result['absenceMeans'], 'unknown_never_completed')
        self.assertTrue(result['achievements']['truncated'])
        self.assertEqual(result['achievements']['failedCategories'][0]['categoryID'], 900)

    def test_pagination_filters_and_unknown_completion(self):
        for index in range(2):
            value = copy.deepcopy(self.section['entries'][0])
            value['achievementID'] += index + 1
            value.pop('completed')
            value['completionState'] = 'unknown'
            self.section['entries'].append(value)
        self.section['summary'].update(exported=3, unknown=2, criteriaExported=3)
        self.save()
        first = self.read(completion='unknown', limit=1)
        self.assertEqual(first['total'], 2)
        self.assertTrue(first['hasMore'])
        last = self.read(completion='unknown', limit=1, offset=first['nextOffset'])
        self.assertFalse(last['hasMore'])
        self.assertNotEqual(first['entries'][0]['achievementID'], last['entries'][0]['achievementID'])
        for options in ({'limit': 101}, {'offset': -1}, {'completion': 'earned'}, {'category_ids': ['168']}):
            with self.assertRaises(ValueError):
                self.read(**options)

    def test_validation_is_atomic_and_cannot_be_bypassed_by_python_callers(self):
        for mutate in (
            lambda s: s['entries'][0].update(completed='false'),
            lambda s: s['entries'][0].update(completionState='complete'),
            lambda s: s['summary'].update(incomplete=0),
            lambda s: s['entries'].append(s['entries'][0]),
            lambda s: s['entries'][0]['criteria'][0].update(current=-1),
            lambda s: s['entries'][0].update(ownership='character_specific'),
            lambda s: s.update(schemaVersion=True),
        ):
            section = copy.deepcopy(self.section)
            mutate(section)
            snapshot = {**self.snapshot, 'achievements': section}
            with self.assertRaises(ValueError):
                self.tracker.save_hammerlink_import('bianca', self.character, snapshot)
        with self.tracker._connect() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM hammerlink_imports').fetchone()[0], 0)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM user_achievement_snapshots').fetchone()[0], 0)
        validate_achievements(self.section, self.snapshot['capturedAt'])


if __name__ == '__main__':
    unittest.main()
