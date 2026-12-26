from datetime import datetime
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import achievement_tracker  # noqa: E402

SPEC = importlib.util.spec_from_file_location("import_snapshots", ROOT / "scripts/import-forever-snapshots.py")
importer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(importer)

RETAIL, FOREVER = 120107, 16001
UNAVAILABLE = {"available": False, "reason": "Housing decor inventory is loading"}


def snapshot(captured_at, toc=RETAIL, decor=None):
    return {
        "format": 3, "capturedAt": captured_at, "client": {"tocVersion": toc},
        "character": {"name": "Tester", "realm": "Dath'Remar"},
        "equipment": [], "bagEquipment": [], "vault": {}, "talents": {},
        "decorInventory": decor or dict(UNAVAILABLE),
    }


class ImportSnapshotsTest(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.tracker = achievement_tracker.AchievementTracker(Path(directory.name) / "tracker.sqlite3")
        self.tracker.initialise()
        limit = achievement_tracker.HAMMERLINK_HISTORY_PER_CHARACTER
        self.addCleanup(setattr, achievement_tracker, "HAMMERLINK_HISTORY_PER_CHARACTER", limit)

    def run_import(self, client, *snapshots):
        main = types.ModuleType("app.main")
        main.TRACKER, main.actor = self.tracker, lambda login: login
        main.upstream_post_json = lambda _path, body: {
            "snapshot": (value := json.loads(body["export"])), "character": value["character"],
            "lookup": {"region": "us", "realm": "dathremar", "name": "tester"},
        }
        stdin = types.SimpleNamespace(buffer=io.BytesIO("\n".join(map(json.dumps, snapshots)).encode()))
        out = io.StringIO()
        with mock.patch.dict(sys.modules, {"app": types.ModuleType("app"), "app.main": main}), \
                mock.patch.object(sys, "argv", ["-c", "kevin", client]), mock.patch.object(sys, "stdin", stdin), \
                mock.patch("fcntl.flock"), mock.patch.object(sys, "stdout", out), mock.patch.object(sys, "stderr", io.StringIO()), \
                self.assertRaises(SystemExit) as stopped:
            exec(importer.IMPORT, {})
        return stopped.exception.code, out.getvalue()

    def history(self):
        return self.tracker.list_hammerlink_import_history("kevin")["imports"]

    def latest(self):
        return self.tracker.hammerlink_import("kevin", self.history()[0]["characterId"])

    def test_each_client_rejects_the_other(self):
        self.assertEqual(self.run_import("forever", snapshot(100, RETAIL))[0], 1)
        self.assertEqual(self.run_import("retail", snapshot(100, FOREVER))[0], 1)
        self.assertEqual(self.history(), [])
        self.assertEqual(self.run_import("forever", snapshot(100, FOREVER))[0], 0)
        self.assertEqual(self.run_import("retail", snapshot(200, RETAIL))[0], 0)
        self.assertEqual(len(self.history()), 2)

    def test_repeat_run_imports_nothing(self):
        decor = {"available": True, "items": [{"decorID": 1, "name": "Chair"}]}
        self.run_import("retail", snapshot(100, decor=decor))
        self.assertIn("Imported Retail", self.run_import("retail", snapshot(200))[1])
        self.assertEqual(self.run_import("retail", snapshot(200)), (0, ""))
        self.assertEqual(len(self.history()), 2)

    def test_unavailable_decor_keeps_last_list_and_its_date(self):
        decor = {"available": True, "capturedAt": 90, "items": [{"decorID": 1, "name": "Chair"}]}
        self.run_import("retail", snapshot(100, decor=decor))
        # Two in a row: the second copies a carried list, still dated 90.
        self.run_import("retail", snapshot(200))
        self.run_import("retail", snapshot(300))
        latest = self.latest()
        self.assertEqual(latest["snapshot"]["capturedAt"], 300)
        self.assertEqual(latest["decorItemCount"], 1)
        kept = latest["snapshot"]["decorInventory"]
        self.assertEqual((kept["capturedAt"], kept["stale"]), (90, True))
        # A real list replaces it, and an available empty list is believed.
        self.run_import("retail", snapshot(400, decor={"available": True, "items": []}))
        self.assertEqual(self.latest()["snapshot"]["decorInventory"], {"available": True, "items": []})
        # That newer empty list, not the older chair, is what gets kept next.
        self.run_import("retail", snapshot(500))
        kept = self.latest()["snapshot"]["decorInventory"]
        self.assertEqual((kept["items"], kept["capturedAt"], kept["stale"]), ([], 400, True))

    def test_unavailable_decor_without_history_stays_unavailable(self):
        self.run_import("retail", snapshot(100))
        self.assertEqual(self.latest()["snapshot"]["decorInventory"], UNAVAILABLE)

    def test_retail_keeps_newest_30_automatic_and_every_manual_import(self):
        self.run_import("retail", snapshot(100))
        character = self.history()[0]["characterId"]
        limit = mock.patch.object(achievement_tracker, "HAMMERLINK_HISTORY_PER_CHARACTER", -1)
        with limit:
            # Manual: one new import, and the first automatic one imported again by hand.
            self.tracker.save_hammerlink_import("kevin", character, snapshot(50))
            self.tracker.save_hammerlink_import("kevin", character, snapshot(100))
        self.run_import("retail", *(snapshot(200 + n) for n in range(35)))
        captured = sorted(int(datetime.fromisoformat(i["capturedAt"]).timestamp()) for i in self.history())
        self.assertEqual(captured, [50, 100, *range(205, 235)])

    def test_retail_keeps_history_and_forever_still_trims(self):
        self.run_import("retail", *(snapshot(100 + n) for n in range(12)))
        self.assertEqual(len(self.history()), 12)
        achievement_tracker.HAMMERLINK_HISTORY_PER_CHARACTER = 10
        self.run_import("forever", snapshot(500, FOREVER))
        self.assertEqual(len(self.history()), 10)


if __name__ == "__main__":
    unittest.main()
