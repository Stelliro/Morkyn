"""Map and movement, from the fourth full staged 8B run of 2026-11-23.

Recorded turns: playtest-runs/2026-11-22-full4/stage_map_d, stage_factions_d, stage_skills_c, stage_magic_c,
stage_items_c (trace file number = turn + 1).

1. "A bandit steps out of the trees, blocks the road and reaches for my purse. I punch the bandit hard in
   the jaw." (map T10) passed the one unasked-move test: the bandit's step "out of" the trees read as the
   player leaving, so the draft's MOVE to the town stood and the marker walked four tiles toward it.
   Another person's acts are out of the line the test reads (act_clauses.others_acts_blanked).
   Factions T16: a new place with no heading ("I follow the side path into the trees") walked a turn
   toward the nearest town, back the way the player came; it now steps once on the last walk's heading.
2. "I keep walking west along the road" from outside the west gate (map T19): the paragraph's last
   sentence ran on into the next paragraph (". " only), whose "behind you" made "the edge of Stookworth
   [[L2]]'s gardens" an arrival sentence; the narration_code rule put the player back in the town.
3. A climb of a thing is no walk (skills T1 "climb onto the worn mile marker stone", magic T7 "climb the
   broken arch of the ruin outside the alehouse door"). In a town the draft's MOVE became a town walk plan
   with the MOVE fields cleared, so the unasked-move test never saw it; it now sees the town plan.
4. 'MOVE: MOVE to L2 "Hungry Fiddle Chandlery"' filed a place named "MOVE to L2 Hungry Fiddle Chandlery"
   and moved the player in on "I set the small pouch !I6 down on Tobin Hollis's counter and leave it
   there" (items T42): "leave it there" read as leaving.
5. Map T14 "I go to #L4": the town walk into the typed shop was planned only after the draft, so the
   draft's town block said nothing of it. It is now planned before the draft, and the block carries the
   arrival like any other town walk.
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full4-map-"))
os.environ.update(isolated_data_env(str(_TMP)))
for _key, _name in (
    ("AI_RPG_IDEA_BANK", "idea_bank.json"),
    ("AI_RPG_LAUNCHER_PREFS", "launcher_prefs.json"),
    ("AI_RPG_SKILL_LIBRARY", "skill_library.json"),
):
    os.environ.setdefault(_key, str(_TMP / _name))
os.environ.setdefault("AI_RPG_PACK_DIR", str(_TMP / "packs"))
assert "STELLIROS_WORKSHOP" not in os.environ["AI_RPG_DB"]

from app import act_clauses, tile_world, town_grid as tg, town_moves as tm, turn_ledger, world  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.tile_world import _save_map_payload, generate_scaled_world, get_map  # noqa: E402
from app.turn_dsl import parse_dsl_turn  # noqa: E402

# The recorded player lines.
MAP_T10 = "A bandit steps out of the trees, blocks the road and reaches for my purse. I punch the bandit hard in the jaw."
MAP_T10_PROSE = ("The sun is barely up. You stand outside Stookworth [[L2]], a sprawling walled town that marks the "
                 "end of the frontier road.\n\nSuddenly, a bandit steps out from the trees to your left, blocking your "
                 "way. You react quickly, punching the bandit hard in the jaw.")
MAP_T19 = "I keep walking west along the road."
MAP_T19_PROSE = (
    "You keep walking down the forest path, boots crunching on fallen leaves. The forest looms overhead, dappled "
    "light filtering through the green canopy. Ahead the road forks - to your left it leads into a dense patch of "
    "trees, while straight ahead it follows alongside a stone wall that marks the edge of Stookworth [[L2]]'s "
    "gardens and vineyards.\n\nAs you approach the fork, you hear footsteps on gravel behind you. Turning, you see "
    "a young woman hurrying towards you in an ostler's livery. \"Excuse me,\" she puffs as she draws closer, "
    "\"would you be interested in some work? We're looking for helpers at The Wheel's Rest up the road.\""
)
FACTIONS_T16 = ("I follow the side path into the trees to flush out whatever is lurking there, blade drawn, "
                "ready for a fight.")
SKILLS_T1 = ("I climb onto the worn mile marker stone and balance on top of it to look along the road for "
             "other travellers.")
MAGIC_T7 = ("I climb the broken arch of the ruin outside the alehouse door to get a look over the rooftops "
            "toward the coast road.")
ITEMS_T42 = "I set the small pouch !I6 down on Tobin Hollis's counter and leave it there."
ITEMS_T42_OPS = 'SCENE: action\nMOVE: MOVE to L2 "Hungry Fiddle Chandlery"'


def _ops(body: str) -> dict:
    return parse_dsl_turn("===NAR===\nYou leave the pouch on the counter.\n===OPS===\n" + body + "\n")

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


def _pos() -> dict | None:
    with connect().closing() as conn:
        return tm.get_position(conn)


class _World(unittest.TestCase):
    """The generated forest_march world; the player starts in the start city."""

    def setUp(self):
        self.chart = _fresh()
        self.city, self.cell = tg._locate(self.chart, *tm.player_cell(self.chart))
        self.cells = tg._city_cells(self.city)
        with connect().closing() as conn:
            self.settle = tm.settlement_row(conn, self.city, create=True)
            self.town_name = str(conn.execute("SELECT name FROM locations WHERE id = ?", (self.settle,)).fetchone()[0])
            self.town_code = str(conn.execute("SELECT code FROM locations WHERE id = ?", (self.settle,)).fetchone()[0])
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

    def _stand_outside(self) -> int:
        with connect().closing() as conn:
            code = tm.outside_code(conn, self.city)
            outside = int(conn.execute("SELECT id FROM locations WHERE code = ?", (code,)).fetchone()[0])
            chart = get_map(None, conn=conn)
            for (cx, cy) in sorted(self.cells):
                x, y = cx + 3, cy
                if tg._locate(chart, x, y) is None and tm.outside_walkable(chart, x, y):
                    chart["player"] = {"x": x, "y": y}
                    break
            _save_map_payload(chart, conn=conn)
            tm.clear_position(conn)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (outside,))
            conn.commit()
        return outside

    def _stand_in_town(self) -> int:
        start = self._row("Bone-White Chapel Porch", parent_id=self.settle)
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
# 1. Another person's act is not the player going
# ---------------------------------------------------------------------------------------------------------


class AnotherPersonsActIsNotThePlayersMove(_World):
    def test_map_t10_the_bandits_step_out_is_blanked(self):
        own = act_clauses.others_acts_blanked(MAP_T10)
        self.assertNotIn("steps out", own)
        self.assertNotIn("reaches for", own)
        self.assertIn("I punch the bandit hard in the jaw", own)
        self.assertEqual(len(own), len(MAP_T10), "offsets kept")

    def test_map_t10_the_line_does_not_ask_to_go(self):
        with connect().closing() as conn:
            self.assertFalse(world.line_asks_to_go(conn, MAP_T10))

    def test_map_t10_the_drafts_move_to_the_town_is_held(self):
        outside = self._stand_outside()
        result = {"player": {"move_to_location": self.town_name}, "map_walk": {"direction": "west", "steps": 4}}
        with _notes() as ledger, connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, {"status": "model", "from": self._code(outside),
                                                          "destination": self.town_name}, MAP_T10, MAP_T10_PROSE)
        self.assertEqual(out["status"], "dropped_unshown", out)
        self.assertIsNone(result["player"]["move_to_location"])
        self.assertIsNone(result["map_walk"])
        self.assertIn("move_held_unasked", _decisions(ledger))

    def test_the_movement_contract_reads_no_doorway_in_the_bandits_act(self):
        self.assertEqual(world.venue_move_intent(act_clauses.others_acts_blanked(MAP_T10)), "")

    def test_the_players_own_going_still_counts(self):
        with connect().closing() as conn:
            for line in ("A bandit steps out of the trees. I run back to the town gate.",
                         "He steps aside and I walk into the shop.",
                         "I set down the crates, the barrels and the sacks, then walk to the door.",
                         "The guard waves me on, and I walk through the gate into the town."):
                self.assertTrue(world.line_asks_to_go(conn, line), line)

    def test_a_list_after_a_comma_is_not_another_subject(self):
        line = "I set down the crates, the barrels and the sacks, then walk to the door."
        self.assertIn("walk to the door", act_clauses.others_acts_blanked(line))


class ANewPlaceWithNoHeadingStepsOnTheLastWay(unittest.TestCase):
    CHART = {"width": 20, "height": 20, "player": {"x": 10, "y": 10}, "tiles": [], "visited": []}
    ROAD = {"id": 4, "code": "L4", "name": "Outside Stookworth", "parent_id": 0}
    WOODS = {"id": 5, "code": "L5", "name": "Woods Edge", "parent_id": 0}

    def _plan(self, last: str):
        return tile_world.plan_story_walk(
            self.CHART, player_input=FACTIONS_T16,
            movement_report={"status": "model", "from": "L4", "destination": "woods edge"},
            origin=self.ROAD, dest=self.WOODS, travel=True, map_walk=None, last_heading=last,
        )

    def test_factions_t16_one_step_east_after_an_east_walk(self):
        plan = self._plan("east")
        self.assertEqual((plan["action"], plan["direction"], plan["steps"], plan["reason"]),
                         ("steps", "east", 1, "outdoor_last_heading"))

    def test_with_no_walk_on_record_the_old_fallback(self):
        self.assertEqual(self._plan("")["action"], "fallback")


# ---------------------------------------------------------------------------------------------------------
# 2. A code in a sentence that runs into the next paragraph is no arrival
# ---------------------------------------------------------------------------------------------------------


class TheArrivalSentenceEndsAtItsLineBreak(_World):
    def _resolve(self, line: str, prose: str) -> tuple[dict, dict]:
        result = {"player": {}, "narration": prose}
        with _notes(), connect().closing() as conn:
            report = world.resolve_movement(conn, result, line, intent="travel", narration=prose)
        return report, result

    def test_map_t19_walking_west_away_from_the_town_stays_outside(self):
        self._stand_outside()
        prose = MAP_T19_PROSE.replace("[[L2]]", f"[[{self.town_code}]]")
        report, result = self._resolve(MAP_T19, prose)
        self.assertNotEqual(report.get("rule"), "narration_code", report)
        self.assertNotEqual(str(result["player"].get("move_to_location_code") or ""), self.town_code)

    def test_an_arrival_in_its_own_sentence_still_moves(self):
        self._stand_outside()
        prose = (f"You walk on for an hour.\n\nAt last you reach the gates of {self.town_name} "
                 f"[[{self.town_code}]] and pass inside.")
        report, result = self._resolve(MAP_T19, prose)
        self.assertEqual(report.get("rule"), "narration_code", report)
        self.assertEqual(result["player"].get("move_to_location_code"), self.town_code)


# ---------------------------------------------------------------------------------------------------------
# 3. A climb of a thing is no walk
# ---------------------------------------------------------------------------------------------------------


class AClimbOfAThingIsNoWalk(_World):
    def test_skills_t1_and_magic_t7_do_not_ask_to_go(self):
        with connect().closing() as conn:
            for line in (SKILLS_T1, MAGIC_T7):
                self.assertFalse(world.line_asks_to_go(conn, line), line)
                self.assertFalse(world.travel_intent(line), line)

    def test_climbs_that_go_somewhere_still_go(self):
        for line in ("I climb into the loft.", "I climb over the wall into the yard.",
                     "I climb down to the shore.", "I climb the stairs.", "I climb the hill toward the shrine."):
            self.assertTrue(world.travel_intent(line), line)

    def test_magic_t7_in_town_plans_no_walk_to_the_alehouse(self):
        self._stand_in_town()
        with _notes(), connect().closing() as conn:
            town_turn = tm.plan_turn(conn, MAGIC_T7)
        self.assertIsNone((town_turn or {}).get("plan"))

    def test_skills_t1_the_drafts_town_walk_is_held(self):
        start = self._stand_in_town()
        result = {"player": {"move_to_location": None, "move_to_location_code": None}, "map_walk": None,
                  "_town_turn": {"plan": {"kind": "walk", "rule": "town_walk", "target": {"name": "Staggate Street"}}}}
        report = {"from": self._code(start), "status": "model", "rule": "town_walk", "destination": "Staggate Street"}
        with _notes() as ledger, connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, report, SKILLS_T1, "You climb up onto the old stone marker.")
        self.assertEqual(out["status"], "dropped_unshown", out)
        self.assertEqual(out["destination"], "Staggate Street")
        self.assertIsNone(result["_town_turn"]["plan"])
        self.assertIn("move_held_unasked", _decisions(ledger))

    def test_a_town_walk_the_line_asked_for_stands(self):
        start = self._stand_in_town()
        plan = {"kind": "walk", "rule": "town_walk", "target": {"name": "Staggate Street"}}
        result = {"player": {}, "_town_turn": {"plan": plan}}
        report = {"from": self._code(start), "status": "model", "rule": "town_walk", "destination": "Staggate Street"}
        with _notes(), connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, dict(report), "I walk down to Staggate Street.", "")
        self.assertEqual(out, report)
        self.assertIs(result["_town_turn"]["plan"], plan)


# ---------------------------------------------------------------------------------------------------------
# 4. Op text is no place name, and leaving a thing is not leaving
# ---------------------------------------------------------------------------------------------------------


class OpTextAndLeavingAThing(_World):
    def test_items_t42_the_move_value_loses_the_op_words(self):
        turn = _ops(ITEMS_T42_OPS)
        self.assertEqual(turn["player"].get("move_to_location"), "Hungry Fiddle Chandlery")
        self.assertIsNone(turn["player"].get("move_to_location_code"))

    def test_a_code_alone_stays_a_code(self):
        turn = _ops("MOVE: L2")
        self.assertEqual(turn["player"].get("move_to_location_code"), "L2")

    def test_op_text_is_no_place_name(self):
        self.assertFalse(world.is_plausible_place_name("MOVE to L2 Hungry Fiddle Chandlery"))
        self.assertTrue(world.is_plausible_place_name("Hungry Fiddle Chandlery"))

    def test_items_t42_leave_it_there_does_not_ask_to_go(self):
        with connect().closing() as conn:
            self.assertFalse(world.line_asks_to_go(conn, ITEMS_T42))
            for line in ("I leave the inn.", "I leave the shop and walk east."):
                self.assertTrue(world.line_asks_to_go(conn, line), line)
        self.assertFalse(world.travel_intent("I leave the coin on the counter for her."))

    def test_items_t42_the_move_is_held(self):
        market = self._row("Cinderford Market")
        with connect().closing() as conn:
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (market,))
            conn.commit()
        result = {"player": {"move_to_location": "Hungry Fiddle Chandlery"}, "map_walk": None}
        with _notes(), connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, {"status": "model", "from": self._code(market)}, ITEMS_T42,
                                           "You leave the small pouch on Tobin's counter and step back.")
        self.assertEqual(out["status"], "dropped_unshown", out)
        self.assertIsNone(result["player"]["move_to_location"])


# ---------------------------------------------------------------------------------------------------------
# 5. A typed shop code is planned before the draft
# ---------------------------------------------------------------------------------------------------------


class ATypedShopCodeIsPlannedBeforeTheDraft(_World):
    def setUp(self):
        super().setUp()
        with connect().closing() as conn:
            town = tg.get_cell(conn, self.chart, int(self.cell["x"]), int(self.cell["y"]), create=True)
            self.plot = next(p for p in town["plots"] if p.get("k") in ("shop", "service") and p.get("f")
                             and p.get("name"))
            self.shop = tm.realize_plot(conn, self.chart, str(self.plot["id"]))
            conn.commit()
        self._stand_in_town()

    def test_map_t14_the_town_block_carries_the_arrival(self):
        line = f"I go to #{self._code(self.shop)}."
        with _notes(), connect().closing() as conn:
            town_turn = tm.plan_turn(conn, line)
        plan = (town_turn or {}).get("plan") or {}
        self.assertEqual(str((plan.get("target") or {}).get("plot") or ""), str(self.plot["id"]), plan)
        arrived = ((town_turn or {}).get("contract") or {}).get("arrived")
        self.assertIsNotNone(arrived, town_turn.get("contract"))

    def test_a_plan_the_going_ask_did_not_confirm_is_dropped(self):
        line = f"I go to #{self._code(self.shop)}."
        with _notes() as ledger, connect().closing() as conn:
            town_turn = tm.plan_turn(conn, line)
            result = {"player": {}, "_town_turn": town_turn}
            tm.resolve_town_movement(conn, result, line, intent="travel", narration="You stand in the street.")
        self.assertIsNone(result["_town_turn"]["plan"])
        self.assertIn("typed_plan_unconfirmed", _decisions(ledger))

    def test_a_confirmed_plan_enters_the_shop(self):
        code = self._code(self.shop)
        line = f"I go to #{code}."
        with _notes(), connect().closing() as conn:
            town_turn = tm.plan_turn(conn, line)
            result = {"player": {}, "_town_turn": town_turn, "_place_by_typed_code": code}
            report = tm.resolve_town_movement(conn, result, line, intent="travel", narration="You walk to the shop.")
        self.assertEqual(report.get("code"), code, report)
        self.assertIsNotNone(result["_town_turn"]["plan"])

    def test_a_line_with_no_code_plans_nothing_new(self):
        with _notes(), connect().closing() as conn:
            town_turn = tm.plan_turn(conn, "I look around the street.")
        self.assertIsNone((town_turn or {}).get("plan"))


if __name__ == "__main__":
    unittest.main()
