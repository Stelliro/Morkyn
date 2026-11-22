"""Map and movement, from the full staged 8B run of 2026-11-22 (build 700e7e6).

Recorded turns: playtest-runs/2026-11-22-full/stage_map, stage_skills, stage_factions, stage_magic.

The class: the world marker (with town_position) and the stored place (player.current_location_id)
are two records that drifted apart. The place the turn settles on is the one decision about where
the player is; the marker follows it, and the place row and town_position follow the marker.

1. The draft's WALK walked the marker when the player's own words gave no direction (map T10, T20;
   skills T20 with "east" only inside quoted speech; factions T15 a fight line).
2. A place change into a town left the marker outside it (map T13, T19; factions T17).
3. A walk out of town left the place in the town when the place was the opening's start place,
   filed under no town (factions T13, magic T13).
4. A rest line entered a building the prose only mentioned (skills T18: "MOVE: Stookworth [[L2]]"
   read as a near spelling of Stookworth Well).
5. The energy gate held for the map button only (map T13).
6. "Outside <town>" said nothing of how far out the player was (map T8).
7. A guild hall in another town was told as "around the middle of Guild hall" (factions T5).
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full2-map-"))
os.environ.update(isolated_data_env(str(_TMP)))
for _key, _name in (
    ("AI_RPG_IDEA_BANK", "idea_bank.json"),
    ("AI_RPG_LAUNCHER_PREFS", "launcher_prefs.json"),
    ("AI_RPG_SKILL_LIBRARY", "skill_library.json"),
):
    os.environ.setdefault(_key, str(_TMP / _name))
os.environ.setdefault("AI_RPG_PACK_DIR", str(_TMP / "packs"))
assert "STELLIROS_WORKSHOP" not in os.environ["AI_RPG_DB"]

from app import local_intel, prompts, tile_world, town_grid as tg, town_moves as tm, turn_ledger, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.player_resources import set_player_resources  # noqa: E402
from app.tile_world import _save_map_payload, generate_scaled_world, get_map  # noqa: E402

# The recorded player lines.
MAP_T10 = "I walk on along the forest track, watching the treeline for wolves or bandits."
MAP_T9 = "I keep walking east along the road."
MAP_T20 = ('I find @A and say, "I walked the east road this morning and it was rough going. '
           'Thank you for the directions earlier."')
SKILLS_T20 = ('I go to #{code}, find @A and say, "The east road was rough going. Thank you for teaching me '
              "this morning; I owe you a day's work.\"")
FACTIONS_T15 = ("A bandit steps out of the trees, blocks the road and demands the River Guild's toll. "
                "I draw my belt knife and slash at the bandit.")
MAP_T13 = "I turn and run west along the track, back toward {town}."
MAP_T19 = "I walk back east into {town} and go to #{code}."
MAGIC_T13 = "I sheathe the knife, back away from @E and walk on east along the road, looking over the country as I go."
SKILLS_T18 = "I sit down under a tree, rest for an hour and get my breath back."
SKILLS_T18_PROSE = (
    "You sit down beneath the tree, leaning back against its sturdy trunk. The afternoon sun filters through the "
    "leaves. The distant voices from {town} Well, just two minutes' walk west along the road, drift to your ears "
    "on the gentle breeze."
)
FACTIONS_T5 = '"Where is the nearest guild hall? I want to find the River Guild," I ask @A.'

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


class _TownWorld(unittest.TestCase):
    """The generated forest_march world; the player starts in the start city."""

    def setUp(self):
        self.chart = _fresh()
        self.city, self.cell = tg._locate(self.chart, *tm.player_cell(self.chart))
        self.cells = tg._city_cells(self.city)
        with connect().closing() as conn:
            self.settle = tm.settlement_row(conn, self.city, create=True)
            self.town_name = str(conn.execute("SELECT name FROM locations WHERE id = ?", (self.settle,)).fetchone()[0])
            self.settle_code = str(conn.execute("SELECT code FROM locations WHERE id = ?", (self.settle,)).fetchone()[0])
            conn.commit()

    # -- places -------------------------------------------------------------------------------------------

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
        """A walkable cell in no city, ``low``..``high`` cells (Chebyshev) from the city's nearest cell."""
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

    def _story_walk(self, line: str, movement: dict, *, map_walk: dict | None = None, kind: str = "player",
                    move_to: int | None = None):
        """world._apply_story_map_walk on the turn's connection, after the place (``move_to``) was settled."""
        with _notes() as ledger, connect().closing() as conn:
            if move_to is not None:
                conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (move_to,))
            report = world._apply_story_map_walk(conn, {"map_walk": map_walk}, line, kind, movement)
            conn.commit()
        return report, ledger


