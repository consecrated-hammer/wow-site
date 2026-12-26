#!/usr/bin/env python3
"""Import HammerLink automatic snapshots using the running WoW Site app.

Handles WoW Forever and Retail. Each run names the client it expects, so one
client's file can never import the other's data.
"""

import argparse
import os
from pathlib import Path
import re
import subprocess


MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_PAYLOAD_BYTES = 4 * 1024 * 1024 + len(b"HL1:")
ENTRY = re.compile(rb'\["Player-[0-9]+-[0-9a-fA-F]+"\] = "(HL1:[a-zA-Z0-9()]+)",')

# Run inside the app container to keep the parser and storage behavior in sync
# with the deployed version. No public write endpoint or bearer token is needed.
IMPORT = r'''
import fcntl
from hashlib import sha256
import json
import sys

import achievement_tracker
from app.main import TRACKER, actor, upstream_post_json

user = actor(sys.argv[1])
client = sys.argv[2]
# Classic-family clients, including Forever, are all numbered below Retail.
versions = {"forever": range(16000, 17000), "retail": range(110000, 1000000)}[client]
if client == "retail":
    # Saving normally trims a character to its ten newest imports. Automatic
    # exports would soon push out the manual Retail ones, so don't trim here;
    # trim_automatic below removes only older automatic ones.
    # This affects only this short-lived process, not the running site.
    achievement_tracker.HAMMERLINK_HISTORY_PER_CHARACTER = -1  # SQLite: no limit


AUTOMATIC_IMPORTS_KEPT = 30


def trim_automatic(saved):
    """Record this import as automatic, then keep the newest automatic ones.

    Unrecorded imports are manual and never removed. An import made again by
    hand gets a new imported_at, so it no longer matches and counts as manual.
    """
    with TRACKER._connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS hammerlink_automatic_imports (
              import_id INTEGER PRIMARY KEY REFERENCES hammerlink_imports(id) ON DELETE CASCADE,
              imported_at TEXT NOT NULL
            )
        """)
        db.execute("INSERT OR REPLACE INTO hammerlink_automatic_imports VALUES(?,?)",
                   (saved["importId"], saved["importedAt"]))
        db.execute("""
            DELETE FROM hammerlink_imports WHERE id IN (
              SELECT h.id FROM hammerlink_imports h
              JOIN hammerlink_automatic_imports a ON a.import_id=h.id AND a.imported_at=h.imported_at
              WHERE h.user_id=? AND h.character_id=?
              ORDER BY h.captured_at DESC,h.id DESC LIMIT -1 OFFSET ?
            )
        """, (user, saved["characterId"], AUTOMATIC_IMPORTS_KEPT))


def keep_last_decor(db, snapshot, lookup, name, realm_key):
    """Keep the last decor list when the game hasn't loaded decor.

    Otherwise the site and connector would report zero owned decor. An empty list
    the game did load still counts as the last one. The list
    keeps its own capture time and is marked stale.
    """
    decor = snapshot.get("decorInventory")
    if not isinstance(decor, dict) or decor.get("available") is not False:
        return
    row = db.execute("""
        SELECT h.captured_at, json_extract(h.snapshot_json, '$.decorInventory')
        FROM hammerlink_imports h JOIN characters c ON h.character_id=c.id
        WHERE h.user_id=? AND c.region=? AND lower(c.name)=lower(?) AND c.realm_key=?
          AND h.captured_at<? AND json_extract(h.snapshot_json, '$.decorInventory.available')=1
        ORDER BY h.captured_at DESC LIMIT 1
    """, (user, lookup["region"], name, realm_key, snapshot["capturedAt"])).fetchone()
    if not row:
        return
    previous = json.loads(row[1])
    previous.setdefault("capturedAt", row[0])
    previous["stale"] = True
    previous["reason"] = "Decor was unavailable in this export. This is the last captured list; check its capturedAt."
    snapshot["decorInventory"] = previous


lock = open("/tmp/hammerlink-forever-import.lock", "a")
fcntl.flock(lock, fcntl.LOCK_EX)
failed = False
for line in sys.stdin.buffer:
    try:
        parsed = upstream_post_json("/api/hammerlink-import", {"export": line.strip().decode("ascii")})
        snapshot = parsed["snapshot"]
        if snapshot.get("client", {}).get("tocVersion") not in versions:
            raise ValueError(f"not a {client} snapshot")
        character = parsed["character"]
        lookup = parsed["lookup"]
        realm_key = TRACKER._realm_key(character["realm"], lookup.get("realm"))
        payload = json.dumps(snapshot, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        digest = sha256(payload.encode()).hexdigest()
        with TRACKER._connect() as db:
            already_imported = db.execute("""
                SELECT 1 FROM hammerlink_imports h JOIN characters c ON h.character_id=c.id
                WHERE h.user_id=? AND (h.payload_sha256=? OR (
                    c.region=? AND lower(c.name)=lower(?) AND c.realm_key=? AND h.captured_at>=?))
                LIMIT 1
            """, (user, digest, lookup["region"], character["name"], realm_key, snapshot["capturedAt"])).fetchone()
            if already_imported:
                continue
            keep_last_decor(db, snapshot, lookup, character["name"], realm_key)
        saved_character = TRACKER.add_character({
            "region": lookup["region"], "realm": character["realm"],
            "realmSlug": lookup.get("realm"), "name": character["name"],
        }, user)
        saved = TRACKER.save_hammerlink_import(user, saved_character["id"], snapshot)
        if client == "retail":
            trim_automatic(saved)
        print(f"Imported {client.capitalize()} snapshot", flush=True)
    except Exception as error:
        print(f"Snapshot import failed ({getattr(error, 'status_code', type(error).__name__)})", file=sys.stderr)
        failed = True
sys.exit(int(failed))
'''


