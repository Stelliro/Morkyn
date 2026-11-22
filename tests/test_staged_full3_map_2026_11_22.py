"""Map and movement, from the third full staged 8B run of 2026-11-22.

Recorded turns: playtest-runs/2026-11-22-full3/stage_map_c, stage_skills_b, stage_magic_b, stage_items_b.

1. A place change the player's own line did not ask for went through other paths: the draft's MOVE
   (skills T12 "I stop on the road and study the ground for tracks"), a building the prose walked into
   (items T11 "I eat the small loaf", T32 "I take the horseshoe nail"), a look read as a walk (magic T7
   "to get a look over the rooftops toward the guild house"). One test (world.line_asks_to_go) now
   decides every one of them (world._hold_unasked_move); the looking clause is out of every movement
   reader (tile_world.strip_sight_lines). The junk name "The Plough at Outside" came from the venue
   name draw taking "Outside" as the place's word.
2. "Walk on" went nowhere or the draft's way: it now goes the way the last walk went (map T10/T11).
3. "Run west toward Stookworth" from seven cells out stood the player inside the town (map T13).
4. "#L1" from inside a shop left town_position on the shop's plot, inside it (map T16/T17/T20).
5. One "Outside <town>" row served both sides: out by the west road, Bandit 1 and Rolf, left on the
   east road, were still there (map T18).
6. 'LOC_NEW: "name: Gage's Shop kind: general store"' filed a second shop; "LOC_NEW: not given" and
   "SKILL: not given" filed a place "Not" and a skill 'not' (map T3, T15).
7. The narrator was given {"town": ..., "cells": 3, "lies": "west"} and wrote the walls "to the east".
"""
from __future__ import annotations

import contextlib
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full3-map-"))
os.environ.update(isolated_data_env(str(_TMP)))
for _key, _name in (
    ("AI_RPG_IDEA_BANK", "idea_bank.json"),
    ("AI_RPG_LAUNCHER_PREFS", "launcher_prefs.json"),
    ("AI_RPG_SKILL_LIBRARY", "skill_library.json"),
):
    os.environ.setdefault(_key, str(_TMP / _name))
os.environ.setdefault("AI_RPG_PACK_DIR", str(_TMP / "packs"))
assert "STELLIROS_WORKSHOP" not in os.environ["AI_RPG_DB"]

from app import example_pools, prompts, tile_world, town_grid as tg, town_moves as tm, turn_ledger, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.tile_world import _save_map_payload, generate_scaled_world, get_map  # noqa: E402
from app.turn_dsl import parse_dsl_turn  # noqa: E402

# The recorded player lines.
SKILLS_T12 = "I stop on the road and study the ground for tracks, to learn what has passed this way."
ITEMS_T11 = "I eat the small loaf !I5."
ITEMS_T32 = "I take the horseshoe nail Warin Pollard @C hands me and put it in my pack."
ITEMS_T32_PROSE = ("Warin grunts. He holds out a single nail. \"Here's the best I've got. A horseshoe nail.\"\n\n"
                   "You take the horseshoe nail from him and tuck it into your pack.")
MAGIC_T7 = ("I climb the stone wall of the old well-house at the edge of the square to get a look over the "
            "rooftops toward the guild house with the banners.")
MAP_T9 = "I keep walking east along the road."
MAP_T10 = "I walk on along the forest track, watching the treeline for wolves or bandits."
MAP_T13 = "I back away from @C, turn, and run west along the track, back toward {town}."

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


def _here() -> dict:
    with connect().closing() as conn:
        row = conn.execute(
            "SELECT l.* FROM player p JOIN locations l ON l.id = p.current_location_id WHERE p.id = 1"
        ).fetchone()
        return dict(row) if row else {}


def _pos() -> dict | None:
    with connect().closing() as conn:
        return tm.get_position(conn)