# ---------------------------------------------------------------------------------------------------------
# 1. The draft's WALK is not a decision of its own
# ---------------------------------------------------------------------------------------------------------


class TheDraftsWalkAloneMovesNothing(unittest.TestCase):
    CHART = {"width": 20, "height": 20, "player": {"x": 10, "y": 10}, "tiles": [], "visited": []}
    ROAD = {"id": 4, "code": "L4", "name": "Outside Stookworth", "parent_id": 0}

    def _plan(self, line, *, map_walk=None, status="unresolved", kind="player", travel=True):
        return tile_world.plan_story_walk(
            self.CHART, player_input=line, input_kind=kind, map_walk=map_walk,
            movement_report={"status": status, "from": "L4"}, origin=self.ROAD, dest=self.ROAD, travel=travel,
        )

    def test_map_t10_walk_on_with_no_direction_is_not_walked_back_west(self):
        plan = self._plan(MAP_T10, map_walk={"direction": "west", "steps": 4})
        self.assertEqual(plan["action"], "skip", plan)
        # "Walk on" with no walk on record (full3: it goes on the last heading when there is one).
        self.assertEqual(plan["reason"], "continue_no_heading")
        self.assertEqual(plan["unasked"], {"direction": "west", "steps": 4})

    def test_map_t20_a_direction_inside_quoted_speech_is_talk(self):
        plan = self._plan(MAP_T20)
        self.assertEqual(plan["action"], "skip", plan)

    def test_skills_t20_the_east_road_in_quotes_walks_nothing(self):
        plan = self._plan(SKILLS_T20.format(code="L1"), status="unresolved")
        self.assertEqual(plan["action"], "skip", plan)

    def test_factions_t15_a_fight_line_with_a_walk_op_is_not_walked(self):
        plan = self._plan(FACTIONS_T15, map_walk={"direction": "west", "steps": 4}, status="not_travel", travel=False)
        self.assertEqual(plan["action"], "skip", plan)
        self.assertEqual(plan["reason"], "map_walk_unasked")

    def test_a_walk_on_a_wait_turn_is_reported_not_walked(self):
        plan = self._plan("I wait.", map_walk={"direction": "east", "steps": 2}, status="not_travel", kind="wait")
        self.assertEqual(plan["reason"], "not_player")
        self.assertEqual(plan["unasked"], {"direction": "east", "steps": 2})

    def test_the_players_own_direction_still_walks_with_the_drafts_step_count(self):
        plan = self._plan(MAP_T9, map_walk={"direction": "east", "steps": 2})
        self.assertEqual((plan["action"], plan["direction"], plan["steps"]), ("steps", "east", 2))

    def test_the_players_direction_wins_over_the_drafts(self):
        plan = self._plan(MAP_T9, map_walk={"direction": "west", "steps": 2})
        self.assertEqual((plan["action"], plan["direction"], plan["steps"]), ("steps", "east", 4))

    def test_own_words_drops_both_kinds_of_quotes(self):
        self.assertNotIn("east", tile_world.own_words('I say, "the east road" and “north too”.'))
        self.assertNotIn("north", tile_world.own_words('I say, "the east road" and “north too”.'))


