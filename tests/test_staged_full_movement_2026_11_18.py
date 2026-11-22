"""Movement and the town grid, from the staged full 8B run with the Clerk on (Hermes 3, 2026-11-18).

Findings: docs/showcase/hermes-staged-full-clerk-on-findings-2026-11-18.md (map, factions, magic,
skills and items stages). Three fault classes, each fixed where it is decided:

1. A typed code for a town plot goes into the plot (Stell, 2026-11-18: "go straight into the shop").
   map T16 "I sheathe the knife, leave the birds alone, and go to #L3." from the road outside landed in
   the town (venue_redirect) and the marker two tiles short; T17 "I follow the signpost into town and go
   into #L3." and T18 from the town's row were venue_unreachable: a plot is entered from its door tile
   and nothing walked the player there (town_moves.arrive_at_plot). magic T6 "I go to #L1 and ask @B"
   from the town's grid ended town_stay before the typed code was read (resolve_town_movement).
2. The marker and the location row drift apart (see the classes below).
3. A move the player did not ask for (see the classes below).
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-movement-"))
os.environ.update(isolated_data_env(str(_TMP)))
for _key, _name in (
    ("AI_RPG_IDEA_BANK", "idea_bank.json"),
    ("AI_RPG_LAUNCHER_PREFS", "launcher_prefs.json"),
    ("AI_RPG_SKILL_LIBRARY", "skill_library.json"),
):
    os.environ.setdefault(_key, str(_TMP / _name))
os.environ.setdefault("AI_RPG_PACK_DIR", str(_TMP / "packs"))
assert "STELLIROS_WORKSHOP" not in os.environ["AI_RPG_DB"]

from app import entity_kinds, town_grid as tg, town_moves as tm, turn_ledger, where_ended, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.tile_world import _save_map_payload, generate_scaled_world, get_map  # noqa: E402

MAP_T16_LINE = "I sheathe the knife, leave the birds alone, and go to #{code}."
MAP_T16_PROSE = (
    "You leave the songbird's nest undisturbed, sheathing your knife and stepping away. The path south leads "
    "through a stand of tall pines with needles that crunch underfoot. As you walk, the road winds gently towards "
    "{town} in the distance."
)
MAP_T17_LINE = "I follow the signpost into town and go into #{code}."
MAP_T17_PROSE = (
    "You follow the weathered wooden signpost that points north towards {town}, a bustling market town. The road "
    "has grown busier since morning's first light as four merchants prepare to set up their stalls."
)
MAGIC_T6_LINE = (
    'I go to #{code} and ask @B, "Do the gate wardens pay for work against those bandits? I will take the job '
    'if the coin is fair."'
)
MAGIC_T6_PROSE = (
    "You stride purposefully towards the imposing Mosswake Gate, a towering stone arch that blocks your path. "
    "Ahead on the cobbled road, an unnamed guard approaches you with a steely gaze."
)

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


def _turn(result: dict, line: str, *, going: str = "Yes", letter: str | None = None, confirm: str = "No.") -> dict:
    """play_turn's order: the reference asks, the where-ended ask, then apply_turn. Returns the movement report."""
    def kind_ask(system, user, *, trace=None, usage=None, phase="", max_tokens=0):
        return going

    prev_kind = entity_kinds.set_kind_ask(kind_ask)
    prev_where = where_ended.set_ask((lambda s, u: letter if s == "Answer with one letter." else confirm)
                                     if letter else None)
    try:
        entity_kinds.settle_place_reference(result, line)
        if letter:
            with connect().closing() as conn:
                where_ended.ask_where(conn, result, line, result["narration"])
        state = world.apply_turn(result, line)
    finally:
        entity_kinds.set_kind_ask(prev_kind)
        where_ended.set_ask(prev_where)
    return (state or {}).get("movement") or {}


def _here() -> dict:
    with connect().closing() as conn:
        row = conn.execute(
            "SELECT l.* FROM player p JOIN locations l ON l.id = p.current_location_id WHERE p.id = 1"
        ).fetchone()
        return dict(row) if row else {}


def _pos() -> dict | None:
    with connect().closing() as conn:
        return tm.get_position(conn)


def _city(chart: dict) -> tuple[dict, dict]:
    return tg._locate(chart, *tm.player_cell(chart))