def _marker() -> tuple[int, int]:
    return tm.player_cell(get_map(None))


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

    def _outside_at(self, low: int, high: int) -> tuple[int, int]:
        for d in range(low, high + 1):
            for (cx, cy) in sorted(self.cells):
                for dx, dy in ((d, 0), (-d, 0), (0, d), (0, -d)):
                    x, y = cx + dx, cy + dy
                    near = min(max(abs(x - a), abs(y - b)) for (a, b) in self.cells)
                    if near == d and tg._locate(self.chart, x, y) is None and tm.outside_walkable(self.chart, x, y):
                        return x, y
        self.skipTest("no walkable cell at that distance from the city")

    def _stand(self, xy: tuple[int, int], location_id: int, *, position: bool = False) -> None:
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            chart["player"] = {"x": int(xy[0]), "y": int(xy[1])}
            _save_map_payload(chart, conn=conn)
            if position:
                tm.enter_town(conn, chart, None, move_location=False)
            else:
                tm.clear_position(conn)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (location_id,))
            conn.commit()

    def _outside_row(self) -> int:
        with connect().closing() as conn:
            code = tm.outside_code(conn, self.city)
            row_id = int(conn.execute("SELECT id FROM locations WHERE code = ?", (code,)).fetchone()[0])
            conn.commit()
        return row_id

    def _story_walk(self, line: str, movement: dict, *, map_walk: dict | None = None, move_to: int | None = None):
        with _notes() as ledger, connect().closing() as conn:
            if move_to is not None:
                conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (move_to,))
            report = world._apply_story_map_walk(conn, {"map_walk": map_walk}, line, "player", movement)
            conn.commit()
        return report, ledger


# ---------------------------------------------------------------------------------------------------------
# 1. One test for every move the line did not ask for
# ---------------------------------------------------------------------------------------------------------


class AMoveTheLineDidNotAskForIsOffered(_World):
    def setUp(self):
        super().setUp()
        self.market = self._row("Cinderford Market")
        self.bakery = self._row("Elias Lacey's Bakery", parent_id=self.market, kind="bakery")
        with connect().closing() as conn:
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (self.market,))
            conn.commit()

    def _hold(self, line: str, report: dict, *, narration: str = "You stand at the counter.", dest: str = ""):
        result = {"player": {"move_to_location": dest or "Elias Lacey's Bakery"}, "map_walk": {"direction": "west"}}
        with _notes() as ledger, connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, dict(report), line, narration)
        return out, result, ledger

    def test_items_t11_eating_a_loaf_is_not_a_walk_into_the_bakery(self):
        out, result, ledger = self._hold(ITEMS_T11, {"status": "repaired", "rule": "venue_shown", "from": "L1"})
        self.assertEqual(out["status"], "dropped_unshown", out)
        self.assertEqual(out["held_offer"], "Elias Lacey's Bakery")
        self.assertIsNone(result["player"]["move_to_location"])
        self.assertIsNone(result["map_walk"])
        self.assertIn("move_held_unasked", _decisions(ledger))

    def test_items_t32_taking_a_nail_is_not_a_walk_into_the_smithy(self):
        self._row("Warin Pollard's Smithy", parent_id=self.market, kind="smithy")
        out, _, _ = self._hold(ITEMS_T32, {"status": "repaired", "rule": "venue_shown", "from": "L1"},
                               narration=ITEMS_T32_PROSE, dest="Warin Pollard's Smithy")
        self.assertEqual(out["status"], "dropped_unshown", out)

    def test_skills_t12_studying_tracks_does_not_take_the_drafts_move(self):
        out, result, _ = self._hold(SKILLS_T12, {"status": "model", "from": "L1"}, dest=self.town_name)
        self.assertEqual(out["status"], "dropped_unshown", out)
        self.assertEqual(out["dropped_rule"], "model")
        self.assertIsNone(result["map_walk"], "the draft's WALK goes with its MOVE")

    def test_a_line_that_goes_in_still_goes_in(self):
        report = {"status": "repaired", "rule": "venue_shown", "from": "L1"}
        out, result, _ = self._hold("I walk into the bakery and buy a loaf.", report)
        self.assertEqual(out, report)
        self.assertEqual(result["player"]["move_to_location"], "Elias Lacey's Bakery")

    def test_lines_that_ask_to_go_by_their_own_words(self):
        with connect().closing() as conn:
            for line in ("I walk down to the drying racks by the quay to look for the cousin.",
                         "Rolf, come with me. I want to find whoever is burning those herbs.",
                         'i say to @A "want to come with me?"'):
                self.assertTrue(world.line_asks_to_go(conn, line), line)
            for line in (ITEMS_T11, ITEMS_T32, SKILLS_T12, "I walk over to Warin and ask for a nail."):
                self.assertFalse(world.line_asks_to_go(conn, line), line)

    def test_a_move_by_force_stands(self):
        report = {"status": "repaired", "rule": "venue_shown", "from": "L1"}
        out, _, _ = self._hold(ITEMS_T11, report, narration="The baker grabs your arm and drags you into the bakery.")
        self.assertEqual(out, report)

    def test_a_town_entry_read_from_the_prose_loses_its_walk_too(self):
        result = {"player": {"move_to_location": "Elias Lacey's Bakery"}, "_town_turn": {"plan": {"kind": "enter"}}}
        with _notes(), connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, {"status": "repaired", "rule": "town_shown"}, ITEMS_T11,
                                           "You step inside the bakery.")
        self.assertEqual(out["status"], "dropped_unshown")
        self.assertIsNone(result["_town_turn"]["plan"])

    def test_a_typed_code_is_not_this_gate(self):
        report = {"status": "repaired", "rule": "player_code", "from": "L1"}
        out, _, _ = self._hold(ITEMS_T11, report)
        self.assertEqual(out, report)