class TheEngineWalkHonoursTheOneDecision(_TownWorld):
    def test_map_t10_the_marker_stays_and_the_ledger_says_why(self):
        outside = self._outside_row()
        xy = self._outside_at(2, 3)
        self._stand(xy, outside)
        report, ledger = self._story_walk(MAP_T10, {"status": "unresolved", "from": self._code(outside)},
                                          map_walk={"direction": "west", "steps": 4})
        self.assertEqual(int(report.get("steps_taken") or 0), 0, report)
        self.assertEqual(_marker(), xy)
        self.assertIn("continue_no_heading", _decisions(ledger))

    def test_map_t20_a_talk_line_in_town_moves_nothing(self):
        start = self._row("Twin Banner Square", parent_id=self.settle)
        self._stand((int(self.cell["x"]), int(self.cell["y"])), start, position=True)
        before = _marker()
        report, _ = self._story_walk(MAP_T20, {"status": "unresolved", "from": self._code(start)})
        self.assertEqual(int(report.get("steps_taken") or 0), 0, report)
        self.assertEqual(_marker(), before)
        self.assertIsNotNone(_pos())


# ---------------------------------------------------------------------------------------------------------
# 2. A place change into a town brings the marker into it
# ---------------------------------------------------------------------------------------------------------


class APlaceInATownBringsTheMarkerIn(_TownWorld):
    def _assert_in_town(self):
        self.assertIn(_marker(), self.cells, "the marker is on one of the town's cells")
        pos = _pos()
        self.assertIsNotNone(pos, "town_position is set")
        self.assertEqual(str(pos["city_id"]), str(self.city["id"]))
        self.assertEqual((int(pos["cx"]), int(pos["cy"])), _marker())

    def test_map_t13_fled_back_to_the_town_from_eight_cells_out(self):
        # Since the full3 run (map T13): a walk toward the town that is not a
        # typed code is one turn's walk; it arrives only when the steps reach.
        outside = self._outside_row()
        xy = self._outside_at(5, 8)
        self._stand(xy, outside)
        report, _ = self._story_walk(MAP_T13.format(town=self.town_name),
                                     {"status": "model", "from": self._code(outside), "destination": self.town_name},
                                     map_walk={"direction": "west", "steps": 4}, move_to=self.settle)
        self.assertEqual(report.get("reason"), "toward_town", report)
        self.assertNotIn(_marker(), self.cells)
        self.assertEqual(int(_here()["id"]), outside)

    def test_map_t13_from_within_one_turns_walk_it_arrives(self):
        outside = self._outside_row()
        xy = self._outside_at(2, tile_world.STEP_BUDGET)
        self._stand(xy, outside)
        report, _ = self._story_walk(MAP_T13.format(town=self.town_name),
                                     {"status": "model", "from": self._code(outside), "destination": self.town_name},
                                     move_to=self.settle)
        self.assertEqual(report.get("reason"), "into_town", report)
        self._assert_in_town()
        self.assertEqual(int(_here()["id"]), self.settle)

    def test_map_t19_into_the_town_to_the_start_place_stops_in_the_town(self):
        outside = self._outside_row()
        start = self._row("Twin Banner Square", parent_id=self.settle)
        xy = self._outside_at(2, 3)
        self._stand(xy, outside)
        report, _ = self._story_walk(MAP_T19.format(town=self.town_name, code=self._code(start)),
                                     {"status": "repaired", "rule": "player_code", "from": self._code(outside),
                                      "destination": "Twin Banner Square"}, move_to=start)
        self.assertEqual(report.get("reason"), "into_town", report)
        self._assert_in_town()
        self.assertEqual(int(_here()["id"]), start, "the start place stays the place: it is in this town")

    def test_factions_t17_typed_start_place_from_outside(self):
        outside = self._outside_row()
        start = self._row("Thornwall Outpost", parent_id=self.settle)
        self._stand(self._outside_at(1, 2), outside)
        self._story_walk("I walk back west along the road and in through the gate of {} to #{}.".format(
            self.town_name, self._code(start)),
            {"status": "repaired", "rule": "player_code", "from": self._code(outside), "destination": "Thornwall Outpost"},
            move_to=start)
        self._assert_in_town()

    def test_far_beyond_three_turns_walk_nothing_jumps(self):
        outside = self._outside_row()
        xy = self._outside_at(world.TOWN_ARRIVE_REACH + 4, world.TOWN_ARRIVE_REACH + 30)
        self._stand(xy, outside)
        _, ledger = self._story_walk(f"I travel to {self.town_name}.",
                                     {"status": "model", "from": self._code(outside), "destination": self.town_name},
                                     move_to=self.settle)
        self.assertNotIn(_marker(), self.cells)
        self.assertIn("town_out_of_reach", _decisions(ledger))

    def test_the_opening_files_its_start_place_in_the_town_it_stands_in(self):
        start = self._row("Twin Banner Square")
        self._stand((int(self.cell["x"]), int(self.cell["y"])), start)
        with _notes() as ledger, connect().closing() as conn:
            town_turn = tm.plan_turn(conn, "I look around.")
            self.assertTrue(town_turn.get("placed"))
            tm.apply_town_turn(conn, town_turn, {"player": {}}, None, turn=1)
            conn.commit()
        self.assertEqual(int(_here()["parent_id"] or 0), self.settle)
        self.assertIn("start_place_filed_in_town", _decisions(ledger))

    def test_a_later_placement_does_not_refile_a_place(self):
        start = self._row("Reed Camp")
        self._stand((int(self.cell["x"]), int(self.cell["y"])), start)
        with _notes(), connect().closing() as conn:
            town_turn = tm.plan_turn(conn, "I look around.")
            tm.apply_town_turn(conn, town_turn, {"player": {}}, None, turn=9)
            conn.commit()
        self.assertEqual(int(_here()["parent_id"] or 0), 0)


