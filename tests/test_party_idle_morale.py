"""Quiet turns never send a companion away (playtest #133).

7B run 3, T74 and T99: "Party member left: Hargrave - Morale collapsed: idle"
while Hargrave stood in the scene talking. Idle drift was -2 a turn from 50.
"""
from __future__ import annotations

import sqlite3
import unittest

from app import party


def _db() -> sqlite3.Connection:
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE npcs (id INTEGER PRIMARY KEY, name TEXT, location_id INTEGER);
        CREATE TABLE player (id INTEGER PRIMARY KEY, current_location_id INTEGER, health INTEGER, max_health INTEGER);
        CREATE TABLE pacing (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE settings (key TEXT PRIMARY KEY, value TEXT);
        INSERT INTO player VALUES (1, 7, 20, 20);
        INSERT INTO pacing VALUES ('turn', '1');
        INSERT INTO npcs VALUES (1, 'Hargrave Pike', 7), (2, 'Mira Holt', 3);
        """
    )
    party.init_party(conn)
    conn.execute("INSERT INTO party_members (npc_id, npc_name, morale) VALUES (1, 'Hargrave Pike', 50), (2, 'Mira Holt', 50)")
    return conn


def _morale(conn, npc_id: int) -> int:
    return int(conn.execute("SELECT morale FROM party_members WHERE npc_id = ?", (npc_id,)).fetchone()[0])


class IdleMoraleTests(unittest.TestCase):
    def test_a_hundred_quiet_turns_send_nobody_away(self):
        conn = _db()
        for _ in range(100):
            self.assertEqual(party.tick_party_morale({"narration": "The tide turns."}, conn=conn), [])
        self.assertEqual(_morale(conn, 1), party.IDLE_MORALE_FLOOR)
        self.assertEqual(_morale(conn, 2), party.IDLE_MORALE_FLOOR)

    def test_a_companion_here_and_in_the_prose_does_not_drift(self):
        conn = _db()
        for _ in range(10):
            party.tick_party_morale({"narration": "Hargrave laughs and points at the gulls."}, conn=conn)
        self.assertEqual(_morale(conn, 1), 50)
        # Mira is named but somewhere else: she still drifts.
        party.tick_party_morale({"narration": "You think of Mira."}, conn=conn)
        self.assertLess(_morale(conn, 2), 50)

    def test_the_prose_in_segments_counts_too(self):
        conn = _db()
        party.tick_party_morale({"narration_segments": [{"text": "Hargrave nods."}]}, conn=conn)
        self.assertEqual(_morale(conn, 1), 50)

    def test_harm_can_still_break_morale(self):
        conn = _db()
        conn.execute("UPDATE player SET health = 2")
        left = []
        for _ in range(10):
            left += party.tick_party_morale({"narration": "Hargrave drags you on."}, conn=conn)
        self.assertIn("Hargrave Pike", [m["npc_name"] for m in left])
        self.assertTrue(all("near death" in m["reason"] for m in left))


if __name__ == "__main__":
    unittest.main()
