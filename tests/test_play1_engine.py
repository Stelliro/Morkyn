"""
Stell's own playtest of 2026-12-14 (installed 0.11.8 build, census and clerk on, Hermes 8B, campaign 73037763):
five engine faults, rows 177, 180, 181, 182 and 183 of docs/PLAYTEST_ISSUES.md. No model runs.

  * 180: every save write and note of the packaged build had ``at: []``. A PyInstaller module's ``co_filename`` is
    relative ("app/world.py", read from the build's PYZ), and the ledger kept only paths containing "/app/".
  * 177: a wait of 1012 minutes on the road posted seven job offers ('Word of a missing crate' x2, "The watch's
    errand" x2, 'A parcel to carry' x2, 'A debt of bread'). All seven were notice-board clocks of towns far from the
    player (C1, C3, C12, C20, C32); the personal clocks of the eight shopkeepers seated in view were armed too.
  * 182: the opening on the start street handed eight shopkeepers to the narrator.
  * 181: "i introduce myself to the traveler and ask where she is heading." rated free, rolled (by design; see the
    test).
  * 183: karma 0 -> 3 on the travel_traveler event turn, from "area:L3:helped_player_in_event".
"""
from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

import test_census_start as S  # noqa: E402  (its sandboxed data dir, the map and its helpers)


def setUpModule():
    S.setUpModule()


def tearDownModule():
    S.tearDownModule()


# ---------------------------------------------------------------------------
# Row 180: the code sites of a frozen build
# ---------------------------------------------------------------------------


def _frozen_module(filename: str):
    """A module whose functions carry ``filename`` as their co_filename, as a PyInstaller build's do."""
    source = (
        "def write(ledger):\n"
        "    ledger.on_sql('UPDATE player SET karma = 3 WHERE id = 1')\n"
        "\n"
        "def swallow(handler):\n"
        "    try:\n"
        "        int('x')\n"
        "    except ValueError as exc:\n"
        "        return handler(write.__code__, 0, exc)\n"
    )
    scope: dict = {}
    exec(compile(source, filename, "exec"), scope)
    return scope


class Row180FrozenCodeSites(unittest.TestCase):
    def test_the_games_modules_are_known_by_every_path_shape(self):
        from app.turn_ledger import _is_game_file

        for name in ("app/world.py", "app\\world.py", "/home/x/Morkyn/app/world.py",
                     "C:\\Morkyn\\_internal\\app\\world.py", "_internal/app/census_play.py"):
            self.assertTrue(_is_game_file(name), name)
        for name in ("fastapi/routing.py", "/usr/lib/python3.12/json/__init__.py", "mapp/world.py", "application.py"):
            self.assertFalse(_is_game_file(name), name)
        self.assertTrue(_is_game_file("tools/api_bridge_playtest.py", ("app", "tools")))

    def test_a_write_from_a_frozen_module_records_its_site(self):
        """T7 of the played game: 0 of 53 writes had a site; the build's app/world.py is read as 'app/world.py'."""
        from app import turn_ledger

        for filename in ("app/world.py", "app\\world.py"):
            ledger = turn_ledger.Ledger("test")
            _frozen_module(filename)["write"](ledger)
            self.assertEqual(len(ledger.writes), 1)
            at = ledger.writes[0]["at"]
            self.assertTrue(at and at[0].startswith("world.py:") and at[0].endswith(" write"), (filename, at))

    def test_a_swallowed_error_in_a_frozen_module_is_kept(self):
        from app import turn_ledger

        ledger = turn_ledger.Ledger("test")
        token = turn_ledger._CURRENT.set(ledger)
        try:
            _frozen_module("app/world.py")["swallow"](turn_ledger._on_handled)
            self.assertEqual(len(ledger.swallowed), 1, ledger.swallowed)
            _frozen_module("fastapi/routing.py")["swallow"](turn_ledger._on_handled)
            self.assertEqual(len(ledger.swallowed), 1, "a library's own handled error is not the game's")
        finally:
            turn_ledger._CURRENT.reset(token)


# ---------------------------------------------------------------------------
# Row 177: offers only from a giver the player is with
# ---------------------------------------------------------------------------