# ---------------------------------------------------------------------------------------------------------
# 3. Out of town, the place follows the marker, whatever the start place was filed under
# ---------------------------------------------------------------------------------------------------------


class TheStartPlaceFollowsTheMarkerOut(_TownWorld):
    def test_factions_t13_a_leave_by_the_town_rules_from_an_unfiled_start_place(self):
        start = self._row("Thornwall Outpost")
        self._stand((int(self.cell["x"]), int(self.cell["y"])), start, position=True)
        with connect().closing() as conn:
            town_turn = tm.plan_turn(conn, "I leave town through the gate.")
        if not town_turn.get("plan") or town_turn["plan"].get("partial"):
            self.skipTest("the nearest gate is beyond one turn's walk in this city")
        result = {"player": {}}
        with _notes(), connect().closing() as conn:
            report = tm.apply_town_turn(conn, town_turn, result, None, turn=13)
            conn.commit()
        self.assertTrue(report.get("left"), report)
        self.assertEqual(result["player"].get("move_to_location_code"), report.get("outside"))
        self.assertTrue(report.get("outside"), "the place goes to Outside <town>, not the start place")

    def test_a_map_step_out_from_an_unfiled_start_place(self):
        start = self._row("Twin Banner Square")
        self._stand((int(self.cell["x"]), int(self.cell["y"])), start, position=True)
        came = _marker()
        xy = self._outside_at(1, 2)
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            chart["player"] = {"x": xy[0], "y": xy[1]}
            _save_map_payload(chart, conn=conn)
            report = tm.sync_after_world_move(conn, chart, came)
            conn.commit()
        self.assertEqual(report["status"], "left")
        self.assertEqual(_here()["name"], "Outside " + self.town_name)

    def test_magic_t13_a_story_walk_out_of_town_moves_the_place_out(self):
        start = self._row("Emberleaf Glade Path")
        edge = None
        for (cx, cy) in sorted(self.cells):
            for direction, (dx, dy) in (("east", (1, 0)), ("west", (-1, 0)), ("north", (0, -1)), ("south", (0, 1))):
                if (cx + dx, cy + dy) not in self.cells and tm.outside_walkable(self.chart, cx + dx, cy + dy):
                    edge = ((cx, cy), direction)
                    break
            if edge:
                break
        if edge is None:
            self.skipTest("no open edge")
        (cx, cy), direction = edge
        self._stand((cx, cy), start, position=True)
        line = MAGIC_T13.replace("east", direction)
        report, _ = self._story_walk(line, {"status": "unresolved", "from": self._code(start)})
        self.assertGreater(int(report.get("steps_taken") or 0), 0, report)
        if tg._locate(get_map(None), *_marker()) is None:
            self.assertIsNone(_pos())
            self.assertEqual(_here()["name"], "Outside " + self.town_name, "the place follows the marker out")

    def test_a_place_the_turn_settled_on_outside_stands(self):
        start = self._row("Emberleaf Glade Path")
        camp = self._row("Reed Camp")
        edge = None
        for (cx, cy) in sorted(self.cells):
            for direction, (dx, dy) in (("east", (1, 0)), ("west", (-1, 0)), ("north", (0, -1)), ("south", (0, 1))):
                if (cx + dx, cy + dy) not in self.cells and tm.outside_walkable(self.chart, cx + dx, cy + dy):
                    edge = ((cx, cy), direction)
                    break
            if edge:
                break
        if edge is None:
            self.skipTest("no open edge")
        (cx, cy), direction = edge
        self._stand((cx, cy), start, position=True)
        self._story_walk(f"I walk {direction} out of town to the reed camp.",
                         {"status": "model", "from": self._code(start), "destination": "Reed Camp"}, move_to=camp)
        self.assertEqual(int(_here()["id"]), camp)


