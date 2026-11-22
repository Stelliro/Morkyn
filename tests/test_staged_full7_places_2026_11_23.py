"""Where the player and the people are, from the seventh full staged 8B run of 2026-11-23.

Recorded turns: playtest-runs/2026-11-23-full7 stage_map_x, stage_skills_y, stage_magic_z, stage_persist_z7,
stage_items_w, stage_relationships_s, stage_fighting_v (trace file number = turn + 1).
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

_TMP = Path(tempfile.mkdtemp(prefix="morkyn-staged-full7-places-"))
os.environ.update(isolated_data_env(str(_TMP)))
for _key, _name in (
    ("AI_RPG_IDEA_BANK", "idea_bank.json"),
    ("AI_RPG_LAUNCHER_PREFS", "launcher_prefs.json"),
    ("AI_RPG_SKILL_LIBRARY", "skill_library.json"),
):
    os.environ.setdefault(_key, str(_TMP / _name))
os.environ.setdefault("AI_RPG_PACK_DIR", str(_TMP / "packs"))
assert "STELLIROS_WORKSHOP" not in os.environ["AI_RPG_DB"]

from app import place_guard, turn_ledger, world  # noqa: E402
from app import town_grid as tg, town_moves as tm  # noqa: E402
from app.db import connect, init_db  # noqa: E402
from app.tile_world import _save_map_payload, generate_scaled_world, get_map  # noqa: E402

MAP_T12 = "I back away from @H, turn, and run west along the road, back toward Stookworth."
SKILLS_T1 = ("I crouch by the iron gate and study the scuffed cobbles for tracks, to learn who has come through "
             "this morning.")
MAGIC_T9 = ("I climb the stable's hayloft ladder and haul myself up onto the roof beam to get a look over the "
            "rooftops toward the east road.")
PERSIST_T1 = ('I walk up to the nearest boatman on the pier and greet them. "Good morning. I am Maren, a river '
              "trader's daughter. What is your name? Does the River Guild or anyone here need an errand run for "
              'honest coin?"')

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

    def _stand_in_town(self, name: str) -> int:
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


MAP_T12_NARR = (
    "You run west along the road, back towards Stookworth [[L2]]. The steady wind at your back pushes you faster. "
    "You glance over your shoulder to see if Gideon [[G]] is following but he seems content with his slow approach "
    "up the hill.\n\nThe road winds through a landscape dotted with hills and copses of trees. After a time, you round "
    "a bend and spot a figure in the distance, striding purposefully towards you from the west.\n\n\"Stookworth?\" she "
    "says, sounding surprised and perhaps relieved. \"I thought I'd never make it.\""
)
SKILLS_T10 = "I step off the road and creep quietly through the bracken, trying to move without being seen or heard."
SKILLS_T10_NARR = (
    "You slip quietly away from the road, moving through a stand of bracken. A few paces in, you spot a small game "
    "trail heading west toward Stookworth [[L2]]. You continue along the path, keeping to the shadows."
)
MAGIC_T9_NARR = (
    "The hayloft ladder creaks as you climb up into the loft, then scramble up onto the roof beam. You pull yourself "
    "up to peer over the thatch at the view eastward.\n\nRooftops stretch out beneath your boots. The road leading out "
    "of Stookworth [[L2]]'s eastern gate is busy with carts and travelers."
)
PERSIST_T1_NARR = (
    "“Good morning. I am Maren, a river trader's daughter.” you ask. You approach the nearest boatman, a "
    "sturdy-looking man with calloused hands and a weathered cap. \"Morning to you,\" he nods. His name is Wulfstan "
    "Trask. \"River trader's daughter, eh?\" he says with a hint of a smile."
)


# ---------------------------------------------------------------------------------------------------------
# A1, A3. The destination of a move is named in the line or reached in the kept story
# ---------------------------------------------------------------------------------------------------------


class DestinationTied(_World):
    def _hold(self, line, narration, patch, report, intent="travel", town_turn=None):
        result = {"player": dict(patch)}
        if town_turn is not None:
            result["_town_turn"] = town_turn
        with _notes() as ledger, connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, report, line, narration, intent=intent)
        return out, result, _decisions(ledger)

    def test_map_t12_an_inn_the_kept_prose_never_reaches_is_not_where_the_player_is(self):
        outside, _ = self._stand_outside()
        inn = self._row("The Wandering Hart Inn", parent_id=outside, kind="inn")
        out, result, notes = self._hold(MAP_T12, MAP_T12_NARR, {"move_to_location_code": self._code(inn)},
                                        {"status": "repaired", "rule": "new_location", "from": self._code(outside)})
        self.assertEqual(out["status"], "dropped_unshown", out)
        self.assertEqual(out["rule"], "destination_untied")
        self.assertIsNone(result["player"]["move_to_location_code"])
        self.assertIn("move_held_destination_untied", notes)

    def test_the_same_inn_reached_in_the_story_stands(self):
        outside, _ = self._stand_outside()
        inn = self._row("The Wandering Hart Inn", parent_id=outside, kind="inn")
        narr = MAP_T12_NARR + " You push open the door of the Wandering Hart and step in out of the wind."
        out, _, _ = self._hold(MAP_T12, narr, {"move_to_location_code": self._code(inn)},
                               {"status": "repaired", "rule": "new_location", "from": self._code(outside)})
        self.assertEqual(out["status"], "repaired", out)

    def test_a_town_the_line_names_stands(self):
        outside, _ = self._stand_outside()
        line = f"I run west along the road, back toward {self.town_name}."
        out, _, _ = self._hold(line, "You run west along the road.", {"move_to_location_code": self._code(self.settle)},
                               {"status": "repaired", "rule": "new_location", "from": self._code(outside)})
        self.assertEqual(out["status"], "repaired", out)

    def test_going_into_a_kind_of_place_ties_it(self):
        outside, _ = self._stand_outside()
        inn = self._row("The Wandering Hart Inn", parent_id=outside, kind="inn")
        out, _, _ = self._hold("I walk into the inn by the road.", "You walk on.", {"move_to_location_code": self._code(inn)},
                               {"status": "model", "rule": "", "from": self._code(outside)})
        self.assertEqual(out["status"], "model", out)

    def test_skills_t10_a_step_into_bracken_is_no_town_street(self):
        outside, _ = self._stand_outside()
        street = self._row("Staggate Street", parent_id=self.settle)
        out, _, notes = self._hold(SKILLS_T10, SKILLS_T10_NARR, {"move_to_location": "Staggate Street"},
                                   {"status": "repaired", "rule": "new_location", "from": self._code(outside)})
        self.assertEqual(out["status"], "dropped_unshown", out)
        self.assertIn("move_held_destination_untied", notes)
        self.assertTrue(street)

    def test_a_typed_code_needs_no_tie(self):
        outside, _ = self._stand_outside()
        inn = self._row("The Wandering Hart Inn", parent_id=outside, kind="inn")
        code = self._code(inn)
        out, _, _ = self._hold(f"I go to #{code}.", "You walk on.", {"move_to_location_code": code},
                               {"status": "repaired", "rule": "player_code", "from": self._code(outside)})
        self.assertEqual(out["status"], "repaired")


# ---------------------------------------------------------------------------------------------------------
# A2. Town walks on lines with no travel
# ---------------------------------------------------------------------------------------------------------


class TownWalksOnLinesWithNoTravel(_World):
    def _plan(self, line):
        with _notes(), connect().closing() as conn:
            return tm.plan_turn(conn, line)

    def test_persist_t1_a_trade_word_in_speech_plans_no_walk(self):
        self._stand_in_town("Saltwind Pier")
        town_turn = self._plan(PERSIST_T1)
        plan = (town_turn or {}).get("plan") or {}
        self.assertNotIn(plan.get("kind"), ("walk", "enter"), plan)

    def test_a_trade_the_player_goes_to_still_plans_the_walk(self):
        self._stand_in_town("Saltwind Pier")
        plan = (self._plan("I walk to the general store.") or {}).get("plan") or {}
        self.assertIn(plan.get("kind"), ("walk", "enter"), plan)

    def test_skills_t1_who_has_come_through_is_not_the_player_going_in(self):
        with connect().closing() as conn:
            self.assertFalse(world.line_asks_to_go(conn, SKILLS_T1))
        self.assertEqual(world.venue_move_intent(world._line_acts(SKILLS_T1)[1]), "")
        self._stand_in_town("Sect Outer Court Gate")
        plan = (self._plan(SKILLS_T1) or {}).get("plan") or {}
        self.assertNotIn(plan.get("kind"), ("walk", "enter"), plan)

    def test_magic_t9_a_climb_in_a_stable_does_not_walk_to_another(self):
        start = self._stand_in_town("Silk Road Caravanserai")
        town_turn = self._plan(MAGIC_T9)
        plan = (town_turn or {}).get("plan") or {}
        if plan.get("kind") not in ("walk", "enter"):
            return  # planned nothing: nothing to hold
        result = {"player": {}, "_town_turn": town_turn}
        report = {"status": "repaired", "rule": plan.get("rule"), "from": self._code(start)}
        with _notes() as ledger, connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, report, MAGIC_T9, MAGIC_T9_NARR, intent="investigation")
        self.assertEqual(out["status"], "dropped_unshown", out)
        self.assertIsNone(town_turn["plan"])
        self.assertIn("move_held_destination_untied", _decisions(ledger))

    def test_persist_t1_a_walk_planned_anyway_is_held(self):
        # Whatever reader plans a walk to a building the line never names and the story never reaches, it is held.
        start = self._stand_in_town("Saltwind Pier")
        town_turn = self._plan("I walk to the general store.")
        plan = town_turn["plan"]
        report = {"status": "repaired", "rule": plan.get("rule"), "from": self._code(start)}
        result = {"player": {}, "_town_turn": town_turn}
        with _notes(), connect().closing() as conn:
            out = world._hold_unasked_move(conn, result, report, PERSIST_T1, PERSIST_T1_NARR, intent="travel")
        self.assertEqual(out["status"], "dropped_unshown", out)


# ---------------------------------------------------------------------------------------------------------
# A2. The write-level gate: no place write in a player's turn without an accepted move
# ---------------------------------------------------------------------------------------------------------


class PlaceWriteGate(_World):
    def test_apply_player_refuses_an_unaccepted_move_and_names_the_caller(self):
        start = self._stand_in_town("Saltwind Pier")
        with _notes() as ledger, place_guard.turn_gate(), connect().closing() as conn:
            world._apply_player(conn, {"move_to_location_code": self._code(self.settle)})
            here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
        self.assertEqual(here, start)
        refused = [n for n in ledger.notes if n.get("decision") == "place_write_refused"]
        self.assertTrue(refused and refused[0]["caller"] == "world._apply_player", ledger.notes)

    def test_an_accepted_move_is_written(self):
        self._stand_in_town("Saltwind Pier")
        with _notes(), place_guard.turn_gate(), connect().closing() as conn:
            place_guard.accept("movement:test")
            world._apply_player(conn, {"move_to_location_code": self._code(self.settle)})
            here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
        self.assertEqual(here, self.settle)

    def test_outside_a_turn_there_is_no_gate(self):
        self._stand_in_town("Saltwind Pier")
        with _notes(), connect().closing() as conn:
            world._apply_player(conn, {"move_to_location_code": self._code(self.settle)})
            here = int(conn.execute("SELECT current_location_id FROM player WHERE id = 1").fetchone()[0])
        self.assertEqual(here, self.settle)

    def test_a_town_walk_with_no_accepted_move_writes_nothing(self):
        self._stand_in_town("Saltwind Pier")
        with _notes(), connect().closing() as conn:
            town_turn = tm.plan_turn(conn, "I walk to the general store.")
            before = tm.get_position(conn)
        with _notes() as ledger, place_guard.turn_gate(), connect().closing() as conn:
            report = tm.apply_town_turn(conn, town_turn, {"player": {}}, None, turn=2)
            after = tm.get_position(conn)
        self.assertEqual(report.get("refused"), "no_accepted_move", report)
        self.assertEqual(before, after)
        self.assertIn("place_write_refused", _decisions(ledger))

    def test_the_gate_opens_only_for_a_players_own_line(self):
        seen = []

        def fake(result, player_input, used_fallback=False, fallback_reason="", input_kind="player",
                 prompt_context=None):
            seen.append(place_guard.active())

        gated = world._place_write_gate(fake)
        gated({}, "I look around.")
        gated({}, "I look around.", input_kind="opening")
        gated({}, "__map_step east")
        self.assertEqual(seen, [True, False, False])


# ---------------------------------------------------------------------------------------------------------
# B5, B9, B10. People: where they stand, their job, their stance, their health
# ---------------------------------------------------------------------------------------------------------


class _People(_World):
    def _person(self, name, place, role="stablehand", attitude="neutral", **fields) -> str:
        with connect().closing() as conn:
            code = world._next_code(conn, "npcs", "")
            conn.execute(
                "INSERT INTO npcs (code, location_id, name, race, role, summary, attitude, trust, known_facts) "
                "VALUES (?, ?, ?, 'human', ?, '', ?, 0, '[]')", (code, place, name, role, attitude))
            for key, value in fields.items():
                conn.execute(f"UPDATE npcs SET {key} = ? WHERE code = ?", (value, code))
            conn.commit()
        return code

    def _npc(self, code):
        with connect().closing() as conn:
            return dict(conn.execute("SELECT * FROM npcs WHERE code = ?", (code,)).fetchone())

    def _upsert(self, npc):
        with _notes() as ledger, connect().closing() as conn:
            world._upsert_npc(conn, npc)
            conn.commit()
        return _decisions(ledger)


class APersonShownWithThePlayerStays(_People):
    def test_relationships_t13_idonys_stable_op_does_not_take_her_from_the_market(self):
        market = self._stand_in_town("Cinderford Market")
        stable = self._row("Idony's Stable", parent_id=market)
        code = self._person("Idony", market)
        notes = self._upsert({"name": "Idony", "code": code, "role": "stablehand", "location": "Idony's Stable",
                              "_shown_here": True, "_player_moving": False, "_role_in_story": False})
        self.assertEqual(int(self._npc(code)["location_id"]), market)
        self.assertIn("kept_with_player", notes)
        self.assertTrue(stable)

    def test_a_person_the_story_does_not_show_may_go(self):
        market = self._stand_in_town("Cinderford Market")
        stable = self._row("Idony's Stable", parent_id=market)
        code = self._person("Idony", market)
        self._upsert({"name": "Idony", "code": code, "role": "stablehand", "location": "Idony's Stable",
                      "_shown_here": False, "_player_moving": False, "_role_in_story": False})
        self.assertEqual(int(self._npc(code)["location_id"]), stable)

    def test_shown_in_story_reads_the_code_or_the_stored_name(self):
        market = self._stand_in_town("Cinderford Market")
        code = self._person("Rhys Trask", market, role="tinker")
        with connect().closing() as conn:
            self.assertTrue(world._shown_in_story(conn, {"code": code}, f"You stride toward Rhys Trask [[{code}]]."))
            self.assertTrue(world._shown_in_story(conn, {"name": "Rhys Trask"}, "Rhys ducks. Rhys Trask laughs."))
            self.assertFalse(world._shown_in_story(conn, {"code": code, "name": "Rhys Trask"}, "The market hums."))


class AJobAndAStanceAreFacts(_People):
    def test_map_t20_a_scholar_is_not_made_a_shopkeeper_by_an_op(self):
        here = self._stand_in_town("Stookworth Square")
        code = self._person("Gideon", here, role="scholar")
        notes = self._upsert({"name": "Gideon", "code": code, "role": "shopkeeper", "_role_in_story": False})
        self.assertEqual(self._npc(code)["role"], "scholar")
        self.assertIn("role_kept", notes)

    def test_fighting_t30_angry_merchant_keeps_the_apprentice(self):
        here = self._stand_in_town("Cinderford Market")
        code = self._person("Eda Lockwood", here, role="apprentice")
        self._upsert({"name": "Eda Lockwood", "code": code, "role": "angry merchant", "_role_in_story": False})
        self.assertEqual(self._npc(code)["role"], "apprentice")

    def test_a_fuller_job_or_one_the_story_states_lands(self):
        here = self._stand_in_town("Cinderford Market")
        code = self._person("Arnulf", here, role="merchant")
        self._upsert({"name": "Arnulf", "code": code, "role": "spice merchant", "_role_in_story": False})
        self.assertEqual(self._npc(code)["role"], "spice merchant")
        self._upsert({"name": "Arnulf", "code": code, "role": "smith", "_role_in_story": True})
        self.assertEqual(self._npc(code)["role"], "smith")

    def test_role_in_story_needs_the_job_beside_the_person(self):
        here = self._stand_in_town("Cinderford Market")
        code = self._person("Arnulf", here, role="merchant")
        with connect().closing() as conn:
            self.assertTrue(world._role_in_story(conn, {"code": code, "role": "smith"},
                                                 f"Arnulf [[{code}]], the town smith, nods."))
            self.assertFalse(world._role_in_story(conn, {"code": code, "role": "smith"},
                                                  f"Arnulf [[{code}]] nods. A smith hammers nearby."))

    def test_relationships_t15_and_items_t44_a_mood_is_no_stance(self):
        here = self._stand_in_town("Cinderford Market")
        idony = self._person("Idony", here, attitude="friendly")
        notes = self._upsert({"name": "Idony", "code": idony, "role": "stablehand", "attitude": "tired"})
        self.assertEqual(self._npc(idony)["attitude"], "friendly")
        self.assertIn("attitude_mood_kept", notes)
        self._upsert({"name": "Idony", "code": idony, "role": "stablehand", "attitude": "grateful"})
        self.assertEqual(self._npc(idony)["attitude"], "friendly")
        self._upsert({"name": "Idony", "code": idony, "role": "stablehand", "attitude": "wary"})
        self.assertEqual(self._npc(idony)["attitude"], "wary")

    def test_a_profile_fill_never_heals_a_hurt_person(self):
        here = self._stand_in_town("Cinderford Market")
        code = self._person("Rhys Trask", here, role="tinker", health=5, max_health=21, attack_min=0, attack_max=0)
        with connect().closing() as conn:
            world._ensure_combat_profiles_here(conn)
            row = conn.execute("SELECT health, max_health, attack_max FROM npcs WHERE code = ?", (code,)).fetchone()
        self.assertEqual((int(row[0]), int(row[1])), (5, 21))
        self.assertGreater(int(row[2]), 0)


# ---------------------------------------------------------------------------------------------------------
# B6, B8. A place's own code is no new place; a told name names the person spoken to
# ---------------------------------------------------------------------------------------------------------


class NamesOfPlacesAndPeople(_People):
    def test_fighting_t27_cinderford_market_l1_is_cinderford_market(self):
        market = self._stand_in_town("Cinderford Market")
        code = self._code(market)
        with _notes() as ledger, connect().closing() as conn:
            before = conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0]
            found = world._find_location_id(conn, f"Cinderford Market {code}")
            after = conn.execute("SELECT COUNT(*) FROM locations").fetchone()[0]
        self.assertEqual(found, market)
        self.assertEqual(before, after)
        self.assertIn("code_suffix_is_the_place", _decisions(ledger))

    def test_map_t2_im_elara_names_the_woman_spoken_to(self):
        from app import unnamed

        here = self._stand_in_town("Sect Outer Court Gate")
        with connect().closing() as conn:
            shell = world.create_shell_npc(conn, here, role="guard", kind="Woman")
            conn.commit()
        code = shell["code"]
        narr = ('The woman looks at you, surprised. "Hello," she says. "I didn\'t expect to be greeted so kindly. '
                'I\'m Elara. And who might you be?"')
        self.assertTrue(unnamed.told_own_name(narr, "Elara"))
        self.assertFalse(unnamed.told_own_name("You think of Elara, your sister.", "Elara"))
        with _notes(), connect().closing() as conn:
            world._ensure_npcs_from_narration(conn, {"npcs": []}, narr, here, focus={code})
            rows = conn.execute("SELECT code, name FROM npcs WHERE name = 'Elara'").fetchall()
        self.assertEqual([(r[0], r[1]) for r in rows], [(code, "Elara")])


if __name__ == "__main__":
    unittest.main()
