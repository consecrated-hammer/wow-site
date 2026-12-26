# wow-site

`wow-site` is a personal World of Warcraft fan site served at
`https://wow.batserver.au`. The current application uses React/Vite with a
FastAPI persistence layer, plus a dependency-free private Node adapter for
Blizzard data and HammerLink decoding.

## Contents

- `site/index.html` — landing page and tool index
- `site/gear-advisor.html` — Blizzard-backed character gear tool
- `site/upgrade-tracks.html` — manual item-level and upgrade-track comparison
- `site/styles.css` — shared site theme
- `site/gear-advisor.css` / `site/gear-advisor.js` — gear advisor only
- `site/season-data.js` — shared season tracks and Blizzard bonus-ID mapping
- `site/assets/` — favicon and images
- `server.mjs` — static delivery, Blizzard API adapter and in-memory caches
- `frontend/` — the current React/Vite player application; `frontend/src/when/`
  holds the When time-planner page
- `backend/app/main.py` — authenticated browser API and static app host
- `achievement_tracker.py` — SQLite-backed user and character state
- `when_store.py` — SQLite-backed When preferences and GeoNames place search
- `data/geonames/` — committed GeoNames snapshot used to build the When place
  index at image build time (`scripts/build_place_index.py`)
- `mcp_server.py` — official SDK v2 MCP surface backed by the same character API
- `Dockerfile.mcp` / `requirements-mcp.txt` — isolated MCP sidecar image
- `test/` — Node's built-in test suite

## Tools

### Character gear

Looks up a character's current equipment from Blizzard, sorts low item-level
slots first, shows each item's real current-season path, and labels guide-listed
BiS coverage separately as dated community advice.

### Upgrade tracks

Compares every rank on the season's upgrade tracks against a manually selected
item level. Each cell uses a symbol as well as colour, and each track reports
the first rank that beats the selected level and its crest cost.

Season numbers and Blizzard upgrade bonus IDs are patch-specific and live in
one place: `site/season-data.js`.

### When

The authenticated `/when` page is a multi-zone time planner in Consecrated
Hammer's own visual language, ported from a standalone `when` app that was
never deployed and has since been removed. Its Git history is kept in
`/mnt/docker/archive/when-2026-12-26.bundle`. Each signed-in
user's home zone, added zones, band mode, interval, display settings and
per-row custom labels are stored server-side under `WHEN_DATA_PATH` (default
`/data/when.sqlite3`), keyed by the same trusted-identity hash as HammerLink.

Place search (`/api/when/places`) queries a read-only SQLite/FTS index built
at image build time from the GeoNames `cities500` gazetteer committed at
`data/geonames/` (CC BY 4.0, see `data/geonames/README.md`); `scripts/build_place_index.py`
produces `when-place-index.sqlite3` inside the image. Daylight/twilight bands
are calculated client-side with SunCalc from a selected place's coordinates;
IANA zone conversion uses the browser's `Intl` APIs. No third-party API calls
happen as the user types.

### HammerLink imports

The authenticated `/hammerlink` page validates an addon's `HL1:` export and
stores the latest snapshot per account and character. It shows equipped gear,
all occupied bag items with rich metadata and stats where the client provides
them, the client-exposed current spellbook, Great Vault activity, capped
currency balance and cap progress, cached profession observations, the current
quest log and objective progress, timestamps, and the active talent import. The browser API derives its user key from the trusted
Authelia/OAuth identity header; callers cannot supply or query another user ID.

HL1 imports accept up to 4 MiB of printable payload (plus the `HL1:` prefix)
and 32 MiB of decompressed JSON. The addon uses the same bounds. The Node
request limit includes 16 KiB for the JSON envelope, and the browser backend
allows a 40 MiB validated adapter response and a 40 MiB stored snapshot.
Section and record limits still
apply; larger payloads are rejected explicitly.

The character lookup uses Blizzard's server-to-server client credentials flow.
Character equipment is cached in memory for five minutes. Simultaneous requests
for the same character are coalesced, and **Refresh now** can bypass the normal
cache after a one-minute cooldown. Blizzard media responses and the OAuth token
have their own longer-lived caches. Region-specific realm dropdowns come from
Blizzard's Realm Index API and are cached for one day. The selector starts with
a safe placeholder and a short useful option list, fills in during browser idle
time, and keeps the fetched list plus the visitor's last regional selection in
browser storage for immediate subsequent visits.

Current Season 2 tracks are resolved from Blizzard's item `bonus_list`, not
inferred from item level. Items without a known current-season bonus are shown
as legacy/unknown, while special Ascendant items get an explicit special state.
Independently of that provenance, every equipped slot compares its item level
with each Season 2 track and shows the first rank on that track that would be a
strict item-level upgrade. This detailed comparison is collapsed independently
on each item card so the current-path summary remains the primary view.

### MCP v2

The Streamable HTTP endpoint at `/mcp` uses the official Python SDK v2 and
exposes 31 canonical structured tools (33 including the two legacy HammerLink aliases). Read-only tools cover character
equipment, profile, talents, achievements, realms, season rewards, class
guidance, gear audits, raid progress, observed meta builds, achievement
planning, and the authenticated user's private HammerLink inventory. Explicitly
labelled tracker tools can update only Consecrated Hammer's local private state;
they do not change Blizzard or in-game data. The legacy `hammerlink_import_list`
and `hammerlink_import_get` names remain compatibility aliases.