class _TownWorld(unittest.TestCase):
    """The generated forest_march world; a named shop plot of the start city realized as a row."""

    def setUp(self):
        self.chart = _fresh()
        self.city, self.cell = _city(self.chart)
        with connect().closing() as conn:
            self.settle = tm.settlement_row(conn, self.city, create=True)
            town = tg.get_cell(conn, self.chart, int(self.cell["x"]), int(self.cell["y"]), create=True)
            self.plot = next(p for p in town["plots"] if p.get("k") in ("shop", "service") and p.get("f")
                             and p.get("name"))
            self.venue = tm.realize_plot(conn, self.chart, str(self.plot["id"]))
            conn.execute("UPDATE locations SET open_minute = -1, close_minute = -1 WHERE id = ?", (self.venue,))
            self.code = str(conn.execute("SELECT code FROM locations WHERE id = ?", (self.venue,)).fetchone()[0])
            self.town_name = str(conn.execute("SELECT name FROM locations WHERE id = ?", (self.settle,)).fetchone()[0])
            conn.commit()

    def _outside(self) -> tuple[int, int]:
        """A walkable world cell outside the city within one turn's walk of it."""
        cells = tg._city_cells(self.city)
        for (cx, cy) in sorted(cells):
            for dx, dy in ((0, 1), (0, -1), (1, 0), (-1, 0), (0, 2), (0, -2), (2, 0), (-2, 0)):
                x, y = cx + dx, cy + dy
                if (x, y) not in cells and tg._locate(self.chart, x, y) is None and tm.outside_walkable(self.chart, x, y):
                    return x, y
        self.skipTest("no walkable cell beside the city")

    def _stand_outside(self, name: str = "road south of the town") -> int:
        x, y = self._outside()
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            chart["player"] = {"x": x, "y": y}
            _save_map_payload(chart, conn=conn)
            tm.clear_position(conn)
            cur = conn.execute(
                "INSERT INTO locations (code, name, summary, visit_count) VALUES (?, ?, '', 1)",
                (world._next_code(conn, "locations", "L"), name),
            )
            here = int(cur.lastrowid)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (here,))
            conn.commit()
        return here

    def _stand_in_town(self, *, position: bool) -> None:
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            chart["player"] = {"x": int(self.cell["x"]), "y": int(self.cell["y"])}
            _save_map_payload(chart, conn=conn)
            if position:
                tm.enter_town(conn, chart, None)
            else:
                tm.clear_position(conn)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (self.settle,))
            conn.commit()


class ATypedPlotCodeGoesIn(_TownWorld):
    def test_map_t16_from_the_road_outside_the_walk_ends_inside_the_plot(self):
        self._stand_outside()
        line = MAP_T16_LINE.format(code=self.code)
        result = {"narration": MAP_T16_PROSE.format(town=self.town_name), "player": {"move_to_location": self.town_name}}
        with _notes():
            report = _turn(result, line)
        self.assertEqual(int(_here()["id"]), self.venue, report)
        pos = _pos()
        self.assertIsNotNone(pos)
        self.assertEqual(pos["inside"], str(self.plot["id"]))
        self.assertEqual(tm.player_cell(get_map(None)), (int(self.cell["x"]), int(self.cell["y"])),
                         "the marker is on the plot's cell")
        self.assertEqual([pos["fx"], pos["fy"]], [int(v) for v in self.plot["f"]])

    def test_map_t16_a_closed_plot_leaves_the_player_at_its_door_in_town(self):
        self._stand_outside()
        with connect().closing() as conn:
            conn.execute("UPDATE locations SET open_minute = 600, close_minute = 660 WHERE id = ?", (self.venue,))
            world._pacing_set(conn, "world_minute", 100)
            conn.commit()
        result = {"narration": MAP_T16_PROSE.format(town=self.town_name), "player": {}}
        with _notes():
            report = _turn(result, MAP_T16_LINE.format(code=self.code))
        self.assertEqual(int(_here()["id"]), self.settle, report)
        pos = _pos()
        self.assertEqual(pos["plot"], str(self.plot["id"]))
        self.assertEqual(pos["inside"], "")
        self.assertEqual(report.get("refused"), "venue_closed", report)

    def test_map_t17_from_the_towns_row_with_no_position_goes_in(self):
        self._stand_in_town(position=False)
        result = {"narration": MAP_T17_PROSE.format(town=self.town_name), "player": {}}
        with _notes():
            report = _turn(result, MAP_T17_LINE.format(code=self.code), letter="A) still in", confirm="Yes")
        self.assertEqual(int(_here()["id"]), self.venue, report)
        self.assertEqual((_pos() or {}).get("inside"), str(self.plot["id"]))

    def test_map_t17_on_the_towns_grid_the_typed_code_walks_to_the_plot_and_goes_in(self):
        self._stand_in_town(position=True)
        result = {"narration": MAP_T17_PROSE.format(town=self.town_name), "player": {}}
        with _notes():
            report = _turn(result, MAP_T17_LINE.format(code=self.code), letter="A) still in", confirm="Yes")
        self.assertEqual(int(_here()["id"]), self.venue, report)
        self.assertEqual((_pos() or {}).get("inside"), str(self.plot["id"]))

    def test_far_away_the_journey_still_ends_in_the_town(self):
        # Beyond one turn's walk nothing jumps to the door: the gate's redirect stands.
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            cells = tg._city_cells(self.city)
            far = None
            for d in range(12, 40):
                x, y = int(self.cell["x"]) + d, int(self.cell["y"])
                if (x, y) not in cells and tg._locate(chart, x, y) is None and tm.outside_walkable(chart, x, y):
                    far = (x, y)
                    break
            if far is None:
                self.skipTest("no far cell")
            chart["player"] = {"x": far[0], "y": far[1]}
            _save_map_payload(chart, conn=conn)
            tm.clear_position(conn)
            conn.commit()
            self.assertIsNone(tm.arrive_at_plot(conn, str(self.plot["id"])))
        self.assertIsNone(_pos())


