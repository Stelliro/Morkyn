from __future__ import annotations

import json
import os
import re
import sqlite3
from pathlib import Path
from typing import Any


def db_path() -> Path:
    """Resolve the world database path, re-reading the environment every call.

    Deliberately not a module-level constant. Tests set ``AI_RPG_DB`` to a temp
    path at import time, but a constant is frozen by whichever module imports
    ``app.db`` first -- under ``unittest discover`` that is an alphabetically
    earlier test file, and every later test then wrote into the player's real
    ``data/world.db``. Resolving per call makes the env var authoritative
    regardless of import order.
    """
    return Path(os.getenv("AI_RPG_DB", "data/world.db"))


class _Connection(sqlite3.Connection):
    """A connection that can close itself when its ``with`` block ends.

    sqlite3's own context manager only commits or rolls back; the connection
    stays open until garbage collection. The engine opens one per block,
    dozens a turn, and the live harness grew about 70 handles and 25 MB every
    turn (8B run 150, T18-T30: 837 to 1478 handles) until the machine ran dry.
    ``with connect().closing() as conn:`` closes on exit; a held connection
    (``self.conn = connect()`` with ``with self.conn:`` to commit) is untouched.
    """

    _close_on_exit = False

    def closing(self) -> "_Connection":
        self._close_on_exit = True
        return self

    def __exit__(self, exc_type, exc, tb):
        try:
            return super().__exit__(exc_type, exc, tb)
        finally:
            if self._close_on_exit:
                self.close()


def connect() -> sqlite3.Connection:
    path = db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, factory=_Connection)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    # Every write during an open turn is recorded in that turn's trace.
    from app.turn_ledger import attach

    attach(conn)
    return conn


def row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    if row is None:
        return None
    return {key: row[key] for key in row.keys()}