# The played world's start town and its far notice board (quest #1 of the save).
FAR_NOTICE = "C1:8745:14174:3"
ROAD = {"x": 4495, "y": 8586}       # the player's map cell on the road at T5
BOARD = {"x": 8745, "y": 14174}     # Varrickhold's cell with that board


def _chart(player: dict) -> dict:
    return {
        "player": dict(player),
        "cities": [{"id": "C1", "name": "Varrickhold", "cells": [
            {"x": BOARD["x"], "y": BOARD["y"], "side": 64,
             "notices": [{"id": FAR_NOTICE, "kind": "pinboard", "x": BOARD["x"], "y": BOARD["y"]}]}]}],
    }


_DBS = [0]


def _fresh_db(stem: str) -> None:
    _DBS[0] += 1
    S._new_db(f"{stem}-{_DBS[0]}.db")


class Row177ClockOffers(unittest.TestCase):
    def setUp(self):
        _fresh_db("play1-quests")
        from app.db import connect

        with connect().closing() as conn:
            self.here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])

    def _clock(self, conn, key: str) -> None:
        conn.execute("INSERT OR REPLACE INTO quest_clocks (subject_key, offers, chance, phase, phase_day, quest_id, "
                     "last_day) VALUES (?, 1, 100, 'waiting', 1, 0, 1)", (key,))

    def _tick(self, conn, chart: dict | None, to_day: int = 2) -> list[int]:
        from app import local_intel

        with mock.patch("app.tile_world.get_map", return_value=chart), S._notes() as notes:
            posted = local_intel.tick_quest_clocks(conn, from_day=to_day - 1, to_day=to_day)
        self.notes = notes
        return posted

    def _npc(self, conn, name: str, location_id: int, *, spoken: bool) -> int:
        cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES (?, ?, ?, 'baker')",
                           (name[:1].upper() + str(location_id) + name[-1:], location_id, name))
        npc_id = int(cur.lastrowid)
        conn.execute("INSERT OR REPLACE INTO quest_clocks (subject_key, offers, chance, phase, phase_day, quest_id, "
                     "last_day) VALUES (?, 0, 0, 'waiting', 1, 0, 1)", (f"npc:{npc_id}",))
        if spoken:
            conn.execute("INSERT INTO conversations (turn, npc_id, summary) VALUES (3, ?, 'asked where she is heading')",
                         (npc_id,))
        return npc_id

    def test_a_board_far_from_the_player_posts_nothing_and_its_own_town_does(self):
        from app.db import connect

        with connect().closing() as conn:
            self._clock(conn, f"notice:{FAR_NOTICE}")
            self.assertEqual(self._tick(conn, _chart(ROAD)), [])
            self.assertFalse(conn.execute("SELECT id FROM quests").fetchall())
            held = [n for n in self.notes if n[:2] == ("quest", "clock_offers_held_giver_away")]
            self.assertTrue(held and held[0][2]["held"] >= 1, self.notes)
            # The clock waits untouched and posts on a day the player is in Varrickhold.
            row = conn.execute("SELECT phase, quest_id FROM quest_clocks WHERE subject_key = ?",
                               (f"notice:{FAR_NOTICE}",)).fetchone()
            self.assertEqual((row["phase"], int(row["quest_id"])), ("waiting", 0))
            posted = self._tick(conn, _chart(BOARD), to_day=3)
            self.assertEqual(len(posted), 1)
            self.assertEqual(conn.execute("SELECT notes FROM quests WHERE id = ?", (posted[0],)).fetchone()[0],
                             f"clock:notice:{FAR_NOTICE}")
            conn.commit()

    def test_a_person_only_seated_in_view_offers_nothing_until_spoken_with(self):
        """T1 seated eight shopkeepers in view; npc:4, npc:5 and npc:6 had armed clocks and none was spoken to."""
        from app.db import connect

        with connect().closing() as conn:
            baker = self._npc(conn, "Freyveig Ivarsdottir", self.here, spoken=False)
            self._clock(conn, f"npc:{baker}")
            self.assertEqual(self._tick(conn, None), [])
            conn.execute("INSERT INTO conversations (turn, npc_id, summary) VALUES (4, ?, 'bought bread')", (baker,))
            posted = self._tick(conn, None, to_day=3)
            self.assertEqual(len(posted), 1)
            self.assertEqual(int(conn.execute("SELECT giver_npc_id FROM quests WHERE id = ?",
                                              (posted[0],)).fetchone()[0]), baker)
            conn.commit()

    def test_a_person_spoken_with_offers_nothing_while_the_player_is_elsewhere(self):
        """The traveller spoken to at T3 (npc 9) stays on the road; the player is in another place."""
        from app.db import connect

        with connect().closing() as conn:
            other = int(conn.execute("INSERT INTO locations (code, name) VALUES ('L99', 'The Play1 Road')").lastrowid)
            traveller = self._npc(conn, "Traveler 1", other, spoken=True)
            self._clock(conn, f"npc:{traveller}")
            self.assertEqual(self._tick(conn, None), [])
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (other,))
            self.assertEqual(len(self._tick(conn, None, to_day=3)), 1)
            conn.commit()

    def test_no_two_open_jobs_share_a_title(self):
        """'Word of a missing crate', "The watch's errand" and 'A parcel to carry' were each open twice at once."""
        from app import local_intel
        from app.db import connect
        from app.quests import create_quest

        titles = [title for title, _ in local_intel._OFFERS]
        with connect().closing() as conn:
            baker = self._npc(conn, "Freyveig Ivarsdottir", self.here, spoken=True)
            for title in titles[:-1]:
                create_quest(conn, title=title, steps=[{"title": title}], status="offered", notes="clock:npc:999")
            self._clock(conn, f"npc:{baker}")
            posted = self._tick(conn, None)
            self.assertEqual(len(posted), 1)
            self.assertEqual(conn.execute("SELECT title FROM quests WHERE id = ?", (posted[0],)).fetchone()[0],
                             titles[-1], "the one title not open is taken")
            # Every title is open now: the next offer is not filed, the clock goes back to waiting.
            conn.execute("UPDATE quest_clocks SET chance = 0 WHERE subject_key = ?", (f"npc:{baker}",))  # stays up
            other = self._npc(conn, "Hauk Brandsson", self.here, spoken=True)
            self._clock(conn, f"npc:{other}")
            self.assertEqual(self._tick(conn, None, to_day=3), [])
            self.assertTrue([n for n in self.notes if n[:2] == ("quest", "clock_offer_title_taken")], self.notes)
            row = conn.execute("SELECT phase, quest_id FROM quest_clocks WHERE subject_key = ?",
                               (f"npc:{other}",)).fetchone()
            self.assertEqual((row["phase"], int(row["quest_id"])), ("waiting", 0))
            open_titles = [r[0] for r in conn.execute("SELECT title FROM quests WHERE status = 'offered'")]
            self.assertEqual(len(open_titles), len(set(open_titles)))
            conn.commit()