# ---------------------------------------------------------------------------------------------------------
# 4. A place merely mentioned is not entered
# ---------------------------------------------------------------------------------------------------------


class ACodedMoveIsReadByItsCode(_TownWorld):
    def test_skills_t18_a_rest_line_with_move_town_code_stays_in_the_town(self):
        self._stand((int(self.cell["x"]), int(self.cell["y"])), self.settle, position=True)
        result = {
            "narration": SKILLS_T18_PROSE.format(town=self.town_name),
            "player": {"move_to_location": f"{self.town_name} [[{self.settle_code}]]"},
        }
        with _notes(), connect().closing() as conn:
            report = tm.resolve_town_movement(conn, result, SKILLS_T18, intent="rest",
                                              narration=result["narration"])
        self.assertIsNotNone(report)
        self.assertEqual(report.get("rule"), "town_stay", report)
        self.assertNotIn(report.get("status"), ("model", "repaired"), report)
        self.assertFalse((result.get("_town_turn") or {}).get("plan"), "no walk to a building")


# ---------------------------------------------------------------------------------------------------------
# 5. One energy gate for the map button and the typed walk
# ---------------------------------------------------------------------------------------------------------


class OneEnergyGate(_TownWorld):
    def _exhaust(self):
        with connect().closing() as conn:
            set_player_resources(conn, energy=0)
            conn.commit()

    def test_map_t13_at_zero_energy_the_typed_walk_does_not_go(self):
        outside = self._outside_row()
        xy = self._outside_at(2, 3)
        self._stand(xy, outside)
        self._exhaust()
        report, ledger = self._story_walk(MAP_T9, {"status": "unresolved", "from": self._code(outside)})
        self.assertEqual(report.get("status"), "exhausted", report)
        self.assertEqual(_marker(), xy)
        self.assertIn("story_walk_too_exhausted", _decisions(ledger))

    def test_and_the_place_the_walk_would_have_reached_is_not_reached(self):
        outside = self._outside_row()
        xy = self._outside_at(5, 8)
        self._stand(xy, outside)
        self._exhaust()
        report, ledger = self._story_walk(MAP_T13.format(town=self.town_name),
                                          {"status": "model", "from": self._code(outside),
                                           "destination": self.town_name}, move_to=self.settle)
        self.assertEqual(report.get("status"), "exhausted", report)
        self.assertEqual(_marker(), xy)
        self.assertEqual(int(_here()["id"]), outside, "the place stays with the marker")
        self.assertIn("place_change_undone", _decisions(ledger))

    def test_with_energy_the_same_walk_goes(self):
        outside = self._outside_row()
        self._stand(self._outside_at(2, 3), outside)
        report, _ = self._story_walk(MAP_T9, {"status": "unresolved", "from": self._code(outside)})
        self.assertNotEqual(report.get("status"), "exhausted", report)