class ALookIsNotAWalk(_World):
    def test_magic_t7_the_look_toward_the_guild_house_is_out_of_the_movement_words(self):
        self.assertNotIn("guild house", tile_world.strip_sight_lines(MAGIC_T7))
        self.assertFalse(world._goes_to_a_place_word(MAGIC_T7))
        self.assertNotIn("guild", world._travel_scoring_text(MAGIC_T7))

    def test_magic_t7_in_town_the_line_plans_no_walk_to_the_hall(self):
        start = self._row("Twin Banner Square", parent_id=self.settle)
        self._stand((int(self.cell["x"]), int(self.cell["y"])), start, position=True)
        with _notes(), connect().closing() as conn:
            town_turn = tm.plan_turn(conn, MAGIC_T7)
        plan = (town_turn or {}).get("plan") or {}
        self.assertNotIn("guild", str((plan.get("target") or {}).get("name") or "").lower(), plan)

    def test_a_walk_to_the_guild_house_is_still_one(self):
        self.assertTrue(world._goes_to_a_place_word("I walk to the guild house with the banners."))

    def test_a_search_for_a_place_keeps_its_words(self):
        self.assertIn("inn", tile_world.strip_sight_lines("I look for the inn and walk to it."))

    def test_a_gaze_north_is_no_heading(self):
        self.assertEqual(tile_world.direction_in_text(tile_world.own_words("I gaze north over the hills.")), "")


class TheOutsideRowGivesNoJunkVenueNames(unittest.TestCase):
    def test_skills_t12_the_venue_name_takes_the_towns_word(self):
        self.assertEqual(example_pools._venue_place_word("Outside Stookworth"), "Stookworth")


# ---------------------------------------------------------------------------------------------------------
# 2. "Walk on" goes on the way the last walk went
# ---------------------------------------------------------------------------------------------------------