# ---------------------------------------------------------------------------
# Row 182: outdoors, only the people dealt with and a few others are handed
# ---------------------------------------------------------------------------


class Row182StreetHand(unittest.TestCase):
    def setUp(self):
        S._base_game()

    def _state(self) -> dict:
        from app import census_play
        from app.db import connect

        with connect().closing() as conn:
            return census_play.load_state(conn)

    def test_the_opening_on_the_street_hands_at_most_two(self):
        from app import census_play

        S._set_clock(8 * 60)
        seen: dict = {}
        with S._census_on(), S._notes() as notes:
            S._opening(seen)
        handed = S._handed(seen)
        self.assertTrue(handed, "someone may call out")
        self.assertLessEqual(len(handed), census_play.STREET_HANDED_MAX)
        state = self._state()
        self.assertTrue(state.get("others"), "the rest are the counted others line")
        self.assertEqual(seen["context"].get("others_here") or state["others"], state["others"])
        counted = [n[2] for n in notes if n[:2] == ("census", "street_others_counted")]
        self.assertTrue(counted and counted[0]["handed"] <= census_play.STREET_HANDED_MAX, notes)
        start = [n[2] for n in notes if n[:2] == ("census", "census_start")]
        self.assertEqual(start[0]["seated"], len(handed))

    def test_the_counted_are_still_reached_by_an_address_or_by_name(self):
        from app import census_play
        from app.db import connect

        S._set_clock(8 * 60)
        with S._census_on():
            S._opening({})
            with connect().closing() as conn:
                spot = census_play.spot_of(conn)
                minute = census_play._minute(conn)
                state = census_play.load_state(conn)
                handed_ids = {int(k) for k in state["doing"]}
                in_view = census_play.people_at(conn, spot, minute)
                counted = [p for p in in_view
                           if int(p.get("npc_id") or 0) not in handed_ids and p.get("view") != "venue"
                           and not census_play.at_a_door(p.get("doing")) and str(p.get("age_band") or "") != "child"]
                self.assertTrue(counted, "someone in the street is only counted")
                # An address to "a passer-by" draws from everyone in view, the counted too.
                pool = census_play._pick_pool(conn, "street", spot, "I stop a passer-by.", minute)
                self.assertTrue({str(p["id"]) for p, _ in pool} & {str(p["id"]) for p in counted})
                picked = census_play.pick_addressed(conn, "I stop a passer-by and ask the way.", spot)
                self.assertTrue(picked and picked.get("entry"), picked)
                # Named in the player's line: handed in detail on that turn.
                named = counted[-1]
                census_play.seat_turn(conn, line=f"I wave to {named['name']} and walk over.")
                conn.commit()
                state = census_play.load_state(conn)
                npc_id = int(conn.execute("SELECT npc_id FROM cast WHERE id = ?", (str(named["id"]),)).fetchone()[0]
                             or 0)
                self.assertTrue(npc_id, "named: seated")
                self.assertIn(str(npc_id), state["doing"])

    def test_indoors_is_unchanged(self):
        from app import census_play

        self.assertEqual(census_play.SEAT_MAX, 8)
        self.assertEqual(census_play.STREET_HANDED_MAX, 2)