class ATypedCodeOutsideTheGridLeavesTheTown(_TownWorld):
    def test_magic_t6_go_to_a_place_outside_the_town_from_its_grid(self):
        with connect().closing() as conn:
            cur = conn.execute(
                "INSERT INTO locations (code, name, summary, visit_count) VALUES (?, 'Wardens Waystone', '', 1)",
                (world._next_code(conn, "locations", "L"),),
            )
            gate_id = int(cur.lastrowid)
            gate_code = str(conn.execute("SELECT code FROM locations WHERE id = ?", (gate_id,)).fetchone()[0])
            conn.commit()
        self._stand_in_town(position=True)
        result = {"narration": MAGIC_T6_PROSE, "player": {}}
        with _notes() as ledger:
            report = _turn(result, MAGIC_T6_LINE.format(code=gate_code), letter="B) outside", confirm="Yes, you are")
        self.assertEqual(int(_here()["id"]), gate_id, report)
        self.assertEqual(report.get("rule"), "player_code", report)
        self.assertFalse([n for n in ledger.notes if n.get("decision") == "travel_unresolved"])


# ---------------------------------------------------------------------------
# 2. The marker and the location row drift apart
# ---------------------------------------------------------------------------

MAP_T12_LINE = "I leave the lodging house and walk out of {town} by the south gate, then head south along the road."


class TheLocationFollowsTheMarkerOut(_TownWorld):
    def _outside_row(self) -> dict | None:
        with connect().closing() as conn:
            row = conn.execute("SELECT * FROM locations WHERE name = ?", ("Outside " + self.town_name,)).fetchone()
            return dict(row) if row else None

    def test_map_cmd_a_map_step_out_of_town_moves_the_location_outside(self):
        # map cmd_02 / cmd_03: the marker left the city by the map, town_position was cleared and the save
        # stayed in the town's row.
        self._stand_in_town(position=True)
        start = (int(self.cell["x"]), int(self.cell["y"]))
        x, y = self._outside()
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            chart["player"] = {"x": x, "y": y}
            _save_map_payload(chart, conn=conn)
            report = tm.sync_after_world_move(conn, chart, start)
            conn.commit()
        self.assertEqual(report["status"], "left")
        self.assertIsNone(_pos())
        self.assertEqual(_here()["name"], "Outside " + self.town_name)
        self.assertEqual(int(_here()["parent_id"] or 0), 0, "outside the town is not a part of it")

    def test_the_story_walks_own_sync_still_leaves_the_location_to_the_turn(self):
        self._stand_in_town(position=True)
        start = (int(self.cell["x"]), int(self.cell["y"]))
        x, y = self._outside()
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            chart["player"] = {"x": x, "y": y}
            _save_map_payload(chart, conn=conn)
            tm.sync_after_world_move(conn, chart, start, move_location=False)
            conn.commit()
        self.assertEqual(int(_here()["id"]), self.settle)

    def test_map_t12_out_of_the_town_by_its_name_is_a_leave(self):
        # Recorded: town_walk to the nearest (east) gate, the save kept in the town, while the where-ended
        # check confirmed "outside".
        self._stand_in_town(position=True)
        with connect().closing() as conn:
            plan = tm.plan_turn(conn, MAP_T12_LINE.format(town=self.city["name"]))["plan"]
        self.assertEqual(plan["rule"], "town_leave", plan.get("rule"))
        self.assertEqual(str(plan["target"].get("edge") or "S"), "S")

    def test_a_typed_leave_ends_outside_the_town_not_in_its_row(self):
        self._stand_in_town(position=True)
        with connect().closing() as conn:
            town_turn = tm.plan_turn(conn, "I leave town through the gate.")
        if not town_turn.get("plan") or town_turn["plan"].get("partial"):
            self.skipTest("the nearest gate is beyond one turn's walk in this city")
        result = {"narration": "You pass under the arch and out onto the open road.", "player": {},
                  "_town_turn": town_turn}
        with _notes():
            report = _turn(result, "I leave town through the gate.")
        self.assertTrue((report.get("town") or {}).get("left"), report)
        self.assertIsNone(_pos())
        self.assertEqual(_here()["name"], "Outside " + self.town_name)
        self.assertIsNone(tg._locate(get_map(None), *tm.player_cell(get_map(None))))