class WalkOnKeepsTheHeading(unittest.TestCase):
    CHART = {"width": 20, "height": 20, "player": {"x": 10, "y": 10}, "tiles": [], "visited": []}
    ROAD = {"id": 4, "code": "L4", "name": "Outside Stookworth", "parent_id": 0}

    def _plan(self, line, *, last="", map_walk=None):
        return tile_world.plan_story_walk(
            self.CHART, player_input=line, movement_report={"status": "unresolved", "from": "L4"},
            origin=self.ROAD, dest=self.ROAD, travel=True, map_walk=map_walk, last_heading=last,
        )

    def test_map_t10_walk_on_goes_east_after_an_east_walk(self):
        plan = self._plan(MAP_T10, last="east", map_walk={"direction": "west", "steps": 4})
        self.assertEqual((plan["action"], plan["direction"], plan["steps"], plan["reason"]),
                         ("steps", "east", tile_world.STEP_BUDGET, "continue_heading"))

    def test_with_no_walk_on_record_nothing_moves(self):
        plan = self._plan(MAP_T10)
        self.assertEqual((plan["action"], plan["reason"]), ("skip", "continue_no_heading"))

    def test_the_continuing_words(self):
        for line in ("I keep going.", "I press on along the road.", "I carry on.", "I continue along the track."):
            self.assertTrue(tile_world.continues_on(line), line)
        for line in ("I continue the conversation with @A.", "I carry on talking.", "I keep walking east."):
            self.assertFalse(tile_world.continues_on(line), line)


class WalkOnInTheEngine(_World):
    def test_map_t9_then_t10_the_second_walk_goes_on_east(self):
        outside = self._outside_row()
        xy = self._outside_at(2, 3)
        self._stand(xy, outside)
        first, _ = self._story_walk(MAP_T9, {"status": "unresolved", "from": self._code(outside)})
        if int(first.get("steps_taken") or 0) == 0:
            self.skipTest("the road east is blocked here")
        after_first = _marker()
        with connect().closing() as conn:
            self.assertEqual(world._settings(conn).get(world.LAST_WALK_HEADING_KEY), "east")
        second, _ = self._story_walk(MAP_T10, {"status": "unresolved", "from": self._code(outside)},
                                     map_walk={"direction": "west", "steps": 4})
        self.assertEqual(second.get("reason"), "continue_heading", second)
        if int(second.get("steps_taken") or 0):
            self.assertGreater(_marker()[0], after_first[0], "it went on east, not back west")


# ---------------------------------------------------------------------------------------------------------
# 3. A walk toward a town is one turn's walk unless the code was typed
# ---------------------------------------------------------------------------------------------------------


class AWalkTowardTheTownIsOneTurnsWalk(_World):
    def test_map_t13_seven_cells_out_walks_four_toward_the_town(self):
        outside = self._outside_row()
        xy = self._outside_at(7, 9)
        self._stand(xy, outside)
        report, ledger = self._story_walk(MAP_T13.format(town=self.town_name),
                                          {"status": "repaired", "rule": "player_input", "from": self._code(outside),
                                           "destination": self.town_name}, move_to=self.settle)
        self.assertEqual(report.get("reason"), "toward_town", report)
        self.assertLessEqual(int(report.get("steps_taken") or 0), tile_world.STEP_BUDGET)
        self.assertNotIn(_marker(), self.cells)
        self.assertIsNone(_pos())
        self.assertEqual(int(_here()["id"]), outside, "the place is still outside the town")
        self.assertIn("walk_toward_town", _decisions(ledger))

    def test_a_typed_code_from_as_far_goes_straight_in(self):
        outside = self._outside_row()
        start = self._row("Twin Banner Square", parent_id=self.settle)
        self._stand(self._outside_at(7, 9), outside)
        report, _ = self._story_walk(f"I go to #{self._code(start)}.",
                                     {"status": "repaired", "rule": "player_code", "from": self._code(outside),
                                      "destination": "Twin Banner Square"}, move_to=start)
        self.assertEqual(report.get("reason"), "into_town", report)
        self.assertIn(_marker(), self.cells)


# ---------------------------------------------------------------------------------------------------------
# 4. town_position follows the place inside a town
# ---------------------------------------------------------------------------------------------------------


