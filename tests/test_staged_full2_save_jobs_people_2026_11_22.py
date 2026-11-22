"""Save slots, jobs, people and checks from the second full staged 8B run (build 700e7e6, 2026-11-22).

Evidence: playtest-runs/2026-11-22-full/stage_<name>/run1 (trace file number = turn number + 1).

persist:   a slot saved and loaded lost trade_offers, price_index, price_ledger, dice_rolls (none in WORLD_TABLES).
fighting:  every turn swallowed JSONDecodeError in _json (plain-text settings), TypeError in _int_or_none,
           _float and _int_from_any (None fed to the converters).
"""
from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

os.environ.update(isolated_data_env(tempfile.mkdtemp(prefix="morkyn-staged2-save-jobs-people-")))

from app import model_limits, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402


def _start():
    world.start_playthrough({"player_name": "Ash", "start_location": "Low Gate", "special_ability_origin": "none"})


def _tables(conn) -> set[str]:
    return {str(r["name"]) for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table'").fetchall()}


class SlotCarriesEveryTable(unittest.TestCase):
    def test_every_schema_table_is_carried_or_listed_as_not_carried(self):
        init_db()
        _start()
        with connect().closing() as conn:
            names = _tables(conn)
        carried = set(world.WORLD_TABLES)
        excluded = set(world.SLOT_EXCLUDED_TABLES)
        self.assertFalse(carried & excluded, "a table cannot be both carried and not carried")
        missing = sorted(names - carried - excluded)
        self.assertEqual(missing, [], "tables a slot neither carries nor lists as not carried")
        for table in world.WORLD_TABLES:
            self.assertIn(table, world.RESTORE_ORDER, table)
        # The rewind record is deliberately not carried (see SLOT_EXCLUDED_TABLES).
        self.assertIn("turn_snapshots", excluded)

    def test_persist_tables_round_trip_through_a_slot(self):
        init_db()
        _start()
        with connect().closing() as conn:
            conn.execute("INSERT INTO dice_rolls (turn, tag, kind) VALUES (3, 'persuasion', 'check')")
            conn.execute(
                "INSERT INTO price_index (item_key, item_name, first_price, avg_price, min_price, max_price, "
                "last_price) VALUES ('rope', 'rope', 300, 300, 300, 300, 300)"
            )
            conn.execute("INSERT INTO trade_offers (code, status) VALUES ('T1', 'offered')")
        with connect().closing() as conn:
            before = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
                      for t in ("dice_rolls", "price_index", "trade_offers")}
        world.save_campaign_slot("slotcheck")
        _start()  # a new game empties them
        with connect().closing() as conn:
            for table in ("dice_rolls", "price_index", "trade_offers"):
                self.assertEqual(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0], 0, table)
        world.load_campaign_slot("slotcheck")
        with connect().closing() as conn:
            after = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in before}
        self.assertEqual(after, before)


class ConvertersDoNotRaiseOnBlanks(unittest.TestCase):
    """Fighting stage: the routine swallowed exceptions on every turn."""

    def test_plain_text_and_cleared_settings_read_without_a_decode_error(self):
        self.assertEqual(world._setting_value("frontier fantasy market town"), "frontier fantasy market town")
        self.assertIsNone(world._setting_value("None"))
        self.assertIsNone(world._setting_value("null"))
        self.assertEqual(world._setting_value('{"a": 1}'), {"a": 1})
        self.assertEqual(world._setting_value("3"), 3)
        self.assertIs(world._setting_value("true"), True)

    def test_none_is_stored_as_json_null(self):
        init_db()
        with connect().closing() as conn:
            world._set_setting(conn, "weather_announce_pending", None)
        with connect().closing() as conn:
            raw = conn.execute("SELECT value FROM settings WHERE key = 'weather_announce_pending'").fetchone()[0]
        self.assertEqual(raw, "null")

    def test_converters_take_none_and_blank_without_raising(self):
        self.assertEqual(world._json("", {}), {})
        self.assertEqual(world._float(None, 1.5), 1.5)
        self.assertEqual(world._int_from_any(None, 4), 4)
        self.assertEqual(world._int_from_any("", 4), 4)
        self.assertIsNone(model_limits._int_or_none(None))
        self.assertEqual(model_limits._int_or_none("32"), 32)

    def test_settings_read_raises_nothing(self):
        init_db()
        with connect().closing() as conn:
            world._set_setting(conn, "world_epoch_label", "frontier fantasy market town")
            conn.execute("INSERT OR REPLACE INTO settings (key, value) VALUES ('weather_announce_pending', 'None')")
        with connect().closing() as conn:
            calls = []
            real = json.loads

            def spy(value, *a, **k):
                calls.append(value)
                return real(value, *a, **k)

            json.loads = spy
            try:
                got = world._settings(conn)
            finally:
                json.loads = real
        self.assertEqual(got["world_epoch_label"], "frontier fantasy market town")
        self.assertIsNone(got["weather_announce_pending"])
        self.assertNotIn("frontier fantasy market town", calls)
        self.assertNotIn("None", calls)


if __name__ == "__main__":
    unittest.main()
