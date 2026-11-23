"""Moves, places and people, from the eighth full staged 8B run of 2026-11-23.

Recorded turns: playtest-runs/2026-11-23-full8 stage_skills_z10, stage_magic_k10, stage_factions_i9,
stage_persist_p11, stage_map_y9, stage_people_s8, stage_relationships_t8, stage_fighting_w8
(trace file number = turn + 1).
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full8-places-"))
os.environ.update(isolated_data_env(str(_TMP)))
for _key, _name in (
    ("AI_RPG_IDEA_BANK", "idea_bank.json"),
    ("AI_RPG_LAUNCHER_PREFS", "launcher_prefs.json"),
    ("AI_RPG_SKILL_LIBRARY", "skill_library.json"),
):
    os.environ.setdefault(_key, str(_TMP / _name))
os.environ.setdefault("AI_RPG_PACK_DIR", str(_TMP / "packs"))
assert "STELLIROS_WORKSHOP" not in os.environ["AI_RPG_DB"]

from app import turn_ledger, world  # noqa: E402
from app import town_grid as tg, town_moves as tm  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.tile_world import _save_map_payload, generate_scaled_world, get_map  # noqa: E402

# The recorded player lines.
SKILLS_T9 = "I step off the road and creep quietly through the bracken, trying to move without being seen or heard."
SKILLS_T9_NARR = (
    "You step off the road and creep quietly through the bracken, trying to move without being seen or heard. "
    "The terrain here is hilly with patches of thick underbrush.\n\nYou pause for a moment and listen carefully. "
    "One of them mentions the tolls they'll have to pay upon entering {town} [[{code}]] city gates."
)
MAGIC_T14 = "I attack @C again, swinging my fist at his jaw with everything I have left."
SKILLS_T19 = "I walk west along the road, back toward {town}."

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

    def _here(self) -> int:
        with connect().closing() as conn:
            return int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0] or 0)

    def _xy(self) -> tuple[int, int]:
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
        return int(chart["player"]["x"]), int(chart["player"]["y"])

    def _outside_row(self) -> int:
        with connect().closing() as conn:
            code = tm.outside_code(conn, self.city)
            row_id = int(conn.execute("SELECT id FROM locations WHERE code = ?", (code,)).fetchone()[0])
            conn.commit()
        return row_id

    def _stand_out_at(self, distance: int) -> tuple[int, tuple[int, int]]:
        outside = self._outside_row()
        for (cx, cy) in sorted(self.cells):
            for dx, dy in ((distance, 0), (-distance, 0), (0, distance), (0, -distance)):
                x, y = cx + dx, cy + dy
                near = min(max(abs(x - a), abs(y - b)) for (a, b) in self.cells)
                if near == distance and tg._locate(self.chart, x, y) is None and tm.outside_walkable(self.chart, x, y):
                    with connect().closing() as conn:
                        chart = get_map(None, conn=conn)
                        chart["player"] = {"x": x, "y": y}
                        _save_map_payload(chart, conn=conn)
                        tm.clear_position(conn)
                        conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (outside,))
                        conn.commit()
                    return outside, (x, y)
        self.skipTest("no walkable cell at that distance from the city")

    def _story_walk(self, line: str, movement: dict, *, map_walk: dict | None = None, move_to: int | None = None):
        with _notes() as ledger, connect().closing() as conn:
            if move_to is not None:
                conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (move_to,))
            report = world._apply_story_map_walk(conn, {"map_walk": map_walk}, line, "player", movement)
            conn.commit()
        return report, ledger


# ---------------------------------------------------------------------------------------------------------
# 1. A walk toward a town needs the line to point there (skills T9, magic T14)
# ---------------------------------------------------------------------------------------------------------


class AWalkTowardATownNeedsTheLine(_World):
    def test_magic_t14_a_punch_walks_no_tiles_toward_the_town_the_prose_names(self):
        outside, xy = self._stand_out_at(5)
        movement = {"status": "repaired", "rule": "narration_code", "from": self._code(outside),
                    "destination": self.town_name}
        report, ledger = self._story_walk(MAGIC_T14, movement, map_walk={"direction": "west", "steps": 4},
                                          move_to=self.settle)
        self.assertEqual(self._xy(), xy, report)
        self.assertEqual(self._here(), outside)
        self.assertEqual(int(report.get("steps_taken") or 0), 0, report)
        self.assertIn("walk_toward_town_untied", _decisions(ledger))
        self.assertNotIn("walk_toward_town", _decisions(ledger))

    def test_skills_t9_creeping_through_bracken_walks_no_tiles_toward_the_town(self):
        outside, xy = self._stand_out_at(5)
        movement = {"status": "repaired", "rule": "narration_code", "from": self._code(outside),
                    "destination": self.town_name}
        report, _ = self._story_walk(SKILLS_T9, movement, map_walk={"direction": "west", "steps": 4},
                                     move_to=self.settle)
        self.assertEqual(self._xy(), xy, report)
        self.assertEqual(self._here(), outside)

    def test_a_line_that_names_the_town_still_walks_toward_it(self):
        outside, xy = self._stand_out_at(5)
        movement = {"status": "repaired", "rule": "narration_code", "from": self._code(outside),
                    "destination": self.town_name}
        line = f"I run along the road toward {self.town_name}."
        report, ledger = self._story_walk(line, movement, move_to=self.settle)
        self.assertNotEqual(self._xy(), xy, report)
        self.assertEqual(self._here(), outside, "five cells out: one turn's walk does not reach the town")
        self.assertIn("walk_toward_town", _decisions(ledger))
        self.assertEqual(report.get("place_undone"), "town_not_reached")


# ---------------------------------------------------------------------------------------------------------
# 2. The journal says a refused walk was refused (skills T19)
# ---------------------------------------------------------------------------------------------------------


class TheJournalSaysWhatHappened(_World):
    def test_skills_t19_a_walk_undone_for_zero_energy_is_journalled_as_not_made(self):
        outside, xy = self._stand_out_at(5)
        with connect().closing() as conn:
            conn.execute("UPDATE player SET energy = 0 WHERE id = 1")
            conn.commit()
        movement = {"status": "repaired", "rule": "player_input", "from": self._code(outside),
                    "destination": self.town_name}
        report, _ = self._story_walk(SKILLS_T19.format(town=self.town_name), movement, move_to=self.settle)
        self.assertEqual(report.get("status"), "exhausted", report)
        self.assertEqual(report.get("place_undone"), "too_exhausted")
        self.assertEqual(self._here(), outside)
        self.assertEqual(self._xy(), xy)


class _People(_World):
    def _person(self, name, place, role="local", **fields) -> str:
        with connect().closing() as conn:
            code = world._next_code(conn, "npcs", "")
            conn.execute(
                "INSERT INTO npcs (code, location_id, name, race, role, summary, attitude, trust, known_facts) "
                "VALUES (?, ?, ?, 'human', ?, '', 'neutral', 0, '[]')", (code, place, name, role))
            for key, value in fields.items():
                conn.execute(f"UPDATE npcs SET {key} = ? WHERE code = ?", (value, code))
            conn.commit()
        return code

    def _npc(self, code):
        with connect().closing() as conn:
            return dict(conn.execute("SELECT * FROM npcs WHERE code = ?", (code,)).fetchone())

    def _set_here(self, place: int) -> None:
        with connect().closing() as conn:
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (place,))
            conn.commit()


# ---------------------------------------------------------------------------------------------------------
# 3, 6. CAST off does not move a person who stays with the player (factions T13 Juetta, persist T4 Crider)
# ---------------------------------------------------------------------------------------------------------

FACTIONS_T13 = "I walk out through the town gate onto the east road, away from Stookworth."
FACTIONS_T13_NARR = (
    "You step out of the town gate and onto the east road, leaving the crowded streets of Stookworth [[L2]] behind. "
    "The morning air is crisp and cool against your face as you begin walking along the cobbled path.\n\n"
    "Soon, the distant sound of hoofbeats catches your attention. Turning, you spot a rider approaching from the west - "
    "a lone knight in gleaming armor.\n\nThe knight chuckles softly. \"I am Seraphina, if you're curious.\"\n\n"
    "Seraphina [[D]] nods at the name."
)
PERSIST_T4_NARR = (
    "You approach the tinker Madoc [[F]], who is sitting by his pack of goods. \"Good day,\" you say with a smile. "
    "\"What do you sell from your pack?\"\n\nMadoc [[F]] grins back at you. \"Well met, traveler!\""
)


class CastOffKeepsThePeopleWithThePlayer(_People):
    def setUp(self):
        super().setUp()
        self.footing = self._row("Pale Bridge Footing", parent_id=self.settle)
        self._set_here(self.footing)

    def test_factions_t13_juetta_cast_off_stays_at_the_footing(self):
        from app import place_guard

        juetta = self._person("Juetta", self.footing, role="eel fisher", presence="event_worthy")
        with _notes() as ledger, place_guard.turn_gate(start=self.footing), connect().closing() as conn:
            gone = world._cast_off_minor_faces(conn, {"off": [juetta]}, FACTIONS_T13_NARR)
            conn.commit()
        self.assertEqual(gone, [])
        self.assertEqual(int(self._npc(juetta)["location_id"]), self.footing)
        refused = [n for n in ledger.notes if n.get("decision") == "person_move_refused"]
        self.assertTrue(refused and refused[0]["caller"] == "world._cast_off_minor_faces", ledger.notes)

    def test_persist_t4_crider_cast_off_while_the_player_buys_from_the_tinker_stays(self):
        from app import place_guard

        crider = self._person("Crider", self.footing, role="rider", presence="event_worthy")
        with _notes(), place_guard.turn_gate(start=self.footing), connect().closing() as conn:
            world._cast_off_minor_faces(conn, {"off": [crider]}, PERSIST_T4_NARR)
            conn.commit()
        self.assertEqual(int(self._npc(crider)["location_id"]), self.footing)

    def test_a_face_the_story_shows_gone_still_leaves(self):
        from app import place_guard

        crider = self._person("Crider", self.footing, role="rider", presence="event_worthy")
        narr = f"You turn back to the road. Crider [[{crider}]] has vanished into the morning traffic."
        with _notes(), place_guard.turn_gate(start=self.footing), connect().closing() as conn:
            gone = world._cast_off_minor_faces(conn, {"off": [crider]}, narr)
            conn.commit()
        self.assertEqual(gone, ["Crider"])
        self.assertEqual(int(self._npc(crider)["location_id"]), self.settle)

    def test_persist_t7_the_person_called_by_code_is_here_to_be_the_target(self):
        # With Crider kept at the player's place, "@A, ..." finds him here (he was filed in town before).
        from app import conversation

        crider = self._person("Crider", self.footing, role="rider", presence="event_worthy")
        madoc = self._person("Madoc", self.footing, role="tinker", presence="event_worthy")
        line = (f'I keep my guard up against @{madoc} but call to the guard. "@{crider}, you said the River Guild '
                'always needs extra hands. Give me one job to carry past the toll wardens and name its pay, and I '
                'will take it."')
        with connect().closing() as conn:
            context = conversation.context_from_conn(conn)
        resolution = conversation.resolve(context, line, {"target": [madoc], "here": [madoc, crider]})
        self.assertIn(crider, resolution.get("addressed") or resolution.get("called") or [], resolution)


# ---------------------------------------------------------------------------------------------------------
# 4. A shopkeeper does not follow the player out by code travel (map T17)
# ---------------------------------------------------------------------------------------------------------


class APersonDoesNotFollowUnlessShown(_People):
    def test_map_t17_quentin_stays_in_his_shop_when_the_player_goes_to_the_pier(self):
        from app import place_guard

        pier = self._row("Saltwind Pier", parent_id=self.settle)
        shop = self._row("Gage's Shop", parent_id=self.settle, kind="general store")
        quentin = self._person("Quentin Venn", shop, role="shopkeeper")
        self._set_here(pier)  # the code travel to #L1 was made
        with _notes() as ledger, place_guard.turn_gate(start=shop), connect().closing() as conn:
            row = conn.execute("SELECT * FROM npcs WHERE code = ?", (quentin,)).fetchone()
            world._bring_known_figure_here(conn, row, pier, "a balding man")
            conn.commit()
        self.assertEqual(int(self._npc(quentin)["location_id"]), shop)
        self.assertIn("person_move_refused", _decisions(ledger))

    def test_someone_met_elsewhere_on_the_way_is_still_brought_here(self):
        from app import place_guard

        pier = self._row("Saltwind Pier", parent_id=self.settle)
        shop = self._row("Gage's Shop", parent_id=self.settle, kind="general store")
        road = self._row("East Road")
        quentin = self._person("Quentin Venn", shop, role="shopkeeper")
        self._set_here(road)
        with _notes(), place_guard.turn_gate(start=pier), connect().closing() as conn:
            row = conn.execute("SELECT * FROM npcs WHERE code = ?", (quentin,)).fetchone()
            world._bring_known_figure_here(conn, row, road, "a balding man")
            conn.commit()
        self.assertEqual(int(self._npc(quentin)["location_id"]), road)


# ---------------------------------------------------------------------------------------------------------
# 5. People met after a walk the engine did not make are not filed at the old place (factions T13)
# ---------------------------------------------------------------------------------------------------------


class PeopleMetOnAnUnmadeWalk(_People):
    def test_factions_t13_the_prose_before_the_player_leaves_is_empty(self):
        self.assertEqual(world.prose_before_player_leaves(FACTIONS_T13_NARR), "")
        kept = world.prose_before_player_leaves("Juetta waves. You step out of the gate onto the east road. A rider comes.")
        self.assertEqual(kept, "Juetta waves.")
        self.assertEqual(world.prose_before_player_leaves("Juetta waves at you."), "Juetta waves at you.")

    def test_factions_t13_seraphina_is_not_filed_at_the_footing(self):
        footing = self._row("Pale Bridge Footing", parent_id=self.settle)
        with connect().closing() as conn:
            chart = get_map(None, conn=conn)
            chart["player"] = {"x": int(self.cell["x"]), "y": int(self.cell["y"])}
            _save_map_payload(chart, conn=conn)
            conn.execute("UPDATE player SET current_location_id = ? WHERE id = 1", (footing,))
            conn.commit()
        with _notes(), connect().closing() as conn:
            tm.apply_town_turn(conn, tm.plan_turn(conn, "I look around."), {"player": {}}, None, turn=1)
            conn.commit()
        with _notes(), connect().closing() as conn:
            unmade = world._walk_left_unmade(conn, {"status": "unresolved"}, FACTIONS_T13)
            seed_text = world.prose_before_player_leaves(FACTIONS_T13_NARR) if unmade else FACTIONS_T13_NARR
            world._ensure_npcs_from_narration(conn, {"npcs": []}, seed_text, footing)
            names = [r[0] for r in conn.execute("SELECT name FROM npcs WHERE location_id = ?", (footing,)).fetchall()]
        self.assertTrue(unmade)
        self.assertNotIn("Seraphina", names)

    def test_a_walk_with_a_heading_outside_a_town_is_left_to_the_map(self):
        outside, _ = self._stand_out_at(5)
        with connect().closing() as conn:
            self.assertFalse(world._walk_left_unmade(conn, {"status": "unresolved"}, "I walk east along the road."))
            self.assertFalse(world._walk_left_unmade(conn, {"status": "repaired"}, FACTIONS_T13))
        self.assertTrue(outside)


# ---------------------------------------------------------------------------------------------------------
# 7. A place row needs a cause, and a parent when its name says whose town it is
# ---------------------------------------------------------------------------------------------------------

FACTIONS_T4 = ('"@A, is there River Guild work to be had here, a message or a parcel I could carry for them for pay?" '
               "I ask.")
FACTIONS_T4_NARR = (
    "“Juetta, is there River Guild work to be had here, a message or a parcel I could carry for them for pay?” you "
    "ask. You lean against the wall inside Gilchrist's Lodge, nursing a cup of herbal tea. Juetta [[A]] spots you and "
    "approaches, her eel basket over one arm. \"Another traveler looking for work?\" she asks with a wry smile. \"I've "
    "got a small message that needs carrying to the other side of the bridge.\""
)
MAP_T19 = "I leave the road and walk north across the open fields."
MAP_T19_NARR = (
    "You leave the road and strike out across the open fields to the north.\n\nThe path leads you past an old oak "
    "where a woman sits, her legs crossed beneath her."
)
PEOPLE_T1 = 'I look around and ask aloud, "Who is here?"'
PEOPLE_T1_NARR = (
    "“Who is here?” you ask. You stand in the heart of Cinderford Market [[L1]], a hubbub of merchants and travelers. "
    "Brida Radley [[A]] is here, her spice stall nestled beside your own. \"Good morning!\" she calls out."
)


class APlaceNeedsACause(_People):
    def _count(self) -> int:
        with connect().closing() as conn:
            return int(conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0])

    def test_factions_t4_the_bridge_only_talked_of_is_not_recorded(self):
        self.assertFalse(world._new_place_has_cause("The Bridge", FACTIONS_T4_NARR, FACTIONS_T4, {"player": {}},
                                                    {"status": "not_travel"}))

    def test_map_t19_an_oak_passed_on_a_walk_is_not_recorded(self):
        self.assertFalse(world._new_place_has_cause("The Old Oak", MAP_T19_NARR, MAP_T19, {"player": {}},
                                                    {"status": "unresolved"}))

    def test_a_building_the_scene_shows_where_the_player_stays_is_recorded(self):
        narr = "You stand at the edge of the square. The Copper Kettle tavern spills light onto the cobbles."
        self.assertTrue(world._new_place_has_cause("The Copper Kettle", narr, "I look around.", {"player": {}},
                                                   {"status": "not_travel"}))

    def test_where_the_turn_goes_is_recorded(self):
        self.assertTrue(world._new_place_has_cause("The Old Oak", MAP_T19_NARR, MAP_T19, {"player": {}},
                                                   {"status": "repaired", "destination": "The Old Oak"}))
        self.assertTrue(world._new_place_has_cause("The Old Oak", "You walk.", "I walk to the old oak.",
                                                   {"player": {}}, {"status": "repaired"}))

    def test_map_t13_the_gates_of_the_town_stand_in_the_town(self):
        with _notes(), connect().closing() as conn:
            gate = world._upsert_location(conn, f"the gates of {self.town_name}")
            parent = int(conn.execute("SELECT parent_id FROM locations WHERE id = ?", (gate,)).fetchone()[0])
            conn.commit()
        self.assertEqual(parent, self.settle)

    def test_magic_t4_a_job_steps_gate_with_the_towns_name_is_the_gate_on_record(self):
        gate = self._row("Sect Outer Court Gate", parent_id=self.settle)
        before = self._count()
        with _notes() as ledger, connect().closing() as conn:
            found = world._upsert_location(conn, f"Sect Outer Court Gate, {self.town_name}",
                                           "Where the job Task not named leads.")
            conn.commit()
        self.assertEqual(found, gate)
        self.assertEqual(self._count(), before)
        self.assertIn("resolved_to_known", _decisions(ledger))

    def test_outside_the_town_is_not_read_as_in_it(self):
        with connect().closing() as conn:
            self.assertIsNone(world._town_named_by(conn, f"Outside {self.town_name}"))
            self.assertIsNone(world._town_named_by(conn, f"the road to {self.town_name}"))

    def test_people_t1_brida_shown_at_her_stall_files_no_place_cinderford(self):
        market = self._row("Cinderford Market")
        self._set_here(market)
        before = self._count()
        with _notes() as ledger, connect().closing() as conn:
            place = world._person_op_place(conn, "Cinderford", {"name": "Brida", "_shown_here": True,
                                                                "_player_moving": False})
            conn.commit()
        self.assertEqual(place, market)
        self.assertEqual(self._count(), before)
        self.assertIn("person_place_not_made", _decisions(ledger))

    def test_someone_spoken_of_elsewhere_still_gets_their_place(self):
        market = self._row("Cinderford Market")
        self._set_here(market)
        before = self._count()
        with _notes(), connect().closing() as conn:
            place = world._person_op_place(conn, "Harrowgate Mill", {"name": "Old Tom", "_shown_here": False})
            conn.commit()
        self.assertNotEqual(place, market)
        self.assertEqual(self._count(), before + 1)


# ---------------------------------------------------------------------------------------------------------
# 8. An op's new name is not bound to a figure who is someone already here
# ---------------------------------------------------------------------------------------------------------

PERSIST_T3_NARR = (
    "“What does the River Guild need carried, and what does it pay?” you ask. Ash Road Cut [[L1]] stretches out "
    "ahead, a worn path through the tall grass. To your left, the stone wall of Stookworth [[L2]] rises and you hear "
    "muffled sounds from within. The mounted rider sits easily in his saddle, turning to look at you as you approach "
    "with a group of travelers. Crider [[A]] nods.\n\nYou gesture towards the dead torch stub by the roadside. A small "
    "tongue of flame leaps from your fingers: enough to light a fire, scorch a hand or startle a foe. Crider [[A]] "
    "raises an eyebrow."
)
RELATIONSHIPS_T2_NARR = (
    "You approach the sturdy figure of Ned [[A]], a porter in his mid-forties with a graying beard. He's been carrying "
    "for the merchants here for years and it shows in his strong frame.\n\nHis eyes are sharp and miss nothing."
)


class AnOpNameIsNotSomeoneHere(_People):
    def _shown(self, op: dict, narration: str) -> list[dict]:
        with _notes() as ledger, connect().closing() as conn:
            kept = world._npcs_shown_in_prose(conn, [op], narration)
        self.ledger = ledger
        return kept

    def test_persist_t3_the_mounted_rider_is_crider_filed_as_a_rider(self):
        road = self._row("Ash Road Cut", parent_id=self.settle)
        self._set_here(road)
        self._person("Crider", road, role="guard", kind="Rider", pronouns="he")
        kept = self._shown({"code": None, "name": "Merewyn Gage", "role": "tinker", "location": "L1"},
                           PERSIST_T3_NARR)
        self.assertEqual([n.get("name") for n in kept], [])
        self.assertIn("figure_is_someone_here", _decisions(self.ledger))

    def test_relationships_t2_the_sturdy_figure_of_ned_is_ned(self):
        market = self._row("Cinderford Market")
        self._set_here(market)
        self._person("Ned", market, role="porter", pronouns="he")
        kept = self._shown({"code": None, "name": "Hubert Thatcher", "role": "notary", "location": "L1"},
                           RELATIONSHIPS_T2_NARR)
        self.assertEqual([n.get("name") for n in kept], [])

    def test_skills_t17_a_man_and_woman_of_the_two_travelers_are_traveler_1_and_2(self):
        narr = ("You hear the snap of a twig behind you and turn to see two travelers approaching along the road - a "
                "man and woman walking side by side, their clothing travel-stained but well-made.\n\n\"Good morrow,\" "
                "the man calls out as they near.")
        road = self._row("Stookworth road", parent_id=0)
        self._set_here(road)
        for n in (1, 2):
            self._person(f"Traveler {n}", road, role="traveler", kind="Traveler", kind_number=n)
        kept = self._shown({"code": None, "name": "Alaric", "role": "traveler", "location": "L4"}, narr)
        self.assertEqual([n.get("name") for n in kept], [])


# ---------------------------------------------------------------------------------------------------------
# 9. A child playing the dragon is one of the children
# ---------------------------------------------------------------------------------------------------------

RELATIONSHIPS_T13_NARR = (
    "You crouch beside a group of three children. They are playing a game, one of them dressed as a knight, another "
    "as a dragon, and the third as the princess. The knight kneels before the dragon, who paws at his chest in mock "
    "anger.\n\n\"Hello there. That is a fine game you are playing. Which of you is the bravest knight?\" you ask.\n\n"
    "The knight looks up at you with a grin. \"I am! I have bested three dragons and rescued princesses aplenty!\"\n\n"
    "The dragon child snorts."
)


class AChildPlayingADragon(_People):
    def test_relationships_t13_the_dragon_child_is_one_of_the_three_children(self):
        from app import unnamed

        market = self._row("Cinderford Market")
        self._set_here(market)
        for n in (1, 2, 3):
            self._person(f"Child {n}", market, role="child", kind="Child", kind_number=n)
        result = {"_unnamed_ops": {"dragon": {"kind": "Dragon", "count": 1, "attitude": "mischievous",
                                              "role": "Dragon child"}}}
        with _notes() as ledger, connect().closing() as conn:
            before = int(conn.execute("SELECT MAX(id) FROM npcs").fetchone()[0])
            unnamed.file_figures(conn, result, RELATIONSHIPS_T13_NARR, market, before, turn=14)
            dragons = conn.execute("SELECT name FROM npcs WHERE kind = 'Dragon'").fetchall()
            conn.commit()
        self.assertEqual(dragons, [])
        self.assertIn("op_figure_is_one_here_by_role", _decisions(ledger))

    def test_skills_t19_a_label_kept_as_bandit_1s_alias_is_not_minted_again(self):
        from app import unnamed

        road = self._row("Stookworth road")
        code = self._person("Bandit 1", road, role="bandit", kind="Bandit", kind_number=1)
        with connect().closing() as conn:
            # skills T10: NPC_NEW NAME "Bandit 2" was kept as Bandit 1's alias.
            conn.execute("INSERT OR IGNORE INTO aliases (alias, entity_type, entity_code) VALUES ('Bandit 2', 'npc', ?)",
                         (code,))
            conn.commit()
            self.assertEqual(unnamed.next_number(conn, "Bandit"), 3)
            self.assertEqual(unnamed.next_number(conn, "Ghoul"), 1)


# ---------------------------------------------------------------------------------------------------------
# 10. The same job recased or with a place word after it is the stored job
# ---------------------------------------------------------------------------------------------------------


class TheSameJobIsKept(_People):
    def _upsert(self, code: str, name: str, role: str) -> str:
        with _notes(), connect().closing() as conn:
            world._upsert_npc(conn, {"code": code, "name": name, "role": role, "_role_in_story": True,
                                     "_shown_here": True})
            conn.commit()
        return self._npc(code)["role"]

    def test_factions_t1_eel_fisher_here_is_the_eel_fisher(self):
        pier = self._row("Stookworth pier", parent_id=self.settle)
        self._set_here(pier)
        code = self._person("Juetta", pier, role="eel fisher")
        self.assertEqual(self._upsert(code, "Juetta", "eel fisher here"), "eel fisher")

    def test_fighting_t20_porter_recased_stays_porter(self):
        market = self._row("Cinderford Market")
        self._set_here(market)
        code = self._person("Ned", market, role="porter")
        self.assertEqual(self._upsert(code, "Ned", "Porter"), "porter")

    def test_a_fuller_form_still_lands(self):
        market = self._row("Cinderford Market")
        self._set_here(market)
        code = self._person("Arnulf", market, role="merchant")
        self.assertEqual(self._upsert(code, "Arnulf", "spice merchant"), "spice merchant")


if __name__ == "__main__":
    unittest.main()