# ---------------------------------------------------------------------------
# 3. A move the player did not ask for
# ---------------------------------------------------------------------------

MAP_T1_LINE = (
    "I walk up to the gate warden on duty, greet them, and ask which road leads out of town and what lies along it."
)
FACTIONS_T1_LINE = (
    'I walk up to the gate warden on duty under the arch and say, "Morning. I hear the wardens and the merchants '
    'guild are fighting over tolls. Who is in the right?"'
)
MAGIC_T4_LINE = "I crouch by the gate road and use Tracking to read the wheel ruts and bootprints for signs of the bandits."
FACTIONS_T2_PROSE = (
    "You stand on Hare Lane, the cobbled road leading south out of Seal Court. Nicol [[A]], the rag picker, works "
    'nearby at a pile of rags and bones. "Where is the merchants guild hall? I want to hear their side of the toll '
    'quarrel," you ask him. He shrugs and turns back to his sorting, leaving you to make your way towards the '
    "center of town."
)
ITEMS_T7_LINE = "I pick up the bread."
ITEMS_T7_PROSE = (
    "You are walking through the creaking gates of Mosswake, the sun barely up. The guard on duty here is Captain "
    "Agnes, a stern woman with a sword at her side and a wary eye for travelers.\n\nAs you enter, your boot strikes "
    "something - an old loaf of bread half-buried in the dirt. You stoop to pick it up: hard-crusted rye that "
    "crumbles slightly as you grasp it."
)
MAP_T8_PROSE = (
    "The city is quiet at this early hour, the air crisp and cool as you breathe in deeply.\n\nTurning onto Mill, "
    "you find yourself facing Wulfric's knife shop. The glass panes glint in the pale light of dawn, reflecting the "
    "world around it. You push open the heavy door and step inside.\n\nThe shop is dimly lit by flickering "
    "torchlight, casting long shadows across the floor. Shelves line the walls, filled with rows upon rows of "
    "knives in all shapes and sizes."
)


class AQuestionOrATalkLineIsNoMove(_TownWorld):
    def _plan(self, line: str) -> dict | None:
        with connect().closing() as conn:
            return (tm.plan_turn(conn, line) or {}).get("plan")

    def test_map_t1_asking_which_road_leads_out_of_town_is_no_leave(self):
        self._stand_in_town(position=True)
        plan = self._plan(MAP_T1_LINE)
        self.assertNotIn((plan or {}).get("rule"), ("town_leave", "town_walk"), plan)

    def test_factions_t1_walking_up_to_the_gate_warden_is_no_walk_to_the_gate(self):
        self._stand_in_town(position=True)
        plan = self._plan(FACTIONS_T1_LINE)
        self.assertFalse(plan and (plan.get("target") or {}).get("gate"), plan)

    def test_magic_t4_crouching_by_the_gate_road_is_no_walk(self):
        self._stand_in_town(position=True)
        self.assertIsNone(self._plan(MAGIC_T4_LINE))

    def test_a_walk_to_the_gate_still_walks(self):
        self._stand_in_town(position=True)
        plan = self._plan("I head to the north gate.")
        self.assertIsNotNone(plan)
        self.assertTrue((plan.get("target") or {}).get("gate"), plan)

    def test_a_gate_followed_by_a_function_word_is_still_the_gate(self):
        for line in ("I walk out the east gate and onto the road.", "I go through the gate, then south."):
            self.assertTrue(tm._leave_asked(tm._player_words(line)), line)
        for line in ("I walk to the gate warden.", "I sit by the gate road."):
            self.assertFalse(tm._TO_GATE_RE.search(tm._player_words(line)), line)

    def test_a_reported_question_keeps_the_players_own_move(self):
        words = tm._player_words("I ask where the inn is, then head there.")
        self.assertNotIn("inn is", words)
        self.assertTrue(world.travel_intent(words))
        self.assertFalse(tm._leave_asked(tm._player_words(MAP_T1_LINE)))