def rows_to_dicts(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    return [row_to_dict(row) or {} for row in rows]


SAVE_BACKUPS_KEPT = 3


def backup_save(path: Path | None = None) -> Path | None:
    """Copy the save to ``<name>.bak-<date>-<time>`` beside it; the newest SAVE_BACKUPS_KEPT are kept.

    TODO g13: a schema change rewrote old saves in place (npcs.dead), and there was
    nothing to go back to. SQLite's own backup copies what is committed, so it is safe
    while this process holds the save open. Never raises: a start must not fail on it.
    """
    import contextlib
    import time

    src = Path(path) if path is not None else db_path()
    try:
        if not src.is_file() or src.stat().st_size == 0:
            return None
        dest = src.with_name(f"{src.name}.bak-{time.strftime('%Y%m%d-%H%M%S')}")
        with contextlib.closing(sqlite3.connect(src, timeout=5)) as source, \
                contextlib.closing(sqlite3.connect(dest)) as out:
            source.backup(out)
        older = sorted(src.parent.glob(f"{src.name}.bak-*"))[:-SAVE_BACKUPS_KEPT]
        for old in older:
            old.unlink(missing_ok=True)
        return dest
    except (OSError, sqlite3.Error):
        return None


def _backup_before_first_alter(conn: sqlite3.Connection) -> None:
    """A played save is copied the moment a migration is about to alter one of its tables.

    SQLite asks the authorizer when it prepares a statement, before anything is changed;
    the first ALTER TABLE takes the copy and the rest of the migration goes ahead. A save
    that needs no change is never copied, and a new or unplayed save has nothing to lose.
    """
    try:
        row = conn.execute("SELECT value FROM pacing WHERE key = 'turn'").fetchone()
        played = row is not None and int(str(row[0] or "0").strip() or 0) > 0
    except (sqlite3.Error, ValueError):
        played = False
    if not played:
        return
    done: list[Path | None] = []

    def authorize(action, _arg1, _arg2, _db, _source):
        if action == sqlite3.SQLITE_ALTER_TABLE and not done:
            done.append(backup_save())
        return sqlite3.SQLITE_OK

    conn.set_authorizer(authorize)


def init_db() -> None:
    # The census answer is per save (app/census.py): a database (re)made here is read afresh.
    from app import census

    census.forget_save_flag()
    conn = connect()
    try:
        # executescript commits on its own; a ``with conn:`` here would close
        # the connection before the inserts below (see _Connection).
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS locations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE DEFAULT '',
                name TEXT NOT NULL UNIQUE,
                summary TEXT NOT NULL DEFAULT '',
                discovered_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                visit_count INTEGER NOT NULL DEFAULT 0,
                -- Containment. 0 = a place in the open world; otherwise the id of
                -- the place you must be standing in to enter this one. A shop on a
                -- square is the square's child, so entering it is an ordinary move
                -- and it can never be reached from two towns away.
                parent_id INTEGER NOT NULL DEFAULT 0,
                -- '' for open places; otherwise a venue kind (apothecary, smithy...)
                kind TEXT NOT NULL DEFAULT '',
                -- Minutes past midnight. -1/-1 means always open.
                open_minute INTEGER NOT NULL DEFAULT -1,
                close_minute INTEGER NOT NULL DEFAULT -1,
                -- hamlet | village | town | city, on settlements. Decides which
                -- venue kinds can plausibly exist here.
                settlement_size TEXT NOT NULL DEFAULT '',
                -- The one NPC who is always behind this counter.
                keeper_npc_id INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS player (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                name TEXT NOT NULL,
                health INTEGER NOT NULL,
                max_health INTEGER NOT NULL,
                level INTEGER NOT NULL,
                xp INTEGER NOT NULL,
                gold INTEGER NOT NULL,
                karma INTEGER NOT NULL DEFAULT 0,
                energy INTEGER NOT NULL DEFAULT 20,
                max_energy INTEGER NOT NULL DEFAULT 20,
                mana INTEGER NOT NULL DEFAULT 0,
                max_mana INTEGER NOT NULL DEFAULT 0,
                fatigue INTEGER NOT NULL DEFAULT 0,
                max_fatigue INTEGER NOT NULL DEFAULT 20,
                public_name TEXT NOT NULL DEFAULT '',
                title TEXT NOT NULL DEFAULT '',
                age TEXT NOT NULL DEFAULT '',
                sex TEXT NOT NULL DEFAULT '',
                previous_life_age TEXT NOT NULL DEFAULT '',
                previous_life_sex TEXT NOT NULL DEFAULT '',
                backstory_mode TEXT NOT NULL DEFAULT 'known',
                backstory TEXT NOT NULL DEFAULT '',
                memory_policy TEXT NOT NULL DEFAULT 'known',
                current_location_id INTEGER,
                FOREIGN KEY (current_location_id) REFERENCES locations(id)
            );

            CREATE TABLE IF NOT EXISTS npcs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE DEFAULT '',
                location_id INTEGER NOT NULL,
                name TEXT NOT NULL,
                race TEXT NOT NULL DEFAULT 'human',
                role TEXT NOT NULL DEFAULT 'local',
                summary TEXT NOT NULL DEFAULT '',
                attitude TEXT NOT NULL DEFAULT 'neutral',
                personality TEXT NOT NULL DEFAULT '',
                likes TEXT NOT NULL DEFAULT '',
                principles TEXT NOT NULL DEFAULT '',
                dislikes TEXT NOT NULL DEFAULT '',
                trust INTEGER NOT NULL DEFAULT 0,
                known_facts TEXT NOT NULL DEFAULT '[]',
                rank TEXT NOT NULL DEFAULT 'F',
                stat_profile TEXT NOT NULL DEFAULT '{}',
                skill_profile TEXT NOT NULL DEFAULT '{}',
                health INTEGER NOT NULL DEFAULT 0,
                max_health INTEGER NOT NULL DEFAULT 0,
                attack_min INTEGER NOT NULL DEFAULT 0,
                attack_max INTEGER NOT NULL DEFAULT 0,
                defense INTEGER NOT NULL DEFAULT 0,
                dodge INTEGER NOT NULL DEFAULT 0,
                mentioned_by TEXT,
                -- Pinned once from prose, then never re-inferred: the same NPC
                -- was 'he' 41 times and 'they' 128 times across one 100-turn run.
                pronouns TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(location_id, name),
                FOREIGN KEY (location_id) REFERENCES locations(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS relationships (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_npc_id INTEGER NOT NULL,
                target_npc_id INTEGER NOT NULL,
                summary TEXT NOT NULL,
                weight INTEGER NOT NULL DEFAULT 1,
                UNIQUE(source_npc_id, target_npc_id),
                FOREIGN KEY (source_npc_id) REFERENCES npcs(id) ON DELETE CASCADE,
                FOREIGN KEY (target_npc_id) REFERENCES npcs(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS inventory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE DEFAULT '',
                name TEXT NOT NULL UNIQUE,
                description TEXT NOT NULL DEFAULT '',
                quantity INTEGER NOT NULL DEFAULT 0,
                weight REAL NOT NULL DEFAULT 1.0,
                slot_size INTEGER NOT NULL DEFAULT 1,
                item_type TEXT NOT NULL DEFAULT 'misc',
                rarity TEXT NOT NULL DEFAULT 'common',
                enchantments TEXT NOT NULL DEFAULT '[]',
                stat_modifiers TEXT NOT NULL DEFAULT '{}',
                granted_abilities TEXT NOT NULL DEFAULT '[]',
                stack_limit INTEGER NOT NULL DEFAULT 20,
                carry_modifier REAL NOT NULL DEFAULT 1.0,
                container_bonus_weight REAL NOT NULL DEFAULT 0,
                container_bonus_slots INTEGER NOT NULL DEFAULT 0,
                dimensional_space INTEGER NOT NULL DEFAULT 0,
                equipped_slot TEXT NOT NULL DEFAULT '',
                item_stats TEXT NOT NULL DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS equipment_slots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                name TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'gear',
                capacity INTEGER NOT NULL DEFAULT 1,
                accepts TEXT NOT NULL DEFAULT '[]',
                source_item_code TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                sort_order INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS inventory_capacity_modifiers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE,
                source TEXT NOT NULL,
                weight_bonus REAL NOT NULL DEFAULT 0,
                slot_bonus INTEGER NOT NULL DEFAULT 0,
                carry_modifier REAL NOT NULL DEFAULT 1.0,
                dimensional_space INTEGER NOT NULL DEFAULT 0,
                active INTEGER NOT NULL DEFAULT 1,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS player_skills (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL UNIQUE,
                value INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT ''
            );

            CREATE TABLE IF NOT EXISTS abilities (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL DEFAULT '',
                name TEXT NOT NULL UNIQUE,
                description TEXT NOT NULL DEFAULT '',
                locked INTEGER NOT NULL DEFAULT 0,
                power_type TEXT NOT NULL DEFAULT 'linear',
                base_description TEXT NOT NULL DEFAULT '',
                cost TEXT NOT NULL DEFAULT '',
                prerequisites TEXT NOT NULL DEFAULT '',
                growth_math TEXT NOT NULL DEFAULT '',
                additions TEXT NOT NULL DEFAULT '',
                resource_cost TEXT NOT NULL DEFAULT '{}',
                source TEXT NOT NULL DEFAULT 'setup',
                growth TEXT NOT NULL DEFAULT '{}',
                growth_state TEXT NOT NULL DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE DEFAULT '',
                location_id INTEGER,
                npc_id INTEGER,
                title TEXT NOT NULL,
                summary TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'active',
                fame_score INTEGER NOT NULL DEFAULT 0,
                fame_scope TEXT NOT NULL DEFAULT 'local',
                rumor_summary TEXT NOT NULL DEFAULT '',
                persistence TEXT NOT NULL DEFAULT 'persistent',
                disappear_chance INTEGER NOT NULL DEFAULT 0,
                respawn_chance INTEGER NOT NULL DEFAULT 0,
                last_seen_turn INTEGER NOT NULL DEFAULT 0,
                turn INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (location_id) REFERENCES locations(id) ON DELETE SET NULL,
                FOREIGN KEY (npc_id) REFERENCES npcs(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                turn INTEGER NOT NULL,
                npc_id INTEGER,
                topic TEXT NOT NULL DEFAULT '',
                summary TEXT NOT NULL,
                player_claims TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (npc_id) REFERENCES npcs(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS response_drafts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                turn INTEGER NOT NULL,
                claim TEXT NOT NULL,
                verdict TEXT NOT NULL,
                skill TEXT NOT NULL DEFAULT '',
                difficulty_class INTEGER NOT NULL DEFAULT 10,
                result TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS aliases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alias TEXT NOT NULL UNIQUE,
                entity_type TEXT NOT NULL,
                entity_code TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS karma_history (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                turn INTEGER NOT NULL,
                delta INTEGER NOT NULL,
                total INTEGER NOT NULL,
                reason TEXT NOT NULL,
                visibility TEXT NOT NULL DEFAULT 'local',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS player_aliases (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                alias TEXT NOT NULL UNIQUE,
                reputation INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                active INTEGER NOT NULL DEFAULT 0,
                disguised INTEGER NOT NULL DEFAULT 0,
                disguise_description TEXT NOT NULL DEFAULT '',
                created_turn INTEGER NOT NULL DEFAULT 0,
                last_used_turn INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS turn_summaries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                turn INTEGER NOT NULL,
                summary TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS gm_notes (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                content TEXT NOT NULL DEFAULT '',
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS gm_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                turn INTEGER NOT NULL DEFAULT 0,
                trigger TEXT NOT NULL DEFAULT '',
                summary TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                priority INTEGER NOT NULL DEFAULT 3,
                location_id INTEGER,
                npc_id INTEGER,
                event_id INTEGER,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (location_id) REFERENCES locations(id) ON DELETE SET NULL,
                FOREIGN KEY (npc_id) REFERENCES npcs(id) ON DELETE SET NULL,
                FOREIGN KEY (event_id) REFERENCES events(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS faded_people (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                npc_id INTEGER NOT NULL,
                name TEXT NOT NULL DEFAULT '',
                location_id INTEGER NOT NULL DEFAULT 0,
                turn_faded INTEGER NOT NULL DEFAULT 0,
                record TEXT NOT NULL DEFAULT '{}',
                aliases TEXT NOT NULL DEFAULT '[]',
                conversation_ids TEXT NOT NULL DEFAULT '[]',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS turn_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                turn INTEGER NOT NULL,
                snapshot TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS model_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                turn INTEGER NOT NULL,
                phase TEXT NOT NULL,
                chars INTEGER NOT NULL,
                estimated_tokens INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS verification_memory (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                scope_key TEXT NOT NULL,
                check_name TEXT NOT NULL,
                intent TEXT NOT NULL DEFAULT '',
                turn_kind TEXT NOT NULL DEFAULT '',
                entity_codes TEXT NOT NULL DEFAULT '[]',
                confidence REAL NOT NULL DEFAULT 0,
                source TEXT NOT NULL DEFAULT '',
                last_verified_turn INTEGER NOT NULL DEFAULT 0,
                hit_count INTEGER NOT NULL DEFAULT 1,
                evidence TEXT NOT NULL DEFAULT '',
                context_signature TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(scope_key, check_name)
            );

            CREATE INDEX IF NOT EXISTS idx_verification_memory_scope
            ON verification_memory(scope_key, check_name);

            CREATE TABLE IF NOT EXISTS journal (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                turn INTEGER NOT NULL,
                kind TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS pacing (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );

            -- Tile catalog: abstract state tags like city / waterfall / mountain
            CREATE TABLE IF NOT EXISTS tile_states (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                category TEXT NOT NULL DEFAULT 'terrain',
                elevation INTEGER NOT NULL DEFAULT 0,
                walkable INTEGER NOT NULL DEFAULT 1,
                space_ok INTEGER NOT NULL DEFAULT 0,
                tags TEXT NOT NULL DEFAULT '[]',
                description TEXT NOT NULL DEFAULT ''
            );

            -- World presets: ages, environments, weighted state mixes
            CREATE TABLE IF NOT EXISTS world_presets (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL,
                age TEXT NOT NULL DEFAULT 'medieval',
                environment TEXT NOT NULL DEFAULT 'terrestrial',
                width INTEGER NOT NULL DEFAULT 32,
                height INTEGER NOT NULL DEFAULT 32,
                weights_json TEXT NOT NULL DEFAULT '{}',
                features_json TEXT NOT NULL DEFAULT '{}',
                description TEXT NOT NULL DEFAULT '',
                sort_order INTEGER NOT NULL DEFAULT 0
            );

            -- Image archive for tile art (user-made, generated, imported)
            CREATE TABLE IF NOT EXISTS tile_images (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                state_id TEXT NOT NULL,
                path TEXT NOT NULL DEFAULT '',
                data_url TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT 'user',
                prompt TEXT NOT NULL DEFAULT '',
                tags TEXT NOT NULL DEFAULT '',
                quality TEXT NOT NULL DEFAULT '8bit',
                disabled_forever INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (state_id) REFERENCES tile_states(id)
            );

            CREATE INDEX IF NOT EXISTS idx_tile_images_state ON tile_images(state_id);
            CREATE INDEX IF NOT EXISTS idx_tile_images_disabled ON tile_images(disabled_forever);

            -- Per-run suppress list (hide image for one campaign/map seed without deleting)
            CREATE TABLE IF NOT EXISTS tile_image_run_disable (
                image_id INTEGER NOT NULL,
                run_id TEXT NOT NULL,
                PRIMARY KEY (image_id, run_id),
                FOREIGN KEY (image_id) REFERENCES tile_images(id) ON DELETE CASCADE
            );

            -- Every "how much" decision the server rolled, for player audit.
            CREATE TABLE IF NOT EXISTS dice_rolls (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                turn INTEGER NOT NULL DEFAULT 0,
                tag TEXT NOT NULL DEFAULT '',
                kind TEXT NOT NULL DEFAULT '',
                notation TEXT NOT NULL DEFAULT '',
                rolls TEXT NOT NULL DEFAULT '[]',
                modifier INTEGER NOT NULL DEFAULT 0,
                raw_total INTEGER NOT NULL DEFAULT 0,
                value INTEGER NOT NULL DEFAULT 0,
                band TEXT NOT NULL DEFAULT '',
                seed INTEGER NOT NULL DEFAULT 0,
                inputs TEXT NOT NULL DEFAULT '{}',
                source TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE INDEX IF NOT EXISTS idx_dice_rolls_turn ON dice_rolls(turn);

            -- Names the world has committed to, keyed by what they name.
            -- A name given once must be the same name next time it is asked
            -- for; an invented name that is not written down is just a
            -- different kind of dodge. First writer wins.
            CREATE TABLE IF NOT EXISTS name_ledger (
                subject TEXT PRIMARY KEY,
                name TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT '',
                turn INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            -- Installed content packs (skills / powers / items / tables).
            CREATE TABLE IF NOT EXISTS content_packs (
                id TEXT PRIMARY KEY,
                label TEXT NOT NULL DEFAULT '',
                version TEXT NOT NULL DEFAULT '1',
                author TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                source TEXT NOT NULL DEFAULT 'user',
                enabled INTEGER NOT NULL DEFAULT 1,
                builtin INTEGER NOT NULL DEFAULT 0,
                checksum TEXT NOT NULL DEFAULT '',
                payload TEXT NOT NULL DEFAULT '{}',
                installed_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            -- One row per thing a pack contributed, so removal is exact.
            CREATE TABLE IF NOT EXISTS content_pack_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                pack_id TEXT NOT NULL,
                section TEXT NOT NULL,
                entry_code TEXT NOT NULL,
                entry_name TEXT NOT NULL DEFAULT '',
                payload TEXT NOT NULL DEFAULT '{}',
                UNIQUE(pack_id, section, entry_code),
                FOREIGN KEY (pack_id) REFERENCES content_packs(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_pack_entries_section
            ON content_pack_entries(section, entry_code);

            -- Generated / active maps
            CREATE TABLE IF NOT EXISTS world_maps (
                id TEXT PRIMARY KEY,
                preset_id TEXT NOT NULL DEFAULT '',
                seed INTEGER NOT NULL DEFAULT 0,
                width INTEGER NOT NULL DEFAULT 32,
                height INTEGER NOT NULL DEFAULT 32,
                age TEXT NOT NULL DEFAULT '',
                environment TEXT NOT NULL DEFAULT '',
                tiles_json TEXT NOT NULL DEFAULT '[]',
                player_x INTEGER NOT NULL DEFAULT 0,
                player_y INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                meta_json TEXT NOT NULL DEFAULT '{}'
            );

            CREATE TABLE IF NOT EXISTS quests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE DEFAULT '',
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'active',
                current_step INTEGER NOT NULL DEFAULT 1,
                total_steps INTEGER NOT NULL DEFAULT 1,
                reward_gold INTEGER NOT NULL DEFAULT 0,
                reward_xp INTEGER NOT NULL DEFAULT 0,
                reward_items TEXT NOT NULL DEFAULT '[]',
                difficulty TEXT NOT NULL DEFAULT 'normal',
                timer_turns INTEGER NOT NULL DEFAULT 0,
                turns_remaining INTEGER NOT NULL DEFAULT 0,
                giver_npc_id INTEGER,
                target_location_id INTEGER,
                created_turn INTEGER NOT NULL DEFAULT 0,
                completed_turn INTEGER NOT NULL DEFAULT 0,
                failed_turn INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS quest_steps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quest_id INTEGER NOT NULL,
                step_number INTEGER NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                location_code TEXT NOT NULL DEFAULT '',
                location_name TEXT NOT NULL DEFAULT '',
                location_coords TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                hidden INTEGER NOT NULL DEFAULT 0,
                revealed_at_step INTEGER NOT NULL DEFAULT 0,
                completed_turn INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                UNIQUE(quest_id, step_number),
                FOREIGN KEY (quest_id) REFERENCES quests(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS npc_player_relationships (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                npc_id INTEGER NOT NULL UNIQUE,
                affinity INTEGER NOT NULL DEFAULT 0,
                fear INTEGER NOT NULL DEFAULT 0,
                respect INTEGER NOT NULL DEFAULT 0,
                last_interaction TEXT NOT NULL DEFAULT '',
                interaction_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (npc_id) REFERENCES npcs(id) ON DELETE CASCADE
            );

            -- Hidden NPC psychology layer (narrator-only; never player-facing).
            -- Three tables hold the deep inner life of NPCs: private emotional states,
            -- hidden agendas, and family bonds between existing NPCs.

            CREATE TABLE IF NOT EXISTS npc_private_feelings (
                id               INTEGER PRIMARY KEY AUTOINCREMENT,
                npc_id           INTEGER NOT NULL,
                feeling_type     TEXT    NOT NULL,
                intensity        INTEGER NOT NULL DEFAULT 0,
                target_id        INTEGER,          -- -1 = player; else another npcs.id
                trigger_event    TEXT    NOT NULL DEFAULT '',
                turn_triggered   INTEGER NOT NULL DEFAULT 0,
                is_revealed      INTEGER NOT NULL DEFAULT 0,
                updated_at       TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(npc_id, feeling_type, target_id),
                FOREIGN KEY (npc_id) REFERENCES npcs(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_private_feelings_npc
            ON npc_private_feelings(npc_id);

            CREATE TABLE IF NOT EXISTS npc_agendas (
                id           INTEGER PRIMARY KEY AUTOINCREMENT,
                npc_id       INTEGER NOT NULL,
                agenda_type  TEXT    NOT NULL,
                target_id    INTEGER,              -- -1 = player; else another npcs.id
                priority     INTEGER NOT NULL DEFAULT 5,
                state        TEXT    NOT NULL DEFAULT 'ACTIVE',
                created_turn INTEGER NOT NULL DEFAULT 0,
                context_json TEXT    NOT NULL DEFAULT '{}',
                updated_at   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (npc_id) REFERENCES npcs(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_agendas_npc
            ON npc_agendas(npc_id, state);

            CREATE TABLE IF NOT EXISTS npc_family_ties (
                id                  INTEGER PRIMARY KEY AUTOINCREMENT,
                npc_id              INTEGER NOT NULL,
                relative_id         INTEGER NOT NULL,
                relationship_type   TEXT    NOT NULL,
                is_known_to_player  INTEGER NOT NULL DEFAULT 0,
                created_at          TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(npc_id, relative_id),
                FOREIGN KEY (npc_id)      REFERENCES npcs(id) ON DELETE CASCADE,
                FOREIGN KEY (relative_id) REFERENCES npcs(id) ON DELETE CASCADE
            );

            CREATE INDEX IF NOT EXISTS idx_family_ties_npc
            ON npc_family_ties(npc_id);

            CREATE INDEX IF NOT EXISTS idx_family_ties_relative
            ON npc_family_ties(relative_id);

            -- Town grid (docs/TownGrid.md 3.5): one generated city cell per row,
            -- made the first time a turn needs it and never regenerated.
            CREATE TABLE IF NOT EXISTS town_cells (
                map_id       TEXT    NOT NULL,
                cx           INTEGER NOT NULL,
                cy           INTEGER NOT NULL,
                city_id      TEXT    NOT NULL,
                gen_version  INTEGER NOT NULL,
                port_version INTEGER NOT NULL,
                side         INTEGER NOT NULL,
                era          TEXT    NOT NULL DEFAULT '',
                roads        TEXT    NOT NULL,
                segments     TEXT    NOT NULL,
                streets      TEXT    NOT NULL,
                plots        TEXT    NOT NULL,
                created_at   TEXT    NOT NULL DEFAULT CURRENT_TIMESTAMP,
                PRIMARY KEY (map_id, cx, cy)
            );

            -- What the player has seen of a town cell: append-only, newly seen bits per row.
            CREATE TABLE IF NOT EXISTS town_seen (
                id      INTEGER PRIMARY KEY AUTOINCREMENT,
                map_id  TEXT    NOT NULL,
                cx      INTEGER NOT NULL,
                cy      INTEGER NOT NULL,
                roads   TEXT    NOT NULL DEFAULT '',
                plots   TEXT    NOT NULL DEFAULT '',
                told    TEXT    NOT NULL DEFAULT '',
                turn    INTEGER NOT NULL DEFAULT 0
            );

            CREATE INDEX IF NOT EXISTS town_seen_cell ON town_seen (map_id, cx, cy);

            -- The census (docs/PremadePeople.md 4.1, 4.7; app/census.py): everyone in every
            -- house and shop of the world, written at world creation when AI_RPG_CENSUS=on.
            -- Never read by a turn whole; empty while the switch is off.
            -- home / workplace are the plot's n in its town cell (workplace NULL: none).
            CREATE TABLE IF NOT EXISTS cast (
                id         TEXT    NOT NULL PRIMARY KEY,
                city_id    TEXT    NOT NULL,
                cx         INTEGER NOT NULL,
                cy         INTEGER NOT NULL,
                home       INTEGER NOT NULL,
                workplace  INTEGER,
                name       TEXT    NOT NULL,
                given      TEXT    NOT NULL DEFAULT '',
                family     TEXT    NOT NULL DEFAULT '',
                sex        TEXT    NOT NULL,
                pronouns   TEXT    NOT NULL,
                age_band   TEXT    NOT NULL,
                trade      TEXT    NOT NULL DEFAULT '',
                role       TEXT    NOT NULL DEFAULT '',
                household  TEXT    NOT NULL DEFAULT '',
                traits     TEXT    NOT NULL DEFAULT '[]',
                born_day   INTEGER NOT NULL DEFAULT 0,
                died_day   INTEGER NOT NULL DEFAULT 0,
                npc_id     INTEGER NOT NULL DEFAULT 0,
                -- The household's second name in its male form (app/cast.py): one household, one key.
                family_key TEXT    NOT NULL DEFAULT '',
                -- The name registry the person was named from (app/name_registry.py).
                name_registry TEXT NOT NULL DEFAULT ''
            ) WITHOUT ROWID;

            CREATE INDEX IF NOT EXISTS cast_home ON cast (city_id, cx, cy, home);
            CREATE INDEX IF NOT EXISTS cast_work ON cast (city_id, cx, cy, workplace) WHERE workplace IS NOT NULL;
            CREATE INDEX IF NOT EXISTS cast_alive ON cast (city_id, cx, cy, died_day);

            -- One row per town tile: its running numbers and the last game day rolled.
            CREATE TABLE IF NOT EXISTS cast_tiles (
                city_id    TEXT    NOT NULL,
                cx         INTEGER NOT NULL,
                cy         INTEGER NOT NULL,
                population INTEGER NOT NULL DEFAULT 0,
                born       INTEGER NOT NULL DEFAULT 0,
                died       INTEGER NOT NULL DEFAULT 0,
                danger     REAL    NOT NULL DEFAULT 1.0,
                density    REAL    NOT NULL DEFAULT 1.0,
                last_day   INTEGER NOT NULL DEFAULT 0,
                PRIMARY KEY (city_id, cx, cy)
            );

            -- What the tile rolls did: one row per birth or death (or one per catch-up summary).
            CREATE TABLE IF NOT EXISTS cast_history (
                id        INTEGER PRIMARY KEY AUTOINCREMENT,
                day       INTEGER NOT NULL,
                city_id   TEXT    NOT NULL,
                cx        INTEGER NOT NULL,
                cy        INTEGER NOT NULL,
                kind      TEXT    NOT NULL,
                person_id TEXT    NOT NULL DEFAULT '',
                note      TEXT    NOT NULL DEFAULT ''
            );

            CREATE INDEX IF NOT EXISTS cast_history_day ON cast_history (day, city_id);

            -- Which world the census belongs to, and its era, culture and magic.
            CREATE TABLE IF NOT EXISTS cast_meta (
                key   TEXT PRIMARY KEY,
                value TEXT NOT NULL DEFAULT ''
            );
            """
        )

        _backup_before_first_alter(conn)
        try:
            _migrate_columns(conn)
        except sqlite3.OperationalError as exc:
            # Two connections migrate one save at once (the game and its read-only viewer
            # thread, a second window): the other added the column between this one's read
            # of the table and its ALTER. The column exists, which is what was wanted; read
            # the tables again and add only what is still missing.
            if "duplicate column" not in str(exc).lower():
                raise
            _migrate_columns(conn)
        _seed_tile_catalog(conn)

        start = conn.execute("SELECT id FROM locations WHERE name = ?", ("Mosswake Gate",)).fetchone()
        if start is None:
            start = conn.execute("SELECT id FROM locations WHERE code = ?", ("L1",)).fetchone()
        if start is None:
            cursor = conn.execute(
                "INSERT INTO locations (code, name, summary, visit_count) VALUES (?, ?, ?, ?)",
                (
                    "L1",
                    "Mosswake Gate",
                    "A damp frontier gate-town where caravans wait out the mist before entering the old roads.",
                    1,
                ),
            )
            start_id = int(cursor.lastrowid)
        else:
            start_id = int(start["id"])

        player = conn.execute("SELECT id FROM player WHERE id = 1").fetchone()
        if player is None:
            conn.execute(
                """
                INSERT INTO player (id, name, health, max_health, level, xp, gold, karma, current_location_id)
                VALUES (1, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                ("Wanderer", 20, 20, 1, 0, 12, 0, start_id),
            )

        conn.execute("INSERT OR IGNORE INTO pacing (key, value) VALUES ('turn', '0')")
        conn.execute("INSERT OR IGNORE INTO settings (key, value) VALUES ('setup_complete', 'false')")
        conn.execute("INSERT OR IGNORE INTO gm_notes (id, content) VALUES (1, '')")
        _migrate_purse_units(conn)
        conn.commit()
    finally:
        conn.close()


PURSE_MIGRATED_KEY = "purse_units_migrated"


def _migrate_purse_units(conn: sqlite3.Connection) -> None:
    """An old save's gold becomes its purse in base units, once (m1).

    ``purse_units = currency.from_legacy_gold(gold, set)`` with the world's set
    (12 gold -> 120000 copper in the coin set), and a settings row records it so
    it never runs twice. A save already holding units is left as it is.
    """
    import json

    try:
        if conn.execute("SELECT 1 FROM settings WHERE key = ?", (PURSE_MIGRATED_KEY,)).fetchone():
            return
        row = conn.execute("SELECT gold, purse_units FROM player WHERE id = 1").fetchone()
        if row is None:
            return
        from app import currency

        cset = currency.active_set(conn)
        gold = int(row["gold"] or 0)
        units = int(row["purse_units"] or 0)
        if units == 0 and gold > 0:
            units = currency.from_legacy_gold(gold, cset)
            conn.execute("UPDATE player SET purse_units = ? WHERE id = 1", (units,))
        conn.execute(
            "INSERT OR REPLACE INTO settings (key, value) VALUES (?, ?)",
            (PURSE_MIGRATED_KEY, json.dumps({"set": cset.get("id"), "from_gold": gold, "units": units})),
        )
    except sqlite3.Error:
        # The purse reader adopts gold anyway (app/purse.py units_of_row); the
        # explicit migration runs again on the next start.
        return


def _migrate_columns(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS quest_clocks (
            subject_key TEXT PRIMARY KEY,
            offers INTEGER NOT NULL,
            chance INTEGER NOT NULL,
            phase TEXT NOT NULL,
            phase_day INTEGER NOT NULL,
            quest_id INTEGER NOT NULL DEFAULT 0,
            last_day INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    # What a person carries or a place has lying about (app/clerk.py, the Clerk's
    # holdings record, docs/Clerk.md): owner_kind 'npc' | 'place', owner_id its row id.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS holdings (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            owner_kind TEXT NOT NULL,
            owner_id INTEGER NOT NULL,
            item_name TEXT NOT NULL,
            qty INTEGER NOT NULL DEFAULT 1,
            turn INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    # What the player owes whom (app/clerk.py, docs/Clerk.md stage 4): creditor_kind 'npc'
    # binds the row to an npcs id; 'name' is a creditor the backstory named that no row
    # holds yet, bound by the first payment "toward my debt" to someone here.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS debts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            creditor_kind TEXT NOT NULL DEFAULT 'npc',
            creditor_id INTEGER NOT NULL DEFAULT 0,
            creditor_name TEXT NOT NULL DEFAULT '',
            amount_units INTEGER NOT NULL DEFAULT 0,
            note TEXT NOT NULL DEFAULT '',
            turn INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    table_columns = {
        table: {row["name"] for row in conn.execute(f"PRAGMA table_info({table})").fetchall()}
        for table in ("locations", "npcs", "inventory", "events", "player", "abilities")
    }
    # The census (app/census.py): a household's family key and the name registry, added 2026-12-05.
    cast_columns = {row["name"] for row in conn.execute("PRAGMA table_info(cast)").fetchall()}
    for column in ("family_key", "name_registry"):
        if cast_columns and column not in cast_columns:
            conn.execute(f"ALTER TABLE cast ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
    if "code" not in table_columns["locations"]:
        conn.execute("ALTER TABLE locations ADD COLUMN code TEXT NOT NULL DEFAULT ''")
    location_columns = table_columns["locations"]
    for column, definition in (
        ("parent_id", "INTEGER NOT NULL DEFAULT 0"),
        ("kind", "TEXT NOT NULL DEFAULT ''"),
        ("open_minute", "INTEGER NOT NULL DEFAULT -1"),
        ("close_minute", "INTEGER NOT NULL DEFAULT -1"),
        ("settlement_size", "TEXT NOT NULL DEFAULT ''"),
        ("keeper_npc_id", "INTEGER NOT NULL DEFAULT 0"),
        # Town grid: the plot a venue row was realized from, and the city a
        # settlement row stands for (docs/TownGrid.md 3.5, 4.4).
        ("plot_id", "TEXT NOT NULL DEFAULT ''"),
        ("city_id", "TEXT NOT NULL DEFAULT ''"),
        # The turn the interpreter recorded this place destroyed (app/interpreter.py, #154); 0 = standing.
        ("destroyed_turn", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if column not in location_columns:
            conn.execute(f"ALTER TABLE locations ADD COLUMN {column} {definition}")
    if "code" not in table_columns["npcs"]:
        conn.execute("ALTER TABLE npcs ADD COLUMN code TEXT NOT NULL DEFAULT ''")
    if "code" not in table_columns["inventory"]:
        conn.execute("ALTER TABLE inventory ADD COLUMN code TEXT NOT NULL DEFAULT ''")
    if "code" not in table_columns["events"]:
        conn.execute("ALTER TABLE events ADD COLUMN code TEXT NOT NULL DEFAULT ''")

    npc_columns = table_columns["npcs"]
    for column, default in (
        ("personality", "''"),
        ("race", "'human'"),
        ("likes", "''"),
        ("principles", "''"),
        ("dislikes", "''"),
        ("rank", "'F'"),
        ("stat_profile", "'{}'"),
        ("skill_profile", "'{}'"),
        ("trust", "0"),
        ("pronouns", "''"),
    ):
        if column not in npc_columns:
            conn.execute(f"ALTER TABLE npcs ADD COLUMN {column} TEXT NOT NULL DEFAULT {default}" if column != "trust" else "ALTER TABLE npcs ADD COLUMN trust INTEGER NOT NULL DEFAULT 0")

    for column, definition in (
        ("health", "INTEGER NOT NULL DEFAULT 0"),
        ("max_health", "INTEGER NOT NULL DEFAULT 0"),
        ("attack_min", "INTEGER NOT NULL DEFAULT 0"),
        ("attack_max", "INTEGER NOT NULL DEFAULT 0"),
        ("defense", "INTEGER NOT NULL DEFAULT 0"),
        ("dodge", "INTEGER NOT NULL DEFAULT 0"),
        # full | event_worthy | nameless | background
        ("presence", "TEXT NOT NULL DEFAULT 'full'"),
        # 0–100 social/military power in a place (higher = more power)
        ("power_rank", "INTEGER NOT NULL DEFAULT 10"),
        ("portrait_eligible", "INTEGER NOT NULL DEFAULT 1"),
        ("shell", "INTEGER NOT NULL DEFAULT 0"),
        # Map position for NPC markers (-1 = not yet placed on map)
        ("map_x", "REAL NOT NULL DEFAULT -1"),
        ("map_y", "REAL NOT NULL DEFAULT -1"),
        # 1 = wandering/moving NPC whose position updates each turn
        ("is_moving", "INTEGER NOT NULL DEFAULT 0"),
        # Turn on which position was last updated (for throttling movement)
        ("last_moved_turn", "INTEGER NOT NULL DEFAULT 0"),
        # The venue this NPC works in (locations.id, 0 = none yet); set by
        # world.ensure_npc_workplace the first time it is needed (playtest #16)
        ("workplace_id", "INTEGER NOT NULL DEFAULT 0"),
        # The workplace before it is a place (playtest #27): JSON {kind, name,
        # parent_id}. world.plan_npc_workplace writes it; the location row is
        # only made when the player goes there, asks for it, or the story names it.
        ("workplace_plan", "TEXT NOT NULL DEFAULT ''"),
        # Town grid: the plot this NPC's planned workplace claims (TownGrid.md 4.4).
        ("workplace_plot", "TEXT NOT NULL DEFAULT ''"),
        # 1 once the player has told this person their name (playtest #78):
        # until then nobody in the fiction calls the player by it.
        ("knows_player_name", "INTEGER NOT NULL DEFAULT 0"),
        # People pencilled in (app/sketches.py): the turn a person was made on,
        # until a later turn brings them back; 0 = a known person.
        ("sketch_turn", "INTEGER NOT NULL DEFAULT 0"),
        # 1 when the prose that made the sketch named them as present where the player was
        # (sketches._named_here_when_made): a named person seen in the scene does not fade.
        ("sketch_named", "INTEGER NOT NULL DEFAULT 0"),
        # The turn the interpreter recorded this person dead (app/interpreter.py, #154);
        # 0 = alive. A later "returned" event sets it back to 0.
        ("died_turn", "INTEGER NOT NULL DEFAULT 0"),
        # Death as a 0/1 state (#154, Stell 2026-10-24): 1 = dead. Kept in step
        # with died_turn by interpreter.set_dead (a death, a return; rewind
        # restores the whole row).
        ("dead", "INTEGER NOT NULL DEFAULT 0"),
        # What a dead person's body is doing (app/interpreter.py, the dead leave a
        # body, 2026-10-24): '' lies where it fell, 'carried', 'buried'.
        ("body", "TEXT NOT NULL DEFAULT ''"),
        # An unnamed figure is stored by its kind and the next number for it
        # (app/unnamed.py, Stell 2026-10-24): "Ghoul" and 3 for Ghoul 3. The
        # number stays when the prose names them later; '' / 0 = a named person.
        ("kind", "TEXT NOT NULL DEFAULT ''"),
        ("kind_number", "INTEGER NOT NULL DEFAULT 0"),
        # What the person has to pay with, in the world's base units (app/clerk.py,
        # docs/Clerk.md). NULL until the first time they are asked to pay: the
        # clerk then rolls one from the role's band (seeded) and stores it.
        ("purse_units", "INTEGER"),
        # The census person this row is (app/census_play.py, docs/PremadePeople.md 4.2):
        # their id in `cast`; '' = a person the census did not make. Set once, when seated.
        ("cast_id", "TEXT NOT NULL DEFAULT ''"),
        # 1 = an outsider the engine made and named from the name registries (census run 9, U1): someone from
        # away with no census row; the only person row with no cast_id the census lets in besides numbered ones.
        ("outsider", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if column not in npc_columns:
            conn.execute(f"ALTER TABLE npcs ADD COLUMN {column} {definition}")
            # A save made before the column: its companions of many turns know
            # the name (playtest #78). Once, here; a person who only follows
            # the player through a scene has not been told it (7B run 30, T6).
            if column == "knows_player_name":
                try:
                    conn.execute(
                        "UPDATE npcs SET knows_player_name = 1 WHERE id IN (SELECT npc_id FROM party_members)"
                    )
                except Exception:
                    pass
            # A save from before the 0/1 state: its dead are the rows with a death turn.
            if column == "dead":
                conn.execute("UPDATE npcs SET dead = 1 WHERE died_turn > 0")
    # A census person's identity is locked at the writer (docs/PremadePeople.md 4.2,
    # app/census_play.py): for a row with a cast_id, a write that changes the name,
    # pronouns, role or workplace plot is put back and recorded here, whichever code
    # path issued it; census_play.refusals_to_ledger turns each into a ledger note.
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS npc_identity_refusals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            npc_id INTEGER NOT NULL,
            cast_id TEXT NOT NULL,
            field TEXT NOT NULL,
            kept TEXT NOT NULL DEFAULT '',
            given TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        """
        CREATE TRIGGER IF NOT EXISTS npcs_identity_lock
        AFTER UPDATE OF name, pronouns, role, workplace_plot ON npcs
        WHEN OLD.cast_id != '' AND NEW.cast_id = OLD.cast_id AND (
            NEW.name IS NOT OLD.name OR NEW.pronouns IS NOT OLD.pronouns
            OR NEW.role IS NOT OLD.role OR NEW.workplace_plot IS NOT OLD.workplace_plot)
        BEGIN
            INSERT INTO npc_identity_refusals (npc_id, cast_id, field, kept, given)
                SELECT OLD.id, OLD.cast_id, 'name', OLD.name, NEW.name WHERE NEW.name IS NOT OLD.name;
            INSERT INTO npc_identity_refusals (npc_id, cast_id, field, kept, given)
                SELECT OLD.id, OLD.cast_id, 'pronouns', OLD.pronouns, NEW.pronouns WHERE NEW.pronouns IS NOT OLD.pronouns;
            INSERT INTO npc_identity_refusals (npc_id, cast_id, field, kept, given)
                SELECT OLD.id, OLD.cast_id, 'role', OLD.role, NEW.role WHERE NEW.role IS NOT OLD.role;
            INSERT INTO npc_identity_refusals (npc_id, cast_id, field, kept, given)
                SELECT OLD.id, OLD.cast_id, 'workplace_plot', OLD.workplace_plot, NEW.workplace_plot
                WHERE NEW.workplace_plot IS NOT OLD.workplace_plot;
            UPDATE npcs SET name = OLD.name, pronouns = OLD.pronouns, role = OLD.role,
                workplace_plot = OLD.workplace_plot WHERE id = OLD.id;
        END
        """
    )

    player_columns = table_columns["player"]
    if "karma" not in player_columns:
        conn.execute("ALTER TABLE player ADD COLUMN karma INTEGER NOT NULL DEFAULT 0")
    for column, definition in (
        ("energy", "INTEGER NOT NULL DEFAULT 20"),
        ("max_energy", "INTEGER NOT NULL DEFAULT 20"),
        ("mana", "INTEGER NOT NULL DEFAULT 0"),
        ("max_mana", "INTEGER NOT NULL DEFAULT 0"),
        ("fatigue", "INTEGER NOT NULL DEFAULT 0"),
        ("max_fatigue", "INTEGER NOT NULL DEFAULT 20"),
        # The purse in the world's base units (m1, app/purse.py); gold is its
        # whole-gold mirror. Filled from gold once by _migrate_purse_units.
        ("purse_units", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if column not in player_columns:
            conn.execute(f"ALTER TABLE player ADD COLUMN {column} {definition}")
    for column, default in (
        ("public_name", "''"),
        ("title", "''"),
        ("age", "''"),
        ("sex", "''"),
        ("previous_life_age", "''"),
        ("previous_life_sex", "''"),
        ("backstory_mode", "'known'"),
        ("backstory", "''"),
        ("memory_policy", "'known'"),
        # The player's people, one of world_races (playtest #23); set at start
        # by app/world_facts.py from setup, a backstory, or human.
        ("race", "''"),
    ):
        if column not in player_columns:
            conn.execute(f"ALTER TABLE player ADD COLUMN {column} TEXT NOT NULL DEFAULT {default}")

    event_columns = table_columns["events"]
    for column, definition in (
        ("fame_score", "INTEGER NOT NULL DEFAULT 0"),
        ("fame_scope", "TEXT NOT NULL DEFAULT 'local'"),
        ("rumor_summary", "TEXT NOT NULL DEFAULT ''"),
        ("persistence", "TEXT NOT NULL DEFAULT 'persistent'"),
        ("disappear_chance", "INTEGER NOT NULL DEFAULT 0"),
        ("respawn_chance", "INTEGER NOT NULL DEFAULT 0"),
        ("last_seen_turn", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if column not in event_columns:
            conn.execute(f"ALTER TABLE events ADD COLUMN {column} {definition}")

    # World-event bus columns (walk ambushes, quest stages, forced portals, etc.)
    gm_cols = {row["name"] for row in conn.execute("PRAGMA table_info(gm_events)").fetchall()}
    for column, definition in (
        ("kind", "TEXT NOT NULL DEFAULT ''"),
        ("due_turn", "INTEGER NOT NULL DEFAULT 0"),
        ("force", "INTEGER NOT NULL DEFAULT 0"),
        ("payload", "TEXT NOT NULL DEFAULT '{}'"),
    ):
        if column not in gm_cols:
            conn.execute(f"ALTER TABLE gm_events ADD COLUMN {column} {definition}")

    ability_columns = table_columns["abilities"]
    for column in ("base_description", "cost", "prerequisites", "growth_math", "additions"):
        if column not in ability_columns:
            conn.execute(f"ALTER TABLE abilities ADD COLUMN {column} TEXT NOT NULL DEFAULT ''")
    if "resource_cost" not in ability_columns:
        conn.execute("ALTER TABLE abilities ADD COLUMN resource_cost TEXT NOT NULL DEFAULT '{}'")
    if "power_type" not in ability_columns:
        conn.execute("ALTER TABLE abilities ADD COLUMN power_type TEXT NOT NULL DEFAULT 'linear'")
    if "code" not in ability_columns:
        conn.execute("ALTER TABLE abilities ADD COLUMN code TEXT NOT NULL DEFAULT ''")
    # Powers are read-only rules the dice roller consults; they are never
    # re-derived by the model mid-play. roll_profile says which checks the
    # power modifies; magnitude_band is its default "how much" band.
    for column, definition in (
        ("read_only", "INTEGER NOT NULL DEFAULT 1"),
        ("roll_profile", "TEXT NOT NULL DEFAULT '{}'"),
        ("magnitude_band", "TEXT NOT NULL DEFAULT ''"),
        ("magnitude_kind", "TEXT NOT NULL DEFAULT ''"),
        ("activation", "TEXT NOT NULL DEFAULT 'active'"),
        ("pack_id", "TEXT NOT NULL DEFAULT ''"),
        # Engine growth (app/ability_growth.py): the expanded spec from the model's
        # seed, and the ability's own rank / XP / uses, advanced on every use.
        ("growth", "TEXT NOT NULL DEFAULT '{}'"),
        ("growth_state", "TEXT NOT NULL DEFAULT '{}'"),
    ):
        if column not in ability_columns:
            conn.execute(f"ALTER TABLE abilities ADD COLUMN {column} {definition}")
    # Backfill ability codes (AB1, AB2…) when missing
    try:
        bare = conn.execute(
            "SELECT id FROM abilities WHERE code = '' OR code IS NULL ORDER BY id"
        ).fetchall()
        for row in bare:
            conn.execute(
                "UPDATE abilities SET code = ? WHERE id = ?",
                (f"AB{int(row['id'])}", int(row["id"])),
            )
    except Exception:
        pass

    inventory_columns = table_columns["inventory"]
    for column, definition in (
        ("weight", "REAL NOT NULL DEFAULT 1.0"),
        ("slot_size", "INTEGER NOT NULL DEFAULT 1"),
        ("item_type", "TEXT NOT NULL DEFAULT 'misc'"),
        ("rarity", "TEXT NOT NULL DEFAULT 'common'"),
        ("enchantments", "TEXT NOT NULL DEFAULT '[]'"),
        ("stat_modifiers", "TEXT NOT NULL DEFAULT '{}'"),
        ("granted_abilities", "TEXT NOT NULL DEFAULT '[]'"),
        ("stack_limit", "INTEGER NOT NULL DEFAULT 20"),
        ("carry_modifier", "REAL NOT NULL DEFAULT 1.0"),
        ("container_bonus_weight", "REAL NOT NULL DEFAULT 0"),
        ("container_bonus_slots", "INTEGER NOT NULL DEFAULT 0"),
        ("dimensional_space", "INTEGER NOT NULL DEFAULT 0"),
        ("equipped_slot", "TEXT NOT NULL DEFAULT ''"),
        # --- item -> stats / powers wiring -------------------------------
        # stat_links: canonical stat keys only ({"strength": 2}), normalized
        #   from the free-text stat_modifiers the model may write.
        # power_codes: JSON array of abilities.code (AB1, AB2...) this item
        #   grants while equipped. Powers stay read-only; the item points at
        #   them rather than restating them.
        # roll_profile: which skill checks this item shifts, e.g.
        #   {"melee": 2, "stealth": -1}. The dice roller applies these
        #   automatically so the model never has to reason about modifiers.
        ("stat_links", "TEXT NOT NULL DEFAULT '{}'"),
        ("power_codes", "TEXT NOT NULL DEFAULT '[]'"),
        ("roll_profile", "TEXT NOT NULL DEFAULT '{}'"),
        ("pack_id", "TEXT NOT NULL DEFAULT ''"),
        # item_stats: the item's own numbers from setup gear (weight is also
        #   the weight column; durability, protection, value and rarity ride
        #   here as JSON so the card and the DM read the same figures).
        ("item_stats", "TEXT NOT NULL DEFAULT '{}'"),
    ):
        if column not in inventory_columns:
            conn.execute(f"ALTER TABLE inventory ADD COLUMN {column} {definition}")

    # Blank codes used to be filled from the row id (L2, or alpha B for id 2).
    # That collides when the id-derived code is already taken, and init_db
    # then dies on UNIQUE. Probe for a free code instead.
    for table, prefix in (("locations", "L"), ("inventory", "I"), ("events", "E")):
        _fill_blank_prefixed_codes(conn, table, prefix)
    _fill_blank_alpha_codes(conn, "npcs")

    # Quest tables (added in 0.10.0-wip)
    _existing_tables = {row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()}
    if "quests" not in _existing_tables:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS quests (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                code TEXT NOT NULL UNIQUE DEFAULT '',
                title TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'active',
                current_step INTEGER NOT NULL DEFAULT 1,
                total_steps INTEGER NOT NULL DEFAULT 1,
                reward_gold INTEGER NOT NULL DEFAULT 0,
                reward_xp INTEGER NOT NULL DEFAULT 0,
                reward_items TEXT NOT NULL DEFAULT '[]',
                difficulty TEXT NOT NULL DEFAULT 'normal',
                timer_turns INTEGER NOT NULL DEFAULT 0,
                turns_remaining INTEGER NOT NULL DEFAULT 0,
                giver_npc_id INTEGER,
                target_location_id INTEGER,
                created_turn INTEGER NOT NULL DEFAULT 0,
                completed_turn INTEGER NOT NULL DEFAULT 0,
                failed_turn INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );
            CREATE TABLE IF NOT EXISTS quest_steps (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                quest_id INTEGER NOT NULL,
                step_number INTEGER NOT NULL,
                title TEXT NOT NULL DEFAULT '',
                description TEXT NOT NULL DEFAULT '',
                location_code TEXT NOT NULL DEFAULT '',
                location_name TEXT NOT NULL DEFAULT '',
                location_coords TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL DEFAULT 'pending',
                hidden INTEGER NOT NULL DEFAULT 0,
                revealed_at_step INTEGER NOT NULL DEFAULT 0,
                completed_turn INTEGER NOT NULL DEFAULT 0,
                notes TEXT NOT NULL DEFAULT '',
                UNIQUE(quest_id, step_number),
                FOREIGN KEY (quest_id) REFERENCES quests(id) ON DELETE CASCADE
            );
        """)
    if "npc_player_relationships" not in _existing_tables:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS npc_player_relationships (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                npc_id INTEGER NOT NULL UNIQUE,
                affinity INTEGER NOT NULL DEFAULT 0,
                fear INTEGER NOT NULL DEFAULT 0,
                respect INTEGER NOT NULL DEFAULT 0,
                last_interaction TEXT NOT NULL DEFAULT '',
                interaction_count INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (npc_id) REFERENCES npcs(id) ON DELETE CASCADE
            );
        """)

    if "watched_npcs" not in _existing_tables:
        conn.executescript("""
            CREATE TABLE IF NOT EXISTS watched_npcs (
                npc_id INTEGER PRIMARY KEY,
                added_turn INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY (npc_id) REFERENCES npcs(id) ON DELETE CASCADE
            );
        """)

    # quest_steps location columns (added in 0.10.0-wip)
    qs_cols = {row["name"] for row in conn.execute("PRAGMA table_info(quest_steps)").fetchall()}
    if "location_name" not in qs_cols:
        try:
            conn.execute("ALTER TABLE quest_steps ADD COLUMN location_name TEXT NOT NULL DEFAULT ''")
        except Exception:
            pass
    if "location_coords" not in qs_cols:
        try:
            conn.execute("ALTER TABLE quest_steps ADD COLUMN location_coords TEXT NOT NULL DEFAULT ''")
        except Exception:
            pass
    # A quest may pay karma with its gold and XP (playtest #85b). Older quests read 0.
    q_cols = {row["name"] for row in conn.execute("PRAGMA table_info(quests)").fetchall()}
    if "reward_karma" not in q_cols:
        try:
            conn.execute("ALTER TABLE quests ADD COLUMN reward_karma INTEGER NOT NULL DEFAULT 0")
        except Exception:
            pass
    # The pay as the story named it, exact in the world's base units ("forty silver" is
    # 4000, not a whole gold). 0 reads reward_gold, as every older quest does.
    if "reward_units" not in q_cols:
        try:
            conn.execute("ALTER TABLE quests ADD COLUMN reward_units INTEGER NOT NULL DEFAULT 0")
        except Exception:
            pass
    # The pay ledger (app/quests.py): owed at filing, settled once on closing,
    # void when the job is turned down, failed or abandoned. Older rows read ''.
    for column, ddl in (
        ("pay_status", "TEXT NOT NULL DEFAULT ''"),
        ("pay_settled", "INTEGER NOT NULL DEFAULT 0"),
        ("pay_turn", "INTEGER NOT NULL DEFAULT 0"),
    ):
        if column not in q_cols:
            try:
                conn.execute(f"ALTER TABLE quests ADD COLUMN {column} {ddl}")
            except Exception:
                pass

    repair_npc_default_summaries(conn)
    repair_npc_roles(conn)
    # Saves that lost the Checks tab at setup (playtest #85a).
    repair_dice_toggle(conn)

    # Written rules for short setup choices (rank ladder and the other selections).
    try:
        from app.setting_templates import ensure_setting_template_table

        ensure_setting_template_table(conn)
    except Exception:
        pass

    # Per-world race and lore rows (playtest #8).
    try:
        from app.world_facts import ensure_world_fact_tables

        ensure_world_fact_tables(conn)
    except Exception:
        pass

    # Settled custom proficiencies (playtest #1).
    try:
        from app.proficiencies import ensure_proficiency_table

        ensure_proficiency_table(conn)
    except Exception:
        pass

    # Titles system (added in 0.10.0-wip)
    try:
        from app.titles import init_titles
        init_titles(conn)
    except Exception:
        pass

    # Party system (added in 0.10.0-wip)
    try:
        from app.party import init_party
        init_party(conn)
    except Exception:
        pass


# The placeholder NPC_NEW used to store as a summary (playtest #24). Saves from
# before the fix carry it, often with a note glued on: "Introduced this turn:
# Aria Aria is a baker with a steady hand and a sharp mind."
_INTRODUCED_PREFIX = "Introduced this turn:"


def strip_introduced_prefix(summary: str, name: str = "") -> str:
    """The summary without the old 'Introduced this turn: <Name>' placeholder."""
    text = str(summary or "").strip()
    if not text.lower().startswith(_INTRODUCED_PREFIX.lower()):
        return text
    rest = text[len(_INTRODUCED_PREFIX):].lstrip()
    name = str(name or "").strip()
    if name and rest.lower().startswith(name.lower()):
        rest = rest[len(name):]
    return rest.lstrip(" .,;:-").strip()


def repair_npc_default_summaries(conn: sqlite3.Connection) -> int:
    """Strip the placeholder from stored NPC summaries; returns rows changed."""
    try:
        rows = conn.execute(
            "SELECT id, name, summary FROM npcs WHERE summary LIKE ?", (f"{_INTRODUCED_PREFIX}%",)
        ).fetchall()
    except sqlite3.Error:
        return 0
    for row in rows:
        conn.execute(
            "UPDATE npcs SET summary = ? WHERE id = ?",
            (strip_introduced_prefix(row["summary"], row["name"]), int(row["id"])),
        )
    return len(rows)


# The Checks tab as the dropped payload stored it (playtest #85a): the
# SetupRequest defaults, which every save started before the fix carries.
_CHECK_FIELD_DROPPED = {
    "dice_checks_enabled": False,
    "dice_sides": 20,
    "check_difficulty": "normal",
    "event_check_frequency": "normal",
    "encounter_check_frequency": "normal",
    "partial_on_specialized_skill": True,
    "negative_outcomes": True,
    "show_rolls_in_ui": True,
    "contested_checks": True,
    "unskilled_mishaps": True,
    "auto_check_on_risky_actions": True,
    "attribute_floor_for_partial": 6,
    "specialized_skill_partial_threshold": 2,
    "custom_check_notes": "",
}


def _form_check_values(form: dict[str, Any]) -> dict[str, Any]:
    """The Checks-tab values a saved setup form shows, typed like the stored settings."""
    out: dict[str, Any] = {}
    for control in form.get("controls") or []:
        if not isinstance(control, dict):
            continue
        name = str(control.get("name") or "")
        if name not in _CHECK_FIELD_DROPPED:
            continue
        if str(control.get("type") or "") == "radio" and not control.get("checked"):
            continue
        value = control.get("value")
        default = _CHECK_FIELD_DROPPED[name]
        if isinstance(default, bool):
            out[name] = str(value).strip().lower() == "true"
        elif isinstance(default, int):
            try:
                out[name] = int(float(str(value)))
            except (TypeError, ValueError):
                continue
        else:
            out[name] = str(value or "")[: 1200 if name == "custom_check_notes" else 40]
    return out


def repair_dice_toggle(conn: sqlite3.Connection) -> bool:
    """Give saves started before playtest #85a the Checks tab the player chose.

    The setup payload never sent the Checks tab, so "Dice checks: On" was
    stored as off and the game rolled no dice (save 83a1ec4c). The form the
    player filled in was kept as game_start_form; where a stored check setting
    still holds the value the dropped payload wrote and the form says
    otherwise, the form wins. Runs once per save (the marker), so a later
    choice is never overridden. The marker is its own settings row, not a
    key on playthrough_options, which rides in every turn prompt. Returns
    True when it wrote.
    """
    try:
        rows = {
            str(row[0]): row[1]
            for row in conn.execute(
                "SELECT key, value FROM settings WHERE key IN "
                "('playthrough_options', 'game_start_form', 'check_settings_repaired')"
            ).fetchall()
        }
    except sqlite3.Error:
        return False
    try:
        options = json.loads(rows.get("playthrough_options") or "{}")
        form = json.loads(rows.get("game_start_form") or "{}")
    except (TypeError, ValueError):
        return False
    if rows.get("check_settings_repaired") or not isinstance(options, dict) or not options:
        return False
    if not isinstance(form, dict):
        return False
    chosen = _form_check_values(form)
    if "dice_checks_enabled" not in chosen:
        # No Checks tab in the saved form: nothing to restore from.
        return False
    # The turn reads the nested block when there is one, else the top level;
    # write where it reads.
    has_nested = isinstance(options.get("skill_check_settings"), dict)
    target = dict(options["skill_check_settings"]) if has_nested else options
    changed = []
    for name, value in chosen.items():
        stored = target.get(name, options.get(name))
        if stored == _CHECK_FIELD_DROPPED[name] and value != stored:
            target[name] = value
            changed.append(name)
    if has_nested:
        options["skill_check_settings"] = target
    if "dice_checks_enabled" in changed:
        options["dice_checks_enabled"] = bool(target["dice_checks_enabled"])
    upsert = "INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = excluded.value"
    if changed:
        conn.execute(upsert, ("playthrough_options", json.dumps(options)))
    conn.execute(upsert, ("check_settings_repaired", json.dumps({"playtest": "85a", "fields": changed})))
    return bool(changed)


def clean_role_text(role: Any) -> str:
    """A job as words: list punctuation trimmed, spaces collapsed (playtest #74:
    ", woodward ," from a comma-separated NPC_NEW line)."""
    text = re.sub(r"\s+", " ", str(role or "")).strip()
    return text.strip(" ,;").strip()


def repair_npc_roles(conn: sqlite3.Connection) -> int:
    """Clean stored roles and logged talk lines that kept the DSL's list commas
    (playtest #74); returns NPC rows changed. Clean rows are never touched."""
    changed = 0
    try:
        rows = conn.execute(
            "SELECT id, role FROM npcs WHERE role LIKE ',%' OR role LIKE '%,' OR role LIKE ';%' OR role LIKE '%;' "
            "OR role LIKE ' %' OR role LIKE '% '"
        ).fetchall()
    except sqlite3.Error:
        return 0
    for row in rows:
        clean = clean_role_text(row["role"]) or "local"
        if clean != row["role"]:
            conn.execute("UPDATE npcs SET role = ? WHERE id = ?", (clean, int(row["id"])))
            changed += 1
    try:
        for row in conn.execute(
            "SELECT id, topic, summary FROM conversations WHERE topic LIKE ',%' OR summary LIKE ',%'"
        ).fetchall():
            conn.execute(
                "UPDATE conversations SET topic = ?, summary = ? WHERE id = ?",
                (
                    str(row["topic"] or "").lstrip(" ,;"),
                    str(row["summary"] or "").lstrip(" ,;"),
                    int(row["id"]),
                ),
            )
    except sqlite3.Error:
        pass
    return changed


def _alpha_code(number: int) -> str:
    result = ""
    n = max(1, number)
    while n:
        n -= 1
        result = chr(65 + (n % 26)) + result
        n //= 26
    return result


def _used_codes(conn: sqlite3.Connection, table: str) -> set[str]:
    rows = conn.execute(
        f"SELECT code FROM {table} WHERE code IS NOT NULL AND TRIM(code) != ''"
    ).fetchall()
    return {str(row["code"]) for row in rows}


def _fill_blank_prefixed_codes(conn: sqlite3.Connection, table: str, prefix: str) -> None:
    rows = conn.execute(
        f"SELECT id FROM {table} WHERE code IS NULL OR TRIM(code) = '' ORDER BY id"
    ).fetchall()
    if not rows:
        return
    used = _used_codes(conn, table)
    n = 1
    for row in rows:
        while f"{prefix}{n}" in used:
            n += 1
        code = f"{prefix}{n}"
        used.add(code)
        n += 1
        conn.execute(f"UPDATE {table} SET code = ? WHERE id = ?", (code, int(row["id"])))


def _fill_blank_alpha_codes(conn: sqlite3.Connection, table: str) -> None:
    rows = conn.execute(
        f"SELECT id FROM {table} WHERE code IS NULL OR TRIM(code) = '' ORDER BY id"
    ).fetchall()
    if not rows:
        return
    used = _used_codes(conn, table)
    n = 1
    for row in rows:
        while _alpha_code(n) in used:
            n += 1
        code = _alpha_code(n)
        used.add(code)
        n += 1
        conn.execute(f"UPDATE {table} SET code = ? WHERE id = ?", (code, int(row["id"])))


def _seed_tile_catalog(conn: sqlite3.Connection) -> None:
    """Idempotent catalog of tile states + world presets for generation weights."""
    import json

    states = [
        # elevation 0 base
        ("plains", "Plains", "terrain", 0, 1, 0, ["open", "land"], "Open ground."),
        ("forest", "Forest", "terrain", 0, 1, 0, ["wood", "land"], "Wooded land."),
        ("desert", "Desert", "terrain", 0, 1, 0, ["arid", "land"], "Dry open sand or scrub."),
        ("swamp", "Swamp", "terrain", 0, 1, 0, ["wet", "land"], "Marsh and slow water."),
        ("tundra", "Tundra", "terrain", 0, 1, 0, ["cold", "land"], "Frozen plain."),
        ("ash", "Ash plain", "terrain", 0, 1, 0, ["waste", "land"], "Burned or volcanic ash."),
        ("beach", "Beach", "terrain", 0, 1, 0, ["coast", "land"], "Shore between land and sea."),
        ("water", "Water", "terrain", 0, 0, 0, ["sea", "lake"], "Open water; not walkable."),
        ("ice", "Ice", "terrain", 0, 1, 0, ["cold"], "Frozen water surface."),
        ("road", "Road", "structure", 0, 1, 0, ["path"], "Travel route."),
        ("ruins", "Ruins", "landmark", 0, 1, 0, ["old"], "Collapsed works."),
        ("city", "City", "settlement", 0, 1, 0, ["town", "urban"], "Dense settlement."),
        ("town", "Town", "settlement", 0, 1, 0, ["settlement"], "Small settlement."),
        ("village", "Village", "settlement", 0, 1, 0, ["settlement"], "Hamlet."),
        ("farm", "Farm", "settlement", 0, 1, 0, ["rural"], "Cultivated land."),
        ("waterfall", "Waterfall", "landmark", 0, 1, 0, ["water", "feature"], "Falling water feature."),
        ("monolith", "Monolith", "landmark", 0, 1, 0, ["mystic"], "Standing stone or artifact."),
        ("dungeon", "Dungeon", "landmark", 0, 1, 0, ["danger"], "Entrance to depths."),
        ("bridge", "Bridge", "structure", 0, 1, 0, ["path"], "Crossing."),
        ("harbor", "Harbor", "settlement", 0, 1, 0, ["coast"], "Docks and ships."),
        # elevation 1 raised / mountain band
        ("hill", "Hill", "terrain", 1, 1, 0, ["high"], "Raised land, still walkable."),
        ("mountain", "Mountain", "terrain", 1, 0, 0, ["high", "peak"], "Peak mass; elevation 1, multi-tile blobs."),
        ("cliff", "Cliff", "terrain", 1, 0, 0, ["edge", "high"], "Sheer face between elevations."),
        ("volcano", "Volcano", "landmark", 1, 0, 0, ["fire", "high"], "Active or dormant vent."),
        ("mesa", "Mesa", "terrain", 1, 1, 0, ["high", "arid"], "Flat-topped high land."),
        # space / far future
        ("void", "Void", "space", 0, 0, 1, ["space"], "Empty vacuum."),
        ("nebula", "Nebula", "space", 0, 0, 1, ["space"], "Clouded space."),
        ("asteroid", "Asteroid", "space", 0, 1, 1, ["space", "rock"], "Rock body."),
        ("station", "Station", "settlement", 0, 1, 1, ["space", "urban"], "Orbital habitat."),
        ("shipyard", "Shipyard", "settlement", 0, 1, 1, ["space"], "Construction docks."),
        ("gate", "Jump gate", "landmark", 0, 1, 1, ["space", "travel"], "FTL / portal structure."),
        ("colony", "Colony dome", "settlement", 0, 1, 1, ["space", "settlement"], "Sealed colony."),
        ("wreck", "Wreck", "landmark", 0, 1, 1, ["space", "danger"], "Derelict hulk."),
        ("anomaly", "Anomaly", "landmark", 0, 0, 1, ["space", "mystic"], "Spatial distortion."),
        # subterranean
        ("cavern", "Cavern", "terrain", 0, 1, 0, ["under"], "Open cave floor."),
        ("mushroom", "Mushroom grove", "terrain", 0, 1, 0, ["under"], "Fungal forest."),
        ("lava", "Lava", "terrain", 0, 0, 0, ["fire", "under"], "Molten rock."),
        ("crystal", "Crystal field", "landmark", 0, 1, 0, ["under", "mystic"], "Crystal growths."),
    ]
    for row in states:
        sid, label, cat, elev, walk, space, tags, desc = row
        conn.execute(
            """
            INSERT OR IGNORE INTO tile_states
              (id, label, category, elevation, walkable, space_ok, tags, description)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (sid, label, cat, elev, walk, space, json.dumps(tags), desc),
        )

    presets = [
        {
            "id": "forest_march",
            "label": "Forest March",
            "age": "medieval",
            "environment": "terrestrial",
            "width": 32,
            "height": 32,
            "weights": {
                "plains": 28, "forest": 34, "water": 10, "hill": 8, "mountain": 6,
                "road": 4, "village": 3, "town": 2, "ruins": 2, "waterfall": 1, "monolith": 1, "dungeon": 1,
            },
            "features": {"mountain_blob_min": 2, "mountain_blob_max": 5, "water_bodies": 2, "landmark_count": 4},
            "description": "Misty wood roads, small towns, low peaks.",
            "sort_order": 10,
        },
        {
            "id": "coastal_scrap",
            "label": "Coastal Scrap",
            "age": "industrial",
            "environment": "coastal",
            "width": 32,
            "height": 32,
            "weights": {
                "water": 28, "beach": 14, "plains": 18, "city": 4, "harbor": 4,
                "road": 6, "ruins": 5, "farm": 4, "cliff": 5, "mountain": 3, "wreck": 2, "monolith": 1,
            },
            "features": {"mountain_blob_min": 2, "mountain_blob_max": 4, "water_bodies": 1, "landmark_count": 5},
            "description": "Shipyards, beaches, scrap cliffs.",
            "sort_order": 20,
        },
        {
            "id": "ash_plain",
            "label": "Ash Plain",
            "age": "post_collapse",
            "environment": "volcanic",
            "width": 32,
            "height": 32,
            "weights": {
                "ash": 40, "plains": 12, "lava": 8, "volcano": 2, "mountain": 10,
                "ruins": 10, "road": 4, "dungeon": 3, "monolith": 3, "water": 4, "cliff": 4,
            },
            "features": {"mountain_blob_min": 3, "mountain_blob_max": 7, "water_bodies": 1, "landmark_count": 5},
            "description": "Burned waste, volcanoes, dead cities.",
            "sort_order": 30,
        },
        {
            "id": "mountain_pass",
            "label": "Mountain Pass",
            "age": "ancient",
            "environment": "alpine",
            "width": 28,
            "height": 28,
            "weights": {
                "mountain": 28, "hill": 18, "cliff": 10, "plains": 12, "forest": 10,
                "ice": 6, "water": 4, "road": 5, "village": 2, "monolith": 2, "dungeon": 2, "waterfall": 1,
            },
            "features": {"mountain_blob_min": 4, "mountain_blob_max": 10, "water_bodies": 1, "landmark_count": 3},
            "description": "High roads, cliffs, sparse villages.",
            "sort_order": 40,
        },
        {
            "id": "deep_caverns",
            "label": "Deep Caverns",
            "age": "timeless",
            "environment": "subterranean",
            "width": 28,
            "height": 28,
            "weights": {
                "cavern": 40, "mushroom": 14, "crystal": 6, "lava": 8, "water": 8,
                "ruins": 6, "dungeon": 5, "monolith": 3, "road": 4, "town": 2, "cliff": 4,
            },
            "features": {"mountain_blob_min": 0, "mountain_blob_max": 0, "water_bodies": 2, "landmark_count": 6},
            "description": "Underworld halls, fungus, crystal.",
            "sort_order": 50,
        },
        {
            "id": "orbital_belt",
            "label": "Orbital Belt",
            "age": "far_future",
            "environment": "orbital",
            "width": 32,
            "height": 32,
            "weights": {
                "void": 42, "asteroid": 18, "nebula": 10, "station": 6, "colony": 4,
                "shipyard": 3, "gate": 2, "wreck": 6, "anomaly": 3, "road": 2, "monolith": 1, "city": 1,
            },
            "features": {"mountain_blob_min": 0, "mountain_blob_max": 0, "water_bodies": 0, "landmark_count": 8, "space": True},
            "description": "Stations, gates, wrecks in vacuum.",
            "sort_order": 60,
        },
        {
            "id": "star_lane",
            "label": "Star Lane",
            "age": "space_opera",
            "environment": "deep_space",
            "width": 36,
            "height": 24,
            "weights": {
                "void": 50, "nebula": 16, "gate": 5, "station": 5, "wreck": 8,
                "anomaly": 6, "asteroid": 6, "shipyard": 2, "colony": 2,
            },
            "features": {"mountain_blob_min": 0, "mountain_blob_max": 0, "water_bodies": 0, "landmark_count": 6, "space": True},
            "description": "Deep-space travel board; sparse nodes.",
            "sort_order": 70,
        },
        {
            "id": "frontier_any",
            "label": "Anything Frontier",
            "age": "mixed",
            "environment": "multi",
            "width": 36,
            "height": 36,
            "weights": {
                "plains": 16, "forest": 12, "water": 10, "desert": 8, "mountain": 7,
                "city": 3, "ruins": 5, "road": 5, "monolith": 2, "waterfall": 1,
                "station": 2, "void": 6, "asteroid": 3, "gate": 1, "ash": 4, "harbor": 2, "dungeon": 2, "cliff": 3, "hill": 6, "town": 2,
            },
            "features": {"mountain_blob_min": 2, "mountain_blob_max": 6, "water_bodies": 2, "landmark_count": 7, "space": True},
            "description": "Kitchen-sink board for mixed-age campaigns.",
            "sort_order": 5,
        },
    ]
    for p in presets:
        conn.execute(
            """
            INSERT OR IGNORE INTO world_presets
              (id, label, age, environment, width, height, weights_json, features_json, description, sort_order)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                p["id"], p["label"], p["age"], p["environment"], p["width"], p["height"],
                json.dumps(p["weights"]), json.dumps(p["features"]), p["description"], p["sort_order"],
            ),
        )