class ThePositionFollowsThePlace(_World):
    def setUp(self):
        super().setUp()
        with connect().closing() as conn:
            town = tg.get_cell(conn, self.chart, int(self.cell["x"]), int(self.cell["y"]), create=True)
            self.plot = next(p for p in town["plots"] if p.get("k") in ("shop", "service") and p.get("f")
                             and p.get("name"))
            self.shop = tm.realize_plot(conn, self.chart, str(self.plot["id"]))
            conn.commit()
        self.start = self._row("Bone-White Chapel Porch")
        self._stand((int(self.cell["x"]), int(self.cell["y"])), self.start)
        with _notes(), connect().closing() as conn:
            town_turn = tm.plan_turn(conn, "I look around.")
            tm.apply_town_turn(conn, town_turn, {"player": {}}, None, turn=1)
            conn.commit()
        self.spot = dict(_pos() or {})

    def _inside_the_shop(self):
        with connect().closing() as conn:
            tm.arrive_at_plot(conn, str(self.plot["id"]))
            tm.mark_inside(conn, str(self.plot["id"]))
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (self.shop,))
            conn.commit()
        self.assertEqual(str((_pos() or {}).get("inside") or ""), str(self.plot["id"]))

    def _follow(self, place_id: int):
        with _notes() as ledger, connect().closing() as conn:
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (place_id,))
            report = tm.follow_place(conn, turn=17)
            conn.commit()
        return report, ledger

    def test_the_opening_records_where_the_start_place_is(self):
        self.assertEqual(int(_here()["parent_id"] or 0), self.settle)
        with connect().closing() as conn:
            spot = tm._start_spot(conn)
        self.assertEqual(int(spot["place_id"]), self.start)

    def test_map_t16_code_to_the_start_place_leaves_the_shop(self):
        self._inside_the_shop()
        report, ledger = self._follow(self.start)
        self.assertIsNotNone(report)
        pos = _pos()
        self.assertEqual(str(pos.get("inside") or ""), "")
        self.assertEqual(str(pos.get("plot") or ""), str(self.spot.get("plot") or ""))
        self.assertEqual((int(pos["cx"]), int(pos["cy"])), _marker())
        self.assertIn("position_follows_place", _decisions(ledger))

    def test_a_place_with_a_plot_stands_the_player_inside_it(self):
        report, _ = self._follow(self.shop)
        pos = _pos()
        self.assertEqual(str(pos.get("plot") or ""), str(self.plot["id"]), report)
        self.assertEqual(str(pos.get("inside") or ""), str(self.plot["id"]))

    def test_the_town_itself_is_inside_nothing(self):
        self._inside_the_shop()
        self._follow(self.settle)
        self.assertEqual(str((_pos() or {}).get("inside") or ""), "")

    def test_a_room_of_the_shop_keeps_the_shop(self):
        self._inside_the_shop()
        back = self._row("Back Room", parent_id=self.shop)
        report, _ = self._follow(back)
        self.assertIsNone(report)
        self.assertEqual(str((_pos() or {}).get("inside") or ""), str(self.plot["id"]))


# ---------------------------------------------------------------------------------------------------------
# 5. The people outside a town belong to the side they were left on
# ---------------------------------------------------------------------------------------------------------


