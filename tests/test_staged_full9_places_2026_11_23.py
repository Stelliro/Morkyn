"""Places and moves, from the ninth full staged 8B run of 2026-11-23.

Recorded turns: playtest-runs/2026-11-23-full9 stage_map_z13, stage_skills_k14,
stage_persist_q17 and the settings setup (trace file number = turn + 1). The town of the test world
stands in for Stookworth.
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full9-places-"))
os.environ.update(isolated_data_env(str(_TMP)))
for _key, _name in (
    ("AI_RPG_IDEA_BANK", "idea_bank.json"),
    ("AI_RPG_LAUNCHER_PREFS", "launcher_prefs.json"),
    ("AI_RPG_SKILL_LIBRARY", "skill_library.json"),
):
    os.environ.setdefault(_key, str(_TMP / _name))
os.environ.setdefault("AI_RPG_PACK_DIR", str(_TMP / "packs"))
assert "STELLIROS_WORKSHOP" not in os.environ["AI_RPG_DB"]

from app import quest_parser, turn_dsl, turn_ledger, whereabouts, world  # noqa: E402
from app import town_grid as tg, town_moves as tm  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.tile_world import _save_map_payload, generate_scaled_world, get_map, heading_name  # noqa: E402

# map T12 (trace 13): the line and the recorded draft.
MAP_T12 = "I walk west along the road until I reach the east gate of Stookworth and go in through the gate."
MAP_T12_RAW = (
    "===NAR===\nYou walk west along the road until you reach the gates of Stookworth. The city wall stretches away "
    "to either side, topped with crenellations and a few guard towers. You pass through the heavy iron-studded doors "
    "and into the streets of Stookworth.\n\nThe air is thick with noise from the market district ahead: shouts of "
    "vendors peddling their wares, the clop of hooves on cobblestones as carts rumble by. The stench of fish and "
    "manure mingles underfoot. \n\nYou make your way down a narrow side street, seeking an inn to rest at for the "
    "night.\n\nA sign creaks in the breeze - \"The Lame Mermaid!\" you note with interest. It looks like it could be "
    "a good place to find a room for the evening.\n\nAs you approach the inn's front door, a plump woman steps out "
    "onto the stoop. She spots you and waves.\n\n\"Ahoy there!\" she calls. \"You look like a weary traveler! Come "
    "on in and have some cheese and ale before you decide where to lay your head.\" \n\nThe innkeeper is Dorcas "
    "Draper. The Lame Mermaid Provisions is her family's establishment.\n\nShe ushers you inside out of the cool "
    "breeze.\n\n===OPS===\nWALK west\nMOVE \"The Lame Mermaid\"\nNPC_NEW Dorcas Draper, plump, innkeeper, at "
    "\"The Lame Mermaid\" \nFOCUS location\nSUMMARY You arrive in Stookworth and seek lodging at The Lame Mermaid Inn."
)

# skills T18 (trace 19): the story enters the cabin and leaves it again.
SKILLS_T18 = ("I slip down from the oak and sneak through the undergrowth, keeping low and silent so that nobody on "
              "the road notices me.")
SKILLS_T18_NARR = (
    "You round a bend in the trail and spot what looks like an abandoned cabin ahead. Perhaps it will provide some "
    "shelter for the midday sun. Cautiously, you approach the structure, keeping to the trees. Your hand rests on "
    "your sword hilt as you prepare yourself for whatever dangers may lie within.\n\nThe cabin appears to be old and "
    "in disrepair. It's clear that it hasn't been lived in for quite some time. You slip inside, scanning for any "
    "threats. Finding none, you decide to rest here for a few minutes to catch your bearings.\n\nYou sit on the rough "
    "wooden floor, taking deep calming breathing as you recover some of your energy from this long stretch of travel. "
    "The bandit watches from the shadows but does not approach closer. After a short respite, you rise and continue "
    "on your way, heading east out of this abandoned place.\n\nThe path leads through a forested area before emerging "
    "onto a rocky outcropping with a view over the surrounding countryside. You pause here to take in the vista."
)

# map T6 (trace 7): a woman glimpsed in a yard the walk passes.
MAP_T6_NARR = (
    "You step out of Gage's Shop and onto Hare Lane, which is quiet at this early hour.\n\nYou pass a small yard where "
    "a dog barks at you and bounds over to sniff at your boots before wandering back to its owner, a woman in a "
    "simple dress who glances up from some household task but says nothing as you pass by. \n\nThe road slopes gently "
    "uphill as you leave the town behind."
)

# skills T15 (trace 16).
SKILLS_T15_SENTENCE = "The Mermaid at Stookworth is well-known in these parts as the best inn and tavern around."

# persist T1 (trace 2): the job check's place for the step.
PERSIST_T1_PLACE = "market; Gilchrist's Lodge"

# Settings setup 2: the start place chosen in setup.
SETUP_START = "Widow's Walk Roof Edge"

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
    def setUp(self):
        self.chart = _fresh()
        self.city, self.cell = tg._locate(self.chart, *tm.player_cell(self.chart))
        self.cells = tg._city_cells(self.city)
        with connect().closing() as conn:
            self.settle = tm.settlement_row(conn, self.city, create=True)
            self.town_name = str(conn.execute("SELECT name FROM locations WHERE id = ?", (self.settle,)).fetchone()[0])
            code = tm.outside_code(conn, self.city)
            self.outside = int(conn.execute("SELECT id FROM locations WHERE code = ?", (code,)).fetchone()[0])
            self.outside_code = code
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

    def _place_names(self) -> list[str]:
        with connect().closing() as conn:
            return [str(r[0]) for r in conn.execute("SELECT name FROM locations")]

    def _here(self) -> int:
        with connect().closing() as conn:
            return int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0] or 0)

    def _stand_by_the_gate(self) -> tuple[int, int, str]:
        """On open ground one tile from the town; the heading points into it."""
        for (cx, cy) in sorted(self.cells):
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                x, y = cx + dx, cy + dy
                if (x, y) in self.cells:
                    continue
                near = min(max(abs(x - a), abs(y - b)) for (a, b) in self.cells)
                if near == 1 and tg._locate(self.chart, x, y) is None and tm.outside_walkable(self.chart, x, y):
                    with connect().closing() as conn:
                        chart = get_map(None, conn=conn)
                        chart["player"] = {"x": x, "y": y}
                        _save_map_payload(chart, conn=conn)
                        tm.clear_position(conn)
                        conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (self.outside,))
                        conn.commit()
                    return x, y, heading_name(-dx, -dy)
        self.skipTest("no walkable cell beside the city")


# ---------------------------------------------------------------------------------------------------------
# 1. map T12: the draft's MOVE past the town the line went to
# ---------------------------------------------------------------------------------------------------------


class AMoveDoesNotOvershootTheAskedTown(_World):
    def test_map_t12_the_walk_ends_in_the_town_and_no_parentless_inn_is_made(self):
        x, y, heading = self._stand_by_the_gate()
        line = MAP_T12.replace("Stookworth", self.town_name).replace("west", heading)
        raw = MAP_T12_RAW.replace("Stookworth", self.town_name).replace("WALK west", f"WALK {heading}")
        result = turn_dsl.parse_dsl_turn(raw, line)
        result.setdefault("self_check", {"passed": True})
        before = set(self._place_names())
        with _notes() as ledger:
            world.apply_turn(result, line, input_kind="player")
        self.assertEqual(self._here(), self.settle)
        self.assertEqual(set(self._place_names()) - before, set())
        with connect().closing() as conn:
            dorcas = conn.execute("SELECT location_id FROM npcs WHERE name = 'Dorcas Draper'").fetchone()
            self.assertIsNotNone(tm.get_position(conn))
        self.assertIsNotNone(dorcas)
        self.assertEqual(int(dorcas[0]), self.settle)
        self.assertIn("model_move_past_player_destination", _decisions(ledger))
        self.assertIn("person_place_waits_for_move", _decisions(ledger))

    def test_a_line_that_names_the_inn_still_goes_to_it(self):
        narration = turn_dsl.parse_dsl_turn(MAP_T12_RAW, MAP_T12)["narration"]
        asked = {"name": "Stookworth", "code": "L2"}
        line = "I walk west to Stookworth, go in through the gate and on into The Lame Mermaid."
        self.assertFalse(world._move_goes_past_asked_place(line, narration, asked, None, "The Lame Mermaid", False))
        self.assertTrue(world._move_goes_past_asked_place(MAP_T12, narration, asked, None, "The Lame Mermaid", False))


# ---------------------------------------------------------------------------------------------------------
# 2. Moves the line did not ask for (fighting T41, skills T18)
# ---------------------------------------------------------------------------------------------------------


class TheProseAloneMovesNobody(_World):
    # fighting T41 is not fixed here: line_asks_to_go as the gate in where_ended
    # also refused travel lines its readers miss ("I hit the road"), which the
    # where-ended ask exists for (tests/test_where_ended.py T6).

    def test_skills_t18_a_cabin_the_story_leaves_again_is_not_where_the_player_ends(self):
        self.assertTrue(world._story_leaves_place(SKILLS_T18_NARR, "cabin", "", ["cabin"]))

    def test_a_cabin_the_story_stays_in_is(self):
        stays = SKILLS_T18_NARR.split("After a short respite")[0]
        self.assertFalse(world._story_leaves_place(stays, "cabin", "", ["cabin"]))


# ---------------------------------------------------------------------------------------------------------
# 3. New place rows need a cause and a parent
# ---------------------------------------------------------------------------------------------------------


class NewPlaceRows(_World):
    def test_map_t20_the_towns_market_square_stands_in_the_town(self):
        with connect().closing() as conn:
            place_id = world._upsert_location(conn, f"{self.town_name} market square", "")
            parent = int(conn.execute("SELECT parent_id FROM locations WHERE id = ?", (place_id,)).fetchone()[0] or 0)
            conn.commit()
        self.assertEqual(parent, self.settle)

    def test_the_town_by_its_own_name_is_the_town(self):
        with connect().closing() as conn:
            self.assertIsNone(world._town_named_by(conn, self.town_name))

    def test_map_t6_a_yard_only_passed_is_not_made(self):
        shop = self._row("Gage's Shop", parent_id=self.settle, kind="general")
        self.assertTrue(world._place_only_passed(MAP_T6_NARR, "the yard"))
        npc = {"name": "a woman", "_shown_here": True, "_player_moving": True, "_op_place_passed": True,
               "_turn_start_place": shop, "_draft_move_to": ""}
        with _notes() as ledger, connect().closing() as conn:
            filed = world._person_op_place(conn, "the yard", npc)
            conn.commit()
        self.assertEqual(filed, self.settle)
        self.assertNotIn("The Yard", self._place_names())
        self.assertIn("person_place_passed_not_made", _decisions(ledger))

    def test_a_yard_the_story_goes_into_is_not_only_passed(self):
        self.assertFalse(world._place_only_passed("You pass a small yard, then turn back and step into the yard.",
                                                  "the yard"))

    def test_map_t7_people_left_on_the_road_stand_on_the_side_row(self):
        with connect().closing() as conn:
            conn.execute("INSERT INTO settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value = "
                         "excluded.value", (tm.OUTSIDE_SIDES_KEY, json.dumps({self.outside_code: "east"})))
            dog = int(conn.execute("INSERT INTO npcs (code, name, location_id) VALUES (?, 'Dog 1', ?)",
                                   (world._next_code(conn, "npcs", ""), self.outside)).lastrowid)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (self.outside,))
            out = whereabouts.leave_behind_on_open_ground(conn, {"from": [10, 10], "to": [14, 10]}, self.outside, dog)
            at = conn.execute("SELECT l.name FROM npcs n JOIN locations l ON l.id = n.location_id WHERE n.id = ?",
                              (dog,)).fetchone()[0]
            conn.commit()
        self.assertIn("Dog 1", out["left"])
        self.assertEqual(at, f"Outside {self.town_name}, east side")
        self.assertFalse(any(n.endswith(whereabouts.ALONG_SUFFIX) for n in self._place_names()))

    def test_skills_t15_well_known_is_no_well(self):
        found = world._named_buildings_in(SKILLS_T15_SENTENCE)
        self.assertFalse(any(word.startswith("well") for _proper, word in found), found)
        self.assertTrue(world._named_buildings_in("The Mermaid at Stookworth inn stands open."))

    def test_persist_t1_a_list_of_places_takes_the_one_on_record(self):
        lodge = self._row("Gilchrist's Lodge", parent_id=self.settle, kind="inn")
        item = {"title": "Supply Runner and Host", "steps": [{"location_name": PERSIST_T1_PLACE}]}
        with _notes() as ledger, connect().closing() as conn:
            quest_parser._file_step_places(conn, item)
            lodge_code = conn.execute("SELECT code FROM locations WHERE id = ?", (lodge,)).fetchone()[0]
            conn.commit()
        self.assertEqual(item["steps"][0]["location_code"], lodge_code)
        self.assertNotIn(PERSIST_T1_PLACE, self._place_names())
        self.assertIn("step_place_split", _decisions(ledger))

    def test_no_place_named_a_list_is_made_when_none_is_on_record(self):
        item = {"title": "Errand", "steps": [{"location_name": "Saltmarsh Quay; Copperhill Chapel"}]}
        with _notes(), connect().closing() as conn:
            quest_parser._file_step_places(conn, item)
            conn.commit()
        self.assertFalse(any(";" in n for n in self._place_names()))


# ---------------------------------------------------------------------------------------------------------
# 4. Settings setup 2: the chosen start place keeps its name
# ---------------------------------------------------------------------------------------------------------


class TheChosenStartKeepsItsName(_World):
    def test_setup_2_widows_walk_is_a_place_name(self):
        self.assertTrue(world.is_plausible_place_name(SETUP_START))
        row = self._row(SETUP_START)
        with connect().closing() as conn:
            world._sanitize_stored_entity_names(conn)
            name = conn.execute("SELECT name FROM locations WHERE id = ?", (row,)).fetchone()[0]
            conn.commit()
        self.assertEqual(name, SETUP_START)

    def test_a_sentence_is_still_no_place(self):
        self.assertFalse(world.is_plausible_place_name("Merchant walks over"))


if __name__ == "__main__":
    unittest.main()
