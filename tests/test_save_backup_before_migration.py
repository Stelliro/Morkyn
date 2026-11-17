"""A played save is copied before a migration alters its tables (TODO g13).

A schema change rewrote old saves in place (npcs.dead) and there was nothing to
go back to. The copy is taken the moment the first ALTER TABLE is prepared, so a
save that needs no change, a new save and an unplayed one are never copied.
"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))
from playtest_setup_presets import isolated_data_env  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-save-backup-"))
_ENV = isolated_data_env(str(_TMP))
_SAVED_ENV: dict[str, str | None] = {}


def setUpModule():
    _SAVED_ENV.update({key: os.environ.get(key) for key in _ENV})
    os.environ.update(_ENV)


def tearDownModule():
    for key, value in _SAVED_ENV.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value


class SaveBackupBeforeMigration(unittest.TestCase):
    def setUp(self):
        from app import db

        self.db = db
        self.path = Path(tempfile.mkdtemp(prefix="save-", dir=_TMP)) / "world.db"
        self._old = os.environ.get("AI_RPG_DB")
        os.environ["AI_RPG_DB"] = str(self.path)
        db.init_db()

    def tearDown(self):
        if self._old is None:
            os.environ.pop("AI_RPG_DB", None)
        else:
            os.environ["AI_RPG_DB"] = self._old

    def _backups(self) -> list[Path]:
        return sorted(self.path.parent.glob("world.db.bak-*"))

    def _an_old_save(self, turn: int) -> None:
        """The save as an older build left it: one column a later build adds is not there yet."""
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("UPDATE pacing SET value = ? WHERE key = 'turn'", (str(turn),))
            conn.execute("UPDATE player SET name = 'Isk' WHERE id = 1")
            conn.execute("ALTER TABLE player DROP COLUMN karma")
            conn.commit()

    def test_a_new_save_and_a_save_that_needs_no_change_are_not_copied(self):
        self.assertEqual(self._backups(), [])
        with closing(sqlite3.connect(self.path)) as conn:
            conn.execute("UPDATE pacing SET value = '12' WHERE key = 'turn'")
            conn.commit()
        self.db.init_db()
        self.assertEqual(self._backups(), [])

    def test_an_unplayed_save_is_migrated_without_a_copy(self):
        self._an_old_save(turn=0)
        self.db.init_db()
        self.assertEqual(self._backups(), [])

    def test_a_played_save_is_copied_as_it_was_before_the_change(self):
        self._an_old_save(turn=12)
        self.db.init_db()
        (backup,) = self._backups()
        with closing(sqlite3.connect(backup)) as conn:
            columns = [row[1] for row in conn.execute("PRAGMA table_info(player)")]
            self.assertNotIn("karma", columns)
            self.assertEqual(conn.execute("SELECT name FROM player WHERE id = 1").fetchone()[0], "Isk")
            self.assertEqual(conn.execute("SELECT value FROM pacing WHERE key = 'turn'").fetchone()[0], "12")
        with closing(sqlite3.connect(self.path)) as conn:
            self.assertIn("karma", [row[1] for row in conn.execute("PRAGMA table_info(player)")])
            self.assertEqual(conn.execute("SELECT name FROM player WHERE id = 1").fetchone()[0], "Isk")
        # The migrated save needs no further change: no second copy.
        self.db.init_db()
        self.assertEqual(len(self._backups()), 1)

    def test_only_the_newest_copies_are_kept(self):
        for stamp in ("20200101-000001", "20200101-000002", "20200101-000003", "20200101-000004"):
            (self.path.parent / f"world.db.bak-{stamp}").write_bytes(b"old")
        made = self.db.backup_save()
        kept = self._backups()
        self.assertEqual(len(kept), self.db.SAVE_BACKUPS_KEPT)
        self.assertIn(made, kept)
        self.assertNotIn(self.path.parent / "world.db.bak-20200101-000001", kept)

    def test_a_missing_save_is_no_error(self):
        self.assertIsNone(self.db.backup_save(self.path.parent / "nothing.db"))


if __name__ == "__main__":
    unittest.main()