class ThePeopleOutsideBelongToTheirSide(_World):
    def _person(self, name: str, location_id: int) -> int:
        with connect().closing() as conn:
            cur = conn.execute("INSERT INTO npcs (code, location_id, name, role) VALUES (?, ?, ?, ?)",
                               (world._next_code(conn, "npcs", ""), location_id, name, "bandit"))
            conn.commit()
            return int(cur.lastrowid)

    def _where(self, npc_id: int) -> str:
        with connect().closing() as conn:
            return str(conn.execute(
                "SELECT l.name FROM npcs n JOIN locations l ON l.id = n.location_id WHERE n.id = ?", (npc_id,)
            ).fetchone()[0])

    def _out(self, side: str) -> str:
        with _notes() as ledger, connect().closing() as conn:
            code = tm.outside_code(conn, self.city, side)
            conn.commit()
        self.ledger = ledger
        return code

    def test_map_t18_out_by_the_west_road_the_east_roads_people_are_not_there(self):
        code = self._out("east")
        with connect().closing() as conn:
            main = int(conn.execute("SELECT id FROM locations WHERE code = ?", (code,)).fetchone()[0])
        bandit = self._person("Bandit 1", main)
        self.assertEqual(self._out("west"), code, "still one Outside row")
        self.assertEqual(self._where(bandit), f"Outside {self.town_name}, east side")
        self.assertIn("outside_side_changed", _decisions(self.ledger))
        # Back out by the east road: they are there again.
        self._out("east")
        self.assertEqual(self._where(bandit), f"Outside {self.town_name}")

    def test_the_same_side_moves_nobody(self):
        code = self._out("east")
        with connect().closing() as conn:
            main = int(conn.execute("SELECT id FROM locations WHERE code = ?", (code,)).fetchone()[0])
        bandit = self._person("Bandit 1", main)
        self._out("east")
        self.assertEqual(self._where(bandit), f"Outside {self.town_name}")

    def test_a_side_row_still_says_how_far_the_town_is(self):
        self._stand(self._outside_at(2, 2), self._outside_row())
        with connect().closing() as conn:
            away = tm.outside_distance(conn, {"name": f"Outside {self.town_name}, east side"})
        self.assertIsNotNone(away)
        self.assertEqual(away["town"], self.town_name)


# ---------------------------------------------------------------------------------------------------------
# 6. Junk places and skills from the op lines
# ---------------------------------------------------------------------------------------------------------


def _ops(body: str) -> dict:
    return parse_dsl_turn("===NAR===\nYou stand there.\n===OPS===\n" + body + "\n")


class NoJunkPlacesOrSkills(unittest.TestCase):
    def test_map_t3_a_kind_label_ends_the_name(self):
        turn = _ops('LOC_NEW: "name: Gage\'s Shop kind: general store"')
        self.assertEqual([p["name"] for p in turn.get("locations") or []], ["Gage's Shop"])

    def test_map_t15_not_given_is_no_place_no_skill_no_move(self):
        turn = _ops("LOC_NEW: not given\nSKILL: not given\nMOVE: not given\nEVENT: not given")
        self.assertFalse(turn.get("locations"))
        self.assertFalse(turn.get("skill_updates"))
        self.assertFalse(turn.get("events"))
        self.assertFalse((turn.get("player") or {}).get("move_to_location"))

    def test_an_absence_with_an_aside_on_a_move(self):
        self.assertFalse((_ops("MOVE: not given - still here").get("player") or {}).get("move_to_location"))

    def test_names_and_text_that_open_on_no_are_kept(self):
        self.assertEqual([p["name"] for p in _ops('LOC_NEW: "No Man\'s Land" "a strip of mud"').get("locations")],
                         ["No Man's Land"])
        self.assertTrue(_ops("JOURNAL: Not much happened, the road was quiet.").get("journal"))

    def test_a_bare_denial_is_no_place_name(self):
        self.assertFalse(world.is_plausible_place_name("Not"))


# ---------------------------------------------------------------------------------------------------------
# 7. The way to the town, told plainly
# ---------------------------------------------------------------------------------------------------------


class TheWayToTheTownIsOneSentence(unittest.TestCase):
    def test_skills_the_town_west_of_the_player(self):
        # The distance in words since full6 (map T12 read "9 cells" aloud).
        self.assertEqual(prompts.town_bearing_line({"town": "Stookworth", "cells": 3, "lies": "west"}),
                         "Stookworth lies west of you, a short walk away.")
        self.assertEqual(prompts.town_bearing_line({"town": "Stookworth", "cells": 1, "lies": "southeast"}),
                         "Stookworth lies southeast of you, close by.")

    def test_the_place_view_carries_the_sentence(self):
        view = prompts._place_view({"current_location": {"name": "Outside Stookworth", "code": "L6",
                                                         "from_town": {"town": "Stookworth", "cells": 3, "lies": "west"}}})
        self.assertEqual(view["from_town"], "Stookworth lies west of you, a short walk away.")


if __name__ == "__main__":
    unittest.main()