def read_exports(path, saved_variable=b"HammerLinkDB"):
    """Recognize only the flat table written by WoW for automatic snapshots."""
    with path.open("rb") as source:
        before = os.fstat(source.fileno())
        data = source.read(MAX_FILE_BYTES + 1)
    after = path.stat()
    if len(data) > MAX_FILE_BYTES:
        raise ValueError("SavedVariables exceeds the file limit")
    if (before.st_ino, before.st_mtime_ns, before.st_size) != (after.st_ino, after.st_mtime_ns, after.st_size):
        raise ValueError("SavedVariables changed while being read")
    if not data.lstrip().startswith(saved_variable + b" = {") or not data.rstrip().endswith(b"}"):
        raise ValueError("incomplete HammerLink SavedVariables")

    depth = 0
    reading_exports = False
    continued_string = False
    use_legacy = False
    exports = []
    for raw_line in data.splitlines():
        line = raw_line.strip()
        escaped_newline = raw_line.endswith(b"\\") and not raw_line.endswith(b"\\\\")
        if continued_string or escaped_newline:
            continued_string = escaped_newline
            continue
        if reading_exports:
            if line == b"},":
                reading_exports = False
            else:
                match = ENTRY.fullmatch(line)
                if not match or len(match[1]) > MAX_PAYLOAD_BYTES:
                    raise ValueError("invalid automatic snapshot entry")
                exports.append(match[1])
        elif depth == 1 and line == b'["automaticSnapshots"] = {':
            reading_exports = True
        elif depth == 1 and line == b'["automaticExportStorage"] = "legacy",':
            use_legacy = True
        if line == b"{" or line.endswith(b" = {"):
            depth += 1
        elif line in (b"}", b"},"):
            depth -= 1
            if depth < 0:
                raise ValueError("unbalanced HammerLink SavedVariables")
    if depth or continued_string or reading_exports:
        raise ValueError("incomplete HammerLink SavedVariables")
    return list(dict.fromkeys(exports)), use_legacy


def read_synced_exports(legacy_path):
    companion = legacy_path.with_name("HammerLink_Exports.lua")
    try:
        legacy, use_legacy = read_exports(legacy_path)
        if use_legacy:
            return legacy
    except FileNotFoundError:
        legacy = None
    try:
        exports, _ = read_exports(companion, b"HammerLinkExportsDB")
        return exports
    except FileNotFoundError:
        if legacy is None:
            raise
        return legacy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--saved-variables", type=Path, required=True)
    parser.add_argument("--site-user", required=True, help="WoW Site login that owns the imports")
    parser.add_argument("--client", choices=("forever", "retail"), default="forever",
                        help="only accept snapshots from this WoW client (default: forever)")
    args = parser.parse_args()
    try:
        exports = read_synced_exports(args.saved_variables)
    except (OSError, ValueError) as error:
        parser.exit(1, f"Unable to read automatic snapshots: {error.strerror if isinstance(error, OSError) else error}\n")
    if not exports:
        return 0
    return subprocess.run(
        ["docker", "exec", "-i", "wow-site-app", "python", "-c", IMPORT, args.site_user, args.client],
        input=b"\n".join(exports), check=False,
    ).returncode


if __name__ == "__main__":
    raise SystemExit(main())