The authenticated React app documents setup at `/mcp-guide`, including current
ChatGPT and Claude connection steps, suggested prompts, and a collapsed tool
catalogue. Both clients use the public OAuth client ID `wow-mcp-shared` with no
client secret. Exact Great Vault state comes from `get_character_inventory`; the
older inferred `get_great_vault_progress` tool is not advertised.

### HammerLink achievement planning

Optional schema-1 achievement sections in HL1 formats 1–3 are validated before
an import is saved. The import page shows complete, incomplete and unknown
client states, completion by the exporting character, criteria progress,
category paths, capture time, filters, truncation and failed reads. It defaults
to explicitly incomplete rows. The export scope still controls coverage.

For ChatGPT planning, call `list_character_inventories`, then
`get_character_achievement_snapshot` with the character ID and
`completion: "incomplete"`. Follow `nextOffset` until `hasMore` is false.
Use `completion: "all"` to inspect unknown and completed records as well.
`categoryIds` includes descendants; `query` searches names, IDs and criteria.
The reader retains the newest achievement capture separately from the ten
inventory snapshots. Older uploads, duplicate imports and inventory-only
exports do not replace it. A new achievement capture replaces the previous
section coherently, including its scope and coverage; captures are not merged.
Equal capture timestamps retain the first saved capture. Imports saved before
this feature need to be imported again to populate the achievement reader.

Missing achievements always mean unknown, never completed. Client completion
is separate from `completedByCharacter`; account-wide flags do not propagate
state between characters. Completion dates preserve the client's date parts,
not an invented precise timestamp. The private client reader is the planning
source for HL1 imports. Existing shared Blizzard tracker lists, counts and
session queues keep their existing semantics; imports do not rewrite those
facts, manual priorities or notes. Mechanics, expansion mapping and group
requirements still need separate research.

The MCP sidecar forwards to the same guarded internal JSON routes used by the
site so player and agent traffic share caches, rate limits, validation, and
audit handling.

All tools call the existing internal JSON API, so they share its 60-request
per-minute caller limit, five-minute character cache, one-day realm cache,
request coalescing, and forced-refresh cooldown. Every tool call, including
validation, upstream, and rate-limit errors, is written as structured JSON to
container logs and `/data/queries.jsonl`. Audit records include the query,
outcome, duration, cache status, protocol/client metadata, and caller address;
they never contain Blizzard credentials or access tokens. The persistent file
is created with mode `0640` inside a `0750` state directory.

## Automatic HammerLink imports

`scripts/import-forever-snapshots.py` reads synced HammerLink exports and saves
them through the running `wow-site-app`. User systemd timers run it from this
checkout, so a change here is live on the next run. Pass `--client retail` for
Retail; the default is `forever`. Snapshots from the other client are rejected.

- Automatic Retail imports keep the newest 30 automatic ones per character and
  never remove manual ones. `hammerlink_automatic_imports` records which are
  automatic.
- Automatic Forever imports keep a character's newest ten of any kind.
- Imports made on the site never remove older ones.
- If an export has no decor because the game hadn't loaded it, the last captured
  list is kept with its own `capturedAt` and `stale: true`. With no earlier list,
  `decorItemCount` is `null`, meaning unknown.

## Run locally

```bash
npm test
docker build -t wow-site .
docker run --rm --env-file /path/to/wow-site.env -p 8080:80 wow-site
```

Then open <http://localhost:8080>.

## Deployment

Production is defined in the infrastructure repository's canonical Compose file
at `/mnt/docker/infra/config/dockerconfigs/docker-compose.yml`, as the
`wow-site` and `wow-site-mcp` services. Both build from this directory, so a
full deploy is:

```bash
./scripts/deploy.sh
```

This rebuilds the private Blizzard adapter, the authenticated browser app, and
the MCP sidecar after validating the Compose configuration.

Traefik routes `wow.${DOMAIN_PRIMARY}` to the site on port 80 and gives the
path-specific `/mcp` route to the MCP sidecar on port 8767.

Production loads `${MOUNT_STATE}/secrets/wow-site.env`, containing:

```dotenv
BLIZZARD_CLIENT_ID=...
BLIZZARD_CLIENT_SECRET=...
```

Optional tuning variables are `CHARACTER_CACHE_TTL_SECONDS` (default `300`),
`REFRESH_COOLDOWN_SECONDS` (default `60`), `MEDIA_CACHE_TTL_SECONDS` (default
`86400`), `REALM_CACHE_TTL_SECONDS` (default `86400`), and
`BLIZZARD_TIMEOUT_MS` (default `10000`).

## Notes

- The browser application is protected by Authelia. The MCP endpoint uses its
  OAuth gateway; both paths hash the authenticated subject into the same
  account key before accessing private rows.
- Character definitions and Blizzard-confirmed facts may be shared, but user
  overlays, recent-character associations, labels, and HammerLink snapshots
  are scoped by that account key.