# ---------------------------------------------------------------------------------------------------------
# 6. How far out "Outside <town>" is
# ---------------------------------------------------------------------------------------------------------


class HowFarOutsideTheTown(_TownWorld):
    def test_map_t8_two_steps_out_the_place_data_says_two_cells(self):
        outside = self._outside_row()
        xy = self._outside_at(2, 2)
        self._stand(xy, outside)
        state = world.get_state(include_hidden=False)
        away = (state.get("current_location") or {}).get("from_town")
        self.assertEqual(away["town"], self.town_name)
        self.assertEqual(away["cells"], 2)
        self.assertTrue(away["lies"])
        view = prompts._place_view(state)
        # Told as one plain sentence since the full3 run (prompts.town_bearing_line); the distance in words
        # since full6 map T12 (the count stays in from_town.cells).
        self.assertEqual(view["from_town"], f"{self.town_name} lies {away['lies']} of you, a short walk away.")

    def test_a_place_that_is_not_outside_a_town_carries_nothing(self):
        self._stand((int(self.cell["x"]), int(self.cell["y"])), self.settle, position=True)
        state = world.get_state(include_hidden=False)
        self.assertNotIn("from_town", state.get("current_location") or {})


# ---------------------------------------------------------------------------------------------------------
# 7. A guild hall in another town is named by that town
# ---------------------------------------------------------------------------------------------------------


def _two_towns(guild_home: bool) -> dict:
    home_notices = [{"kind": "guild", "label": "Guild hall", "x": 0, "y": 0, "fine_x": 5, "fine_y": 5}] if guild_home else []
    return {
        "scale": "world",
        "theme": "fantasy",
        "player": {"x": 0, "y": 0},
        "cities": [
            {"id": "C1", "name": "Stookworth", "cells": [{"x": 0, "y": 0, "side": 64, "notices": home_notices}]},
            {"id": "C2", "name": "Garrowmere", "cells": [{"x": -40, "y": 30, "side": 64, "notices": [
                {"kind": "guild", "label": "Guild hall", "x": -40, "y": 30, "fine_x": 3, "fine_y": 3}]}]},
        ],
    }


class AGuildHallElsewhereIsNamedByItsTown(unittest.TestCase):
    NPC = {"id": 1, "name": "Margery", "role": "trader", "trust": 0}

    def test_factions_t5_the_hall_in_another_town_is_said_to_be_there(self):
        hint = local_intel.resolve_direction(_two_towns(False), FACTIONS_T5, self.NPC, roll=0, check_success=True)
        self.assertTrue(hint["told"], hint)
        self.assertIn("Garrowmere", hint["wording"])
        self.assertIn("not in this town", hint["wording"])
        self.assertNotIn("middle of Guild hall", hint["wording"])
        self.assertEqual(hint.get("town"), "Garrowmere")

    def test_a_hall_in_this_town_is_still_told_in_this_town(self):
        hint = local_intel.resolve_direction(_two_towns(True), FACTIONS_T5, self.NPC, roll=0, check_success=True)
        self.assertTrue(hint["told"], hint)
        self.assertNotIn("Garrowmere", hint["wording"])
        self.assertNotIn("town", hint)
        self.assertEqual((hint["x"], hint["y"]), (0, 0))


if __name__ == "__main__":
    unittest.main()
