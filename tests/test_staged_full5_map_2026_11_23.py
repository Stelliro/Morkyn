"""Map and movement, from the fifth full staged 8B run of 2026-11-23.

Recorded turns: playtest-runs/2026-11-23-full5 stage_map, stage_skills, stage_relationships, stage_factions
(trace file number = turn + 1).

1. "A ragged cutpurse steps out from the hedge ... I punch the cutpurse hard in the jaw." (skills T12) ran the
   travel rules: the doorway reader read the cutpurse's "steps out" as the player's exit, the draft's new place
   was filed (rule new_location) and the move rode past the unasked-move test, which only covered some rules.
   Every rule now goes through the test; only a typed place code passes by itself.
2. 'NPC_NEW: "NAME" Idony Lacey, "ROLE" spice seller' filed a place "NAME", and the talk line "May I ask your
   name?" (relationships T1) walked into it; "NAME Shop" later (T12). A template slot is no place name.
3. "I pay @B the price he asked for the waterskin and take the waterskin." (map T5): the draft's MOVE to the
   town became the town's exit plan, which the test did not see. It sees it now.
4. People met on the road stayed with the player after the player ran four and eight tiles on (map T9-T12):
   all open ground outside a town is one row. Each keeps the tile they were met on.
5. "I go to #L1." (map T15) from a shop to the town's own yard: the journal said "Walked west 1 tile" while
   the map stayed. A place filed under the town is in the town, so no story walk runs.
6. Factions T15's typed line was replaced by the weather shelter beat (the engine, play_turn's forced-event
   replace). A forced beat that is not immutable now rides inside a typed line.
7. The contract named the town with no distance, so a walk that stops short was narrated arriving (map T12).
   A town in walking range now has a bearing in the contract's place_bearings.
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from playtest_setup_presets import isolated_data_env  # noqa: E402

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full5-map-"))
os.environ.update(isolated_data_env(str(_TMP)))
for _key, _name in (
    ("AI_RPG_IDEA_BANK", "idea_bank.json"),
    ("AI_RPG_LAUNCHER_PREFS", "launcher_prefs.json"),
    ("AI_RPG_SKILL_LIBRARY", "skill_library.json"),
):
    os.environ.setdefault(_key, str(_TMP / _name))
os.environ.setdefault("AI_RPG_PACK_DIR", str(_TMP / "packs"))
assert "STELLIROS_WORKSHOP" not in os.environ["AI_RPG_DB"]

from app import tile_world, town_grid as tg, town_moves as tm, turn_ledger, whereabouts, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.tile_world import _save_map_payload, generate_scaled_world, get_map  # noqa: E402

# The recorded player lines.
SKILLS_T12 = ("A ragged cutpurse steps out from the hedge, blocks my way and grabs at my pack. "
              "I punch the cutpurse hard in the jaw.")
SKILLS_T12_PROSE = ("A ragged cutpurse bursts from the hedge and snatches at your pack. You drive your fist into "
                    "his jaw and he staggers back onto the main Stookworth roadway.")
REL_T1 = ('I step up to the spice stall and say to the woman, "Good morning. I am Maren, new to Cinderford. '
          'May I ask your name?"')
MAP_T5 = "I pay @B the price he asked for the waterskin and take the waterskin."
MAP_T5_PROSE = "You count out the coins and Gage hands you the waterskin across the counter."
MAP_T15 = "I go to #L1."
MAP_T12 = "I back away from @E, turn, and run west along the road, back toward Stookworth."

_BASE: Path | None = None
_COPIES = 0


def _base() -> Path:
    global _BASE
    if _BASE is None:
        os.environ["AI_RPG_DB"] = str(_TMP / "base.db")
        init_db()
        generate_scaled_world(preset_id="forest_march", seed=20261008, density_percent=60, notice_percent=40)
        _BASE = _TMP / "base.db"
    return _BASE


def _fresh() -> dict:
    global _COPIES
    base = _base()
    _COPIES += 1
    target = _TMP / f"world_{_COPIES}.db"
    shutil.copy(base, target)
    os.environ["AI_RPG_DB"] = str(target)
    tg.clear_caches()
    return get_map(None)


@contextlib.contextmanager
def _notes():
    ledger = turn_ledger.Ledger("test")
    token = turn_ledger._CURRENT.set(ledger)
    try:
        yield ledger
    finally:
        turn_ledger._CURRENT.reset(token)


def _decisions(ledger) -> list[str]:
    return [str(n.get("decision") or "") for n in ledger.notes]


class _World(unittest.TestCase):
    """The generated forest_march world; the player starts in the start city."""

    def setUp(self):
        self.chart = _fresh()
        self.city, self.cell = tg._locate(self.chart, *tm.player_cell(self.chart))
        self.cells = tg._city_cells(self.city)
        with connect().closing() as conn:
            self.settle = tm.settlement_row(conn, self.city, create=True)
            self.town_name = str(conn.execute("SELECT name FROM locations WHERE id = ?", (self.settle,)).fetchone()[0])
            conn.commit()

    def _row(self, name: str, **fields) -> int:
        with connect().closing() as conn:
            cur = conn.execute(
                "INSERT INTO locations (code, name, summary, visit_count) VALUES (?, ?, '', 1)",
                (world._next_code(conn, "locations", "L"), name),
            )
            row_id = int(cur.lastrowid)
            for key, value in fields.items():
                conn.execute(f"UPDATE locations SET {key} = ? WHERE id = ?", (value, row_id))
            conn.commit()
        return row_id

    def _code(self, row_id: int) -> str:
        with connect().closing() as conn:
            return str(conn.execute("SELECT code FROM locations WHERE id = ?", (row_id,)).fetchone()[0])

    def _stand_outside(self) -> tuple[int, tuple[int, int]]:
        with connect().closing() as conn:
            code = tm.outside_code(conn, self.city)
            outside = int(conn.execute("SELECT id FROM locations WHERE code = ?", (code,)).fetchone()[0])
            chart = get_map(None, conn=conn)
            spot = None
            for (cx, cy) in sorted(self.cells):
                x, y = cx + 3, cy
                if tg._locate(chart, x, y) is None and tm.outside_walkable(chart, x, y):
                    chart["player"] = {"x": x, "y": y}
                    spot = (x, y)
                    break
            _save_map_payload(chart, conn=conn)
            tm.clear_position(conn)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (outside,))
            conn.commit()
        return outside, spot

    def _stand_in_town(self, name: str = "Bone-White Chapel Porch") -> int:
        start = self._row(name, parent_id=self.settle)
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            chart["player"] = {"x": int(self.cell["x"]), "y": int(self.cell["y"])}
            _save_map_payload(chart, conn=conn)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (start,))
            conn.commit()
        with _notes(), connect().closing() as conn:
            town_turn = tm.plan_turn(conn, "I look around.")
            tm.apply_town_turn(conn, town_turn, {"player": {}}, None, turn=1)
            conn.commit()
        return start


# ---------------------------------------------------------------------------------------------------------
# 1. Every rule that changes the place passes the one test
# ---------------------------------------------------------------------------------------------------------


class APunchIsNoTravel(_World):
    def test_skills_t12_the_cutpurses_step_out_is_no_doorway(self):
        own = world._destination_text(SKILLS_T12)
        self.assertNotIn("steps out", own)
        self.assertIn("I punch the cutpurse", own)
        self.assertEqual(world.venue_move_intent(own), "")

    def test_skills_t12_the_line_does_not_ask_to_go(self):
        with connect().closing() as conn:
            self.assertFalse(world.line_asks_to_go(conn, SKILLS_T12))

    def test_skills_t12_a_new_place_the_draft_filed_is_held(self):
        outside, _ = self._stand_outside()
        result = {"player": {"move_to_location": "the main Stookworth roadway"},
                  "map_walk": {"direction": "east", "steps": 4}}
        report = {"status": "repaired", "rule": "new_location", "from": self._code(outside),
                  "destination": "the main Stookworth roadway"}
        with _notes() as ledger, connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, report, SKILLS_T12, SKILLS_T12_PROSE)
        self.assertEqual(out["status"], "dropped_unshown", out)
        self.assertEqual(out["dropped_rule"], "new_location")
        self.assertIsNone(result["player"]["move_to_location"])
        self.assertIsNone(result["map_walk"])
        self.assertIn("move_held_unasked", _decisions(ledger))

    def test_a_typed_place_code_still_goes(self):
        start = self._stand_in_town("Gage's Shop")
        yard = self._row("Outer Compound Yard", parent_id=self.settle)
        code = self._code(yard)
        result = {"player": {"move_to_location_code": code}}
        report = {"status": "repaired", "rule": "player_code", "from": self._code(start), "destination": code}
        with connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, report, f"I go to #{code}.", "You walk to the yard.")
        self.assertEqual(out["rule"], "player_code")
        self.assertEqual(result["player"]["move_to_location_code"], code)

    def test_a_walk_the_line_asks_for_still_goes(self):
        outside, _ = self._stand_outside()
        result = {"player": {"move_to_location": self.town_name}}
        report = {"status": "repaired", "rule": "narration_place", "from": self._code(outside),
                  "destination": self.town_name}
        # The recorded line names the town it runs back to; since full7 (2026-11-23) the destination must be
        # named in the line or reached in the kept story, so the line here names this world's town.
        line = MAP_T12.replace("Stookworth", self.town_name)
        with connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, report, line, "You run back toward the town.")
        self.assertEqual(out["rule"], "narration_place")
        self.assertEqual(result["player"]["move_to_location"], self.town_name)


# ---------------------------------------------------------------------------------------------------------
# 2. A template slot is no place name
# ---------------------------------------------------------------------------------------------------------


class ATemplateSlotIsNoPlace(unittest.TestCase):
    def test_relationships_t1_and_t12_slots_refused(self):
        for name in ("NAME", "NAME Shop", "[NAME]", "<place>", "{name}", "LOC", "TOWN"):
            self.assertFalse(world.is_plausible_place_name(name), name)

    def test_real_names_with_the_same_words_kept(self):
        for name in ("Gage's Shop", "Name's End", "The Old Mill", "Place of Bones", "The Shop",
                     "the main Stookworth roadway", "Town Square"):
            self.assertTrue(world.is_plausible_place_name(name), name)


# ---------------------------------------------------------------------------------------------------------
# 3. The way out of a shop is a move too
# ---------------------------------------------------------------------------------------------------------


class PayingIsNoLeaving(_World):
    def test_map_t5_the_drafts_exit_plan_is_held(self):
        shop = self._stand_in_town("Gage's Shop")
        result = {"player": {"move_to_location": None, "move_to_location_code": None}, "map_walk": None,
                  "_town_turn": {"plan": {"kind": "exit", "rule": "town_exit", "target": {"name": self.town_name}}}}
        report = {"status": "model", "rule": "town_exit", "from": self._code(shop), "destination": self.town_name}
        with _notes() as ledger, connect().closing() as conn:
            self.assertFalse(world.line_asks_to_go(conn, MAP_T5))
            out = world._hold_unasked_move(conn, result, report, MAP_T5, MAP_T5_PROSE)
        self.assertEqual(out["status"], "dropped_unshown", out)
        self.assertIsNone(result["_town_turn"]["plan"])
        self.assertIn("move_held_unasked", _decisions(ledger))

    def test_walking_out_of_the_shop_still_exits(self):
        shop = self._stand_in_town("Gage's Shop")
        result = {"player": {}, "_town_turn": {"plan": {"kind": "exit", "rule": "town_exit"}}}
        report = {"status": "model", "rule": "town_exit", "from": self._code(shop), "destination": self.town_name}
        with connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, report, "I walk out of the shop into the street.",
                                           "You step out into the street.")
        self.assertEqual(out["rule"], "town_exit")
        self.assertIsNotNone(result["_town_turn"]["plan"])


# ---------------------------------------------------------------------------------------------------------
# 4. People on open ground stay on their tile
# ---------------------------------------------------------------------------------------------------------


class PeopleStayOnTheTileTheyWereMetOn(_World):
    def _person(self, name: str, place: int) -> int:
        with connect().closing() as conn:
            cur = conn.execute(
                "INSERT INTO npcs (code, name, location_id) VALUES (?, ?, ?)",
                (world._next_code(conn, "npcs", ""), name, place),
            )
            conn.commit()
            return int(cur.lastrowid)

    def _at(self, npc_id: int) -> int:
        with connect().closing() as conn:
            return int(conn.execute("SELECT location_id FROM npcs WHERE id = ?", (npc_id,)).fetchone()[0])

    def _walk(self, origin: int, start, end, max_id: int) -> tuple[dict | None, list[str]]:
        with _notes() as ledger, connect().closing() as conn:
            out = whereabouts.leave_behind_on_open_ground(conn, {"from": list(start), "to": list(end)}, origin,
                                                          max_id)
            conn.commit()
        return out, _decisions(ledger)

    def test_map_t9_t12_a_run_of_four_tiles_leaves_the_bandit(self):
        road, (x, y) = self._stand_outside()
        bandit = self._person("Bandit 1", road)
        out, notes = self._walk(road, (x, y), (x + 4, y), bandit)
        self.assertNotIn(self._at(bandit), (0, road))
        with connect().closing() as conn:
            name = conn.execute("SELECT name FROM locations WHERE id = ?", (self._at(bandit),)).fetchone()[0]
        self.assertTrue(name.endswith(whereabouts.ALONG_SUFFIX), name)
        self.assertIn("Bandit 1", out["left"])
        self.assertIn("left_on_open_ground", notes)
        # Walking back finds them on their tile.
        out, notes = self._walk(road, (x + 4, y), (x + 1, y), bandit)
        self.assertEqual(self._at(bandit), road)
        self.assertIn("found_on_open_ground", notes)

    def test_one_step_keeps_them_in_the_scene(self):
        road, (x, y) = self._stand_outside()
        edmund = self._person("Edmund", road)
        self._walk(road, (x, y), (x + 1, y), edmund)
        self.assertEqual(self._at(edmund), road)

    def test_the_party_and_people_met_this_turn_come_along(self):
        road, (x, y) = self._stand_outside()
        friend = self._person("Brida", road)
        new = self._person("Stranger", road)
        with connect().closing() as conn:
            conn.execute("INSERT INTO party_members (npc_id) VALUES (?)", (friend,))
            conn.commit()
        self._walk(road, (x, y), (x + 5, y), friend)  # new is above max_id: met this turn
        self.assertEqual(self._at(friend), road)
        self.assertEqual(self._at(new), road)

    def test_a_town_row_is_not_open_ground(self):
        start = self._stand_in_town()
        clerk = self._person("Clerk", start)
        out, _ = self._walk(start, (1, 1), (9, 1), clerk)
        self.assertIsNone(out)
        self.assertEqual(self._at(clerk), start)

    def test_the_tiles_are_kept_for_a_rewind(self):
        self.assertIn("open_ground_tiles", world.SNAPSHOT_SETTING_KEYS)


# ---------------------------------------------------------------------------------------------------------
# 5. A place filed under the town is in the town: no story walk
# ---------------------------------------------------------------------------------------------------------


class APlaceUnderTheTownTakesNoStoryWalk(_World):
    def test_map_t15_the_yard_is_in_the_town(self):
        self._stand_in_town("Gage's Shop")
        yard = self._row("Outer Compound Yard", parent_id=self.settle)
        with connect().closing() as conn:
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (yard,))
            self.assertTrue(tm.story_walk_skips(conn, {"status": "repaired", "rule": "player_code"}, None))

    def test_outside_the_town_the_walk_runs(self):
        self._stand_outside()
        with connect().closing() as conn:
            self.assertFalse(tm.story_walk_skips(conn, {"status": "repaired", "rule": "player_code"}, None))


# ---------------------------------------------------------------------------------------------------------
# 6. A forced beat that is not immutable rides inside a typed line
# ---------------------------------------------------------------------------------------------------------


class AWeatherBeatDoesNotEatTheLine(unittest.TestCase):
    SHELTER = {"force": 1, "payload": {"immutable": False}}

    def test_factions_t15_the_typed_line_is_played(self):
        self.assertFalse(world.forced_event_replaces_turn(self.SHELTER, "player"))

    def test_continue_and_wait_still_get_the_beat(self):
        self.assertTrue(world.forced_event_replaces_turn(self.SHELTER, "continue"))
        self.assertTrue(world.forced_event_replaces_turn(self.SHELTER, "wait"))

    def test_a_quest_stage_or_unmarked_force_still_replaces(self):
        self.assertTrue(world.forced_event_replaces_turn({"force": 1, "payload": {"immutable": True}}, "player"))
        self.assertTrue(world.forced_event_replaces_turn({"force": 1, "payload": {"replace_turn": True}}, "player"))
        self.assertTrue(world.forced_event_replaces_turn({"force": 1, "payload": {}}, "player"))
        self.assertFalse(world.forced_event_replaces_turn({"force": 0, "payload": {}}, "player"))


# ---------------------------------------------------------------------------------------------------------
# 7. A town in walking range has a bearing
# ---------------------------------------------------------------------------------------------------------


class ATownInRangeHasABearing(_World):
    def test_map_t12_the_town_is_west_so_many_tiles(self):
        _, (x, y) = self._stand_outside()
        marks = tile_world.town_bearings(self.chart, x + 2, y)
        mark = marks.get(str(self.city["name"]).lower())
        self.assertIsNotNone(mark, marks)
        self.assertGreater(mark["distance"], 0)
        self.assertIn("west", mark["direction"])
        json.dumps(marks)

    def test_inside_the_town_its_own_name_is_left_out(self):
        marks = tile_world.town_bearings(self.chart, int(self.cell["x"]), int(self.cell["y"]))
        self.assertNotIn(str(self.city["name"]).lower(), marks)


if __name__ == "__main__":
    unittest.main()