- `robots.txt` disallows crawling.

### Private quest-history imports

HammerLink’s optional `questHistory` schema 1 is validated by the Node decoder
and Python storage boundary. It retains positive client completion flags,
optional cached titles and coverage metadata. Absent IDs remain unknown;
completion dates, repeat counts and a catalogue of uncompleted quests are not
inferred. The current `questLog` stays separate.

The private HammerLink page shows the selected import’s searchable history in
pages of 50 rows. `get_character_quest_history_snapshot` reads the account and
character’s newest separately retained history capture, with at most 100 rows
per page. Pass its `snapshotId` on subsequent pages; a changed capture requires
restarting at offset 0. ID lookups return unobserved IDs as unknown. Inventory
MCP responses contain history metadata and a reader pointer, not all IDs.

New imports without history and ordinary inventory retention do not erase the
retained capture. Older captures do not replace newer ones; equal capture times
retain the first import. Captures are never merged. Imports saved before this
feature need to be imported again to populate the separate history reader.
Existing raw imported snapshots remain readable on the site.

### Private quest-log and combined progress readers

All three quest readers use the authenticated account's existing HammerLink
captures. They do not query live character state or change the export format.

- `get_character_quest_history_snapshot(characterId, questIds?, query?, offset?, limit?, snapshotId?)`
  reads retained positive completion flags. Fetch the full history using pages
  of up to 100 and pin subsequent pages with `snapshotId`. Optional `questIds`
  checks up to 64 unique IDs; `requestedQuests` reports each requested ID's
  supported status independently of search and pagination.
- `get_character_quest_log_snapshot(characterId, questIds?)` returns only the
  latest export's active quest log, including levels, ready-to-turn-in/failed flags and
  objective text, counts and finished flags. It does not return inventory.
- `get_character_quest_progress(characterId, questIds)` combines 1–64 IDs across
  the retained history and latest log. Status is `completed` for a positive
  historical flag, `active` for a current log entry, `unknown` for an unobserved
  ID with at least one available source, or `unavailable` when neither source
  is available. `completed: null` is not a negative completion assertion.

Combined reads use one database read snapshot and retain each source's snapshot identity, capture/import time,
coverage, truncation, age and provenance. History and log can come from
separate captures. A historically completed repeatable quest may also have an
`activeQuest`; `completed_in_log` means ready to turn in and does not establish
historical completion. Missing or truncated entries never prove non-completion.
Quest-chain order and next-step advice require separately verified quest data.
The log follows the same latest-import selection as inventory; an omitted log
is unavailable and does not silently fall back to older active quests. Invalid
legacy rows are skipped and marked partial. Log metadata is bounded and includes
`captureTimeSource` if its timestamp falls back to the overall export. Forgetting
a recent character retains the caller's private exports, matching inventory;
selecting a shared character never grants access to another account's captures.

The server reports MCP version `1.1.1`. `/version` and protocol `tools/list`
should advertise all three readers. A client whose imported tool catalogue
still omits the existing history reader is using a different interface snapshot:
verify server discovery separately from the client's available tools. Restarting
a healthy server alone does not prove that the client has refreshed its schema.

## HammerLink stored items

The HL1 importer validates optional `bank`, `warbandBank`, `guildBank` and
`voidStorage` observations from Retail and WoW Forever. Each section retains
its own capture time, scope, tab status and quantities. Unavailable storage,
unvisited or inaccessible tabs and missing items remain unknown. Account and
guild contents are shared observations, not personal ownership or withdrawal
permission. The latest import is kept coherent; storage omitted from a newer
export is not filled from an older one.

The private HammerLink page shows searchable storage sections, tab coverage
and observation times, rendering at most 100 item stacks at a time. The
existing import-history routes retain the complete raw storage objects.
`list_character_inventories` includes a `storage` metadata map.
`get_character_inventory` returns storage metadata with `entriesOmitted` and
points to `get_character_storage_snapshot` for items. That reader takes
`characterId`, `storage`, optional `query`/`itemIds`, and `offset`/`limit`
(maximum 100). Pass its `snapshotId` on subsequent pages; restart if the
import changes. `unobservedItemIds` means unknown. `capturedAt` belongs to the
storage observation; `exportCapturedAt` belongs to the export. `ageSeconds`
and `stale` (older than 24 hours) use the observation time, including the
oldest retained tab when observations have different ages.
`latestObservationAgeSeconds` separately describes the latest section observation. Per-tab capture
times remain available for older guild-tab observations.

Validation and paging live in `lib/hammerlink-storage.mjs` and
`hammerlink_storage.py`. Persistence reuses the existing private snapshot
store without a database migration. Storage tests cover invalid input, actual
Lua-generated HL1 compatibility, paging, import changes, stale observations
and account isolation. Storage support was deployed on 2026-11-01. Live service health, source
identity, frontend delivery and dual-protocol MCP discovery passed. The exact
deployed app/MCP images and production Node decoder passed a synthetic HTTP
import/read with an isolated database, including shared quantities, pagination
and privacy checks. No production account rows were added for testing.
Retail and Forever in-game collection still need client checks.