class ProseThatLeavesItToThePlayer(unittest.TestCase):
    def test_factions_t2_leaving_you_to_make_your_way_is_no_departure(self):
        self.assertFalse(world._player_departs(FACTIONS_T2_PROSE))

    def test_a_walk_the_prose_shows_is_still_one(self):
        self.assertTrue(world._player_departs("You make your way towards the center of town."))
        self.assertTrue(world._player_departs("He waves you on, and you walk to the guild hall."))


class APlaceholderIsNoPlace(unittest.TestCase):
    def test_items_t7_move_none_present_is_no_move(self):
        turn = __import__("app.turn_dsl", fromlist=["parse_dsl_turn"]).parse_dsl_turn(
            "===NAR===\n" + ITEMS_T7_PROSE + "\n===OPS===\nMOVE: None present\n", ITEMS_T7_LINE
        )
        player = turn.get("player") or {}
        self.assertFalse(player.get("move_to_location"), player)
        self.assertFalse(player.get("move_to_location_code"), player)


class AShopIsNotTheInnAtHand(unittest.TestCase):
    def _plan(self, k: str, vk: str) -> dict:
        return {"kind": "walk", "enter": False, "blocked": False, "partial": False, "reached": True, "open": True,
                "target": {"plot": "C1.0.0.1", "k": k, "vk": vk}}

    def test_map_t8_a_knife_shop_shown_at_an_inns_door_does_not_enter_the_inn(self):
        self.assertFalse(tm._prose_goes_in_at_the_door(None, self._plan("service", "inn"), MAP_T8_PROSE))

    def test_the_same_prose_at_a_shops_door_goes_in(self):
        self.assertTrue(tm._prose_goes_in_at_the_door(None, self._plan("shop", "weaponsmith"), MAP_T8_PROSE))


def _plain_world() -> dict[str, int]:
    """A save with no town grid in play: L1 Mosswake Gate (the player), L2 Stookworth."""
    os.environ["AI_RPG_DB"] = str(_TMP / f"plain_{id(object())}.db")
    init_db()
    world.start_playthrough({"player_name": "Ashen Courier", "start_location": "Mosswake Gate",
                             "special_ability_origin": "none"})
    with connect().closing() as conn:
        gate = int(conn.execute("SELECT id FROM locations WHERE name = 'Mosswake Gate'").fetchone()[0])
        conn.execute("UPDATE locations SET code = 'L1' WHERE id = ?", (gate,))
        conn.execute("DELETE FROM locations WHERE id != ?", (gate,))
        cur = conn.execute("INSERT INTO locations (code, name, summary, visit_count) VALUES ('L2', 'Stookworth', '', 1)")
        conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (gate,))
        tm.clear_position(conn)
        conn.commit()
    return {"gate": gate, "town": int(cur.lastrowid)}


class AConfirmedStillHereHoldsTheDraftsMove(unittest.TestCase):
    def test_items_t7_picking_up_bread_with_still_here_confirmed_moves_nobody(self):
        ids = _plain_world()
        result = {"narration": ITEMS_T7_PROSE, "player": {"move_to_location_code": "L2"}}
        with _notes() as ledger:
            report = _turn(result, ITEMS_T7_LINE, letter="A) still in", confirm="Yes, you are")
        self.assertEqual(int(_here()["id"]), ids["gate"], report)
        # Held by the one unasked-move test since the full3 run, before the where-ended check needs to.
        self.assertTrue([n for n in ledger.notes if n.get("decision") in {"move_held_where_ended_confirmed",
                                                                         "move_held_unasked"}])

    def test_a_line_that_asks_to_go_keeps_the_drafts_move(self):
        ids = _plain_world()
        result = {"narration": "You walk the road north and reach Stookworth by noon.",
                  "player": {"move_to_location_code": "L2"}}
        with _notes():
            report = _turn(result, "I walk north to Stookworth.", letter="A) still in", confirm="Yes, you are")
        self.assertEqual(int(_here()["id"]), ids["town"], report)


if __name__ == "__main__":
    unittest.main()
