import json
import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch

from pydantic import ValidationError

from backend.app import main


class _Response:
    def __init__(self, payload: bytes):
        self.payload = payload

    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return False

    def read(self, limit: int) -> bytes:
        return self.payload[:limit]


class BrowserBoundaryTests(unittest.TestCase):
    def test_storage_is_checked_before_character_mutations(self) -> None:
        from test.test_hammerlink_storage import snapshot
        value = snapshot(1)
        value['bank']['entries'][0]['stackCount'] = 0
        parsed = {'snapshot':value, 'lookup':{'region':'us','realm':'test-realm'}, 'character':{'name':'Testhoof','realm':'TestRealm'}}
        with patch.object(main, "upstream_post_json", return_value=parsed), patch.object(main.TRACKER, "add_character") as add:
            with self.assertRaises(main.HTTPException) as raised:
                main.save_hammerlink_import(main.HammerLinkImportRequest(export="HL1:test"), None, "alice")
            self.assertEqual(raised.exception.status_code,422)
            add.assert_not_called()

    def test_quest_history_endpoint_is_private_and_pins_pages(self) -> None:
        from test.test_hammerlink_quests import fixture
        with tempfile.TemporaryDirectory() as directory:
            tracker = main.AchievementTracker(Path(directory) / "tracker.sqlite3")
            tracker.initialise()
            user = main.request_actor(None, "alice")
            character = tracker.add_character({"region":"us","realm":"TestRealm","name":"Testhoof"}, user)["id"]
            section = fixture()
            tracker.save_hammerlink_import(user, character, {"format":3,"capturedAt":section["capturedAt"],"character":{"name":"Testhoof"},"questHistory":section})
            with patch.object(main, "TRACKER", tracker):
                first = main.hammerlink_quest_history_detail(character, remote_user="alice", limit=1)
                second = main.hammerlink_quest_history_detail(character, remote_user="alice", limit=1, offset=1, snapshotId=first["snapshotId"])
                self.assertEqual(second["entries"][0]["questID"], 2)
                for args, status in (({},401),({"remote_user":"bob"},404),({"remote_user":"alice","limit":101},400),({"remote_user":"alice","snapshotId":"x"*64},409)):
                    with self.assertRaises(main.HTTPException) as raised:
                        main.hammerlink_quest_history_detail(character, x_auth_request_sub=None, **{"remote_user":None, **args})
                    self.assertEqual(raised.exception.status_code,status)

    def test_achievement_endpoint_uses_private_user_and_validates_page_options(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            tracker = main.AchievementTracker(Path(directory) / "tracker.sqlite3")
            tracker.initialise()
            user = main.request_actor(None, "bianca")
            character = tracker.add_character({"region": "us", "realm": "TestRealm", "name": "Testhoof"}, user)["id"]
            section = json.loads((Path(__file__).parent / "fixtures/hammerlink-achievements.json").read_text())
            tracker.save_hammerlink_import(user, character, {"format": 3, "capturedAt": section["capturedAt"], "character": {"name": "Testhoof"}, "achievements": section})
            with patch.object(main, "TRACKER", tracker):
                result = main.hammerlink_achievement_detail(character, categoryIds="168", completion="incomplete", remote_user="bianca")
                self.assertEqual(result["total"], 1)
                for args, status in (({}, 401), ({"remote_user": "kevin"}, 404), ({"remote_user": "bianca", "limit": 101}, 400)):
                    with self.assertRaises(main.HTTPException) as raised:
                        main.hammerlink_achievement_detail(character, x_auth_request_sub=None, **{"remote_user": None, **args})
                    self.assertEqual(raised.exception.status_code, status)

    def test_browser_accepts_exports_up_to_the_node_parser_limit(self) -> None:
        accepted = "HL1:" + "a" * (main.HAMMERLINK_MAX_EXPORT_CHARS - 4)
        self.assertEqual(main.HammerLinkImportRequest(export=accepted).export, accepted)
        with self.assertRaises(ValidationError):
            main.HammerLinkImportRequest(export=accepted + "a")

    def test_adapter_accepts_a_snapshot_above_the_old_6_mib_cap(self) -> None:
        size = 7 * 1024 * 1024
        payload = json.dumps({"snapshot": {"decorInventory": {"items": ["x" * size]}}}).encode()
        with patch.object(main, "urlopen", return_value=_Response(payload)):
            result = main.upstream_post_json("/api/hammerlink-import", {"export": "HL1:test"})
        self.assertEqual(len(result["snapshot"]["decorInventory"]["items"][0]), size)

    def test_adapter_rejects_responses_above_the_raised_limit(self) -> None:
        payload = b"x" * (main.HAMMERLINK_MAX_ADAPTER_RESPONSE_BYTES + 1)
        with patch.object(main, "urlopen", return_value=_Response(payload)):
            with self.assertRaises(main.HTTPException) as raised:
                main.upstream_post_json("/api/hammerlink-import", {"export": "HL1:test"})
        self.assertEqual(raised.exception.status_code, 502)

    def test_browser_username_wins_over_an_opaque_subject(self) -> None:
        self.assertEqual(main.request_actor("opaque-subject", "kevin"), main.actor("kevin"))


if __name__ == "__main__":
    unittest.main()