# ---------------------------------------------------------------------------
# Row 181: a 'free' ask still rolls, by the ask-weight design
# ---------------------------------------------------------------------------


class Row181FreeAsk(unittest.TestCase):
    def test_free_is_the_lowest_step_and_a_wary_person_raises_it(self):
        """T3: weight 'free', attitude 'wary' -> 'easy'. app/ask_weight.py defines 'free' as the trivial step of a
        roll that a hostile mood moves up one; it does not define it as no roll. Left for Stell (see the report)."""
        from app import ask_weight

        self.assertEqual(ask_weight.difficulty_for("free"), "trivial")
        self.assertEqual(ask_weight.difficulty_for("free", "wary"), "easy")
        self.assertEqual(ask_weight.parse_weight('{"refuse": "none", "why": "polite"}')[0], "free")


# ---------------------------------------------------------------------------
# Row 183: karma follows only the player's own act
# ---------------------------------------------------------------------------


class Row183EventKarma(unittest.TestCase):
    def setUp(self):
        _fresh_db("play1-karma")

    def _karma(self) -> int:
        return int(S._scalar("SELECT karma FROM player WHERE id = 1") or 0)

    def test_an_events_help_moves_the_area_not_karma(self):
        """T2, world event travel_traveler with no player line: 'UPDATE player SET karma = 3', reason
        'area:L3:helped_player_in_event'. Since Stell's answer of 2026-12-15 a traveller event is no help at all
        (tests/test_play1_answers.py), and a discovery is help only when someone had told the player of it
        (tests/test_play1_answers2.py); an event still counted as help (someone wary but not hostile taking part)
        keeps karma still."""
        from app import world

        with S._notes() as notes:
            rep = world._maybe_apply_event_help_reputation(kind="travel_hidden_base", payload={"wary_not_evil": True})
        self.assertIsNotNone(rep)
        self.assertEqual(rep["area"]["delta"], 3)
        self.assertEqual(self._karma(), 0)
        self.assertFalse(S._rows("SELECT * FROM karma_history"))
        self.assertTrue([n for n in notes if n[:2] == ("karma", "area_swing_not_player_act")], notes)

    def test_the_players_own_act_still_moves_karma(self):
        from app import world
        from app.db import connect

        with connect().closing() as conn:
            here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
            world.adjust_area_reputation(conn, location_id=here, delta=-3, reason="associated_with_disliked:B")
            conn.commit()
        self.assertEqual(self._karma(), -3)


if __name__ == "__main__":
    unittest.main()
